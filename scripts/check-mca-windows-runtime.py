"""Read-only local MCA runtime check; no site requests, restarts, or state writes."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import runpy
import shlex
import subprocess


PROJECT = Path(__file__).resolve().parents[1]
HEALTH = runpy.run_path(str(PROJECT / 'scripts/mca-collection-health.py'))
DETAIL = runpy.run_path(str(PROJECT / 'scripts/collect-mca-observed-details.py'))
ROOT = HEALTH['ROOT']
TASK_NAMES = {
    'stage': 'Eldercare-MCA-Stage-Handoff-20261119',
    'observed': 'Eldercare-MCA-Observed-Stage-Handoff-20261119',
    'v2': 'Eldercare-MCA-Interleave-V2-20261119',
    'v3': 'Eldercare-MCA-Interleave-V3-20261119',
}
TASK_SCRIPTS = {
    'stage': 'scripts/run-mca-stage-handoff.py',
    'observed': 'scripts/run-mca-observed-stage-handoff.py',
}
MAX_IDLE_SECONDS = 15 * 60
MISSING_CHILD_GRACE_SECONDS = 2 * 60

# 原始命令行只用于进程身份核验，任何输出都不含命令行和用户数据。
POWERSHELL_READ = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$taskRows = @(foreach ($taskName in @('Eldercare-MCA-Stage-Handoff-20261119', 'Eldercare-MCA-Observed-Stage-Handoff-20261119', 'Eldercare-MCA-Interleave-V2-20261119', 'Eldercare-MCA-Interleave-V3-20261119')) {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($null -eq $task) { continue }
    $info = $task | Get-ScheduledTaskInfo -ErrorAction Stop
    [pscustomobject]@{
        name = $taskName
        state = [string]$task.State
        actionCount = @($task.Actions).Count
        execute = $task.Actions[0].Execute
        arguments = $task.Actions[0].Arguments
        workingDirectory = $task.Actions[0].WorkingDirectory
        lastTaskResult = $info.LastTaskResult
    }
})
$processRows = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction Stop | ForEach-Object {
    [pscustomobject]@{
        pid=$_.ProcessId; ppid=$_.ParentProcessId; name=$_.Name
        commandLine=$_.CommandLine
        createdAtUtc=$(if ($_.CreationDate) { $_.CreationDate.ToUniversalTime().ToString('o') } else { $null })
    }
})
@{tasks=$taskRows; processes=$processRows} | ConvertTo-Json -Compress -Depth 4
'''


def _time(value):
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return moment.astimezone(timezone.utc) if moment.tzinfo else None
    except ValueError:
        return None


def _age(value, now):
    moment = _time(value)
    return max(0, (now - moment).total_seconds()) if moment and moment <= now else None


def _verified_startup_age(process, now, argument, value):
    command = process.get('commandLine')
    if not isinstance(command, str) or not re.search(
            r'(?:^|\s)' + re.escape(argument) + r'\s+' + re.escape(value) + r'(?=\s|$)',
            command):
        return None
    age = _age(process.get('createdAtUtc'), now)
    return age if age is not None and age <= MISSING_CHILD_GRACE_SECONDS else None


def _script_processes(processes, script):
    pattern = re.compile(r'(?:^|[\s/])' + re.escape(script.lower()) + r'(?=["\s]|$)')
    found = []
    for item in processes:
        if not isinstance(item, dict) or str(item.get('name', '')).lower() not in ('python.exe', 'pythonw.exe'):
            continue
        command = item.get('commandLine')
        if (isinstance(command, str) and pattern.search(command.replace('\\', '/').lower())
                and type(item.get('pid')) is int and item['pid'] > 0
                and type(item.get('ppid')) is int and item['ppid'] >= 0):
            found.append(item)
    return found


def runtime_processes(processes):
    """只保留采集链的 Python 进程，避免无关进程使双读误报。"""
    names = ('run-mca-stage-handoff.py', 'run-mca-area-first-pages-auto.py',
             'collect-mca-area-first-pages.py',
             'collect-mca-area-first-pages-v3.py',
             'collect-mca-incremental-details.py',
             'collect-mca-incremental-details-v3.py',
             'run-mca-observed-stage-handoff.py', 'run-mca-interleave-v2.py',
             'run-mca-interleave-v3.py')
    selected = {item['pid']: item for name in names
                for item in _script_processes(processes, name)}
    return [selected[pid] for pid in sorted(selected)]


def _task_action_ok(task, script, project):
    if not isinstance(task, dict) or task.get('actionCount', 1) != 1:
        return False
    try:
        execute = str(task['execute']).replace('\\', '/').rsplit('/', 1)[-1].lower()
        directory = Path(str(task['workingDirectory'])).resolve()
        arguments = str(task['arguments']).replace('\\', '/').strip().lower()
        allowed_arguments = {script.lower()}
        if script == TASK_SCRIPTS['stage']:
            allowed_arguments.add(f'{script.lower()} --interleave-details')
        return (execute in ('python.exe', 'pythonw.exe')
                and directory == Path(project).resolve() and arguments in allowed_arguments)
    except (KeyError, OSError, ValueError):
        return False


def _v2_task_action_ok(task, project):
    return _versioned_task_action_ok(task, project, 'v2')


def _versioned_task_action_ok(task, project, version):
    if not isinstance(task, dict) or task.get('actionCount', 1) != 1:
        return False
    try:
        execute = str(task['execute']).replace(chr(92), '/').rsplit('/', 1)[-1].lower()
        directory = Path(str(task['workingDirectory'])).resolve()
        arguments = shlex.split(str(task['arguments']), posix=False)
        if len(arguments) != 2 or arguments[1] != '--once':
            return False
        script = arguments[0].strip('"')
        script_path = Path(script)
        if not script_path.is_absolute():
            script_path = directory / script_path
        return (execute in ('python.exe', 'pythonw.exe')
                and directory == Path(project).resolve()
                and script_path.resolve() == (directory / f'scripts/run-mca-interleave-{version}.py').resolve())
    except (KeyError, OSError, ValueError):
        return False


def _verify_v2_provenance(root, status):
    """Validate V1 migration proof and immutable V2 checkpoints without site I/O."""
    if root is None or not isinstance(status, dict):
        return False
    try:
        module = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v2.py'),
                                run_name='mca_health_v2')
        members = module['modules']()
        proof, attestation_sha = module['verify_original'](root, members)
        if (status.get('schemaVersion') != 1
                or status.get('kind') != 'mca-reviewed-interleave-v2'
                or status.get('recoveryAttestationSha256') != attestation_sha
                or status.get('oldStageStatusSha256') != proof['oldStageStatusSha256']
                or status.get('oldCheckpointSha256') != proof['oldCheckpointSha256']
                or status.get('implementationSha256') != module['implementation']()
                or status.get('publishable') is not False):
            return False
        if status.get('phase') == 'waiting':
            module['verify_history'](root, status, proof)
        elif status.get('phase') in ('running', 'blocked'):
            # A live child can advance the mutable manifests; validate only
            # the immutable last checkpoint pointer at this point.
            count = status.get('completedCycles')
            if type(count) is not int or not 0 <= count < 9990:
                return False
            if count:
                name = status.get('checkpointName')
                if name != f'cycle-{count:04d}.json':
                    return False
                checkpoint = Path(root) / 'batch-runs/interleave-v2-checkpoints' / name
                if module['sha'](checkpoint.read_bytes()) != status.get('checkpointSha256'):
                    return False
            elif status.get('checkpointName') is not None or status.get('checkpointSha256') is not None:
                return False
        else:
            return False
        return True
    except (OSError, ValueError, RuntimeError, TypeError, KeyError):
        return False


def _verify_v3_provenance(root, status):
    """Validate the V3 migration proof and last immutable checkpoint."""
    if root is None or not isinstance(status, dict):
        return False
    try:
        module = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                                run_name='mca_health_v3')
        members = module['modules']()
        proof, attestation_sha = module['verify_migration'](root, members)
        if (status.get('schemaVersion') != 1
                or status.get('kind') != 'mca-reviewed-interleave-v3'
                or status.get('recoveryAttestationSha256') != attestation_sha
                or status.get('implementationSha256') != module['implementation']()
                or status.get('publishable') is not False):
            return False
        if status.get('phase') == 'waiting':
            module['verify_history'](root, status, proof)
        elif status.get('phase') in ('running', 'blocked'):
            count = status.get('completedCycles')
            if type(count) is not int or not 0 <= count < 9990:
                return False
            if count:
                name = status.get('checkpointName')
                if name != f'cycle-{count:04d}.json':
                    return False
                checkpoint = (Path(root) / 'batch-runs/interleave-v3-checkpoints'
                              / name)
                if module['sha'](checkpoint.read_bytes()) != status.get('checkpointSha256'):
                    return False
            elif status.get('checkpointName') is not None or status.get('checkpointSha256') is not None:
                return False
        else:
            return False
        return True
    except (OSError, ValueError, RuntimeError, TypeError, KeyError):
        return False


def _assess_v2_runtime(report, *, health, tasks, processes, status,
                       child, project, root, now):
    def result(state, code, exit_code=1, *, live=False):
        report.update(state=state, code=code, exitCode=exit_code,
                      processLivenessVerified=live)
        return report

    if not isinstance(tasks, dict) or not isinstance(processes, list):
        return result('unavailable', 'windows_snapshot_invalid', 2)
    if not _v2_task_action_ok(tasks.get('v2'), project):
        return result('attention', 'v2_task_action_mismatch')
    if tasks['v2'].get('state') not in ('Ready', 'Running'):
        return result('attention', 'v2_task_not_enabled')
    if any(tasks.get(key, {}).get('state') != 'Disabled' for key in ('stage', 'observed')):
        return result('attention', 'v2_old_task_enabled')
    if health.get('cooldown', {}).get('state') == 'invalid':
        return result('attention', 'invalid_cooldown')
    if health.get('hourlyBudget', {}).get('state') == 'invalid':
        return result('attention', 'invalid_hourly_budget')
    if not _verify_v2_provenance(root, status):
        return result('attention', 'v2_provenance_invalid')
    if status.get('stage') == 'incremental-detail-controller':
        report['currentStage'] = 'incrementalDetails'
    if status.get('phase') == 'blocked':
        return result('attention', 'v2_stage_blocked')
    if health.get('cooldown', {}).get('state') == 'active':
        return result('attention', 'rate_limit_cooldown')
    v2 = _script_processes(processes, 'run-mca-interleave-v2.py')
    old = (_script_processes(processes, 'run-mca-stage-handoff.py')
           + _script_processes(processes, 'run-mca-observed-stage-handoff.py'))
    first = _script_processes(processes, 'collect-mca-area-first-pages.py')
    detail = _script_processes(processes, 'collect-mca-incremental-details.py')
    if old or any(len(group) > 1 for group in (v2, first, detail)):
        return result('attention', 'duplicate_collection_process')
    if status.get('phase') == 'waiting':
        if tasks['v2']['state'] == 'Running' and not v2:
            return result('attention', 'v2_process_missing')
        if tasks['v2']['state'] == 'Ready' and v2:
            return result('attention', 'v2_process_without_running_task')
        if first or detail:
            return result('attention', 'v2_orphan_child_process')
        if health.get('hourlyBudget', {}).get('state') == 'exhausted':
            return result('waiting', 'hourly_budget_wait', 0, live=bool(v2))
        return result('waiting', 'v2_scheduler_waiting', 0, live=bool(v2))
    if status.get('phase') != 'running':
        return result('attention', 'v2_phase_invalid')
    if tasks['v2']['state'] != 'Running' or not v2:
        return result('attention', 'v2_process_missing')
    stage = status.get('stage')
    if stage == 'first-page-controller':
        wanted = status.get('activeFirstPageRunId')
        group = first
        code = 'v2_first_pages_collecting'
    elif stage == 'incremental-detail-controller':
        wanted = status.get('activeDetailRunId')
        group = detail
        code = 'v2_incremental_details_collecting'
        report['currentStage'] = 'incrementalDetails'
    else:
        return result('attention', 'v2_stage_invalid')
    if (not isinstance(wanted, str) or child is not None and child.get('runId') != wanted):
        return result('attention', 'v2_child_status_mismatch')
    direct = [item for item in group if item['ppid'] == v2[0]['pid']]
    if not direct:
        age = _age(status.get('startedAtUtc'), now)
        if age is not None and age <= MISSING_CHILD_GRACE_SECONDS and child is None:
            return result('waiting', 'v2_child_starting', 0, live=True)
        return result('attention', 'v2_child_process_missing', live=True)
    if child is None:
        age = _verified_startup_age(direct[0], now, '--run-id', wanted)
        if age is None:
            return result('attention', 'v2_child_status_mismatch', live=True)
        report['noProgressSeconds'] = int(age)
        report['lastSuccessfulResponseAtUtc'] = None
        return result('waiting', 'v2_child_status_starting', 0, live=True)
    started = _time(child.get('startedAtUtc'))
    if child.get('phase') != 'running' or started is None or started > now:
        return result('attention', 'v2_child_status_mismatch', live=True)
    source = (health.get('stages', {}).get('firstPages', {}).get('lastSuccessfulResponseAtUtc')
              if stage == 'first-page-controller' else
              health.get('incrementalDetail', {}).get('lastVerifiedResponseAtUtc'))
    last = _time(source)
    if last is None or last < started or last > now:
        last = None
    report['lastSuccessfulResponseAtUtc'] = last.isoformat() if last else None
    report['noProgressSeconds'] = int((now - (last or started)).total_seconds())
    if report['noProgressSeconds'] > MAX_IDLE_SECONDS:
        return result('attention', 'collection_stalled', live=True)
    return result('healthy', code, 0, live=True)


def _assess_v3_runtime(report, *, health, tasks, processes, status,
                       child, project, root, now):
    def result(state, code, exit_code=1, *, live=False):
        report.update(state=state, code=code, exitCode=exit_code,
                      processLivenessVerified=live)
        return report

    if not isinstance(tasks, dict) or not isinstance(processes, list):
        return result('unavailable', 'windows_snapshot_invalid', 2)
    if not _versioned_task_action_ok(tasks.get('v3'), project, 'v3'):
        return result('attention', 'v3_task_action_mismatch')
    if tasks['v3'].get('state') not in ('Ready', 'Running'):
        return result('attention', 'v3_task_not_enabled')
    if any(tasks.get(key, {}).get('state') != 'Disabled'
           for key in ('stage', 'observed', 'v2')):
        return result('attention', 'v3_old_task_enabled')
    if health.get('cooldown', {}).get('state') == 'invalid':
        return result('attention', 'invalid_cooldown')
    if health.get('hourlyBudget', {}).get('state') == 'invalid':
        return result('attention', 'invalid_hourly_budget')
    if not _verify_v3_provenance(root, status):
        return result('attention', 'v3_provenance_invalid')
    if status.get('stage') == 'incremental-detail-controller':
        report['currentStage'] = 'incrementalDetails'
    if status.get('phase') == 'blocked':
        return result('attention', 'v3_stage_blocked')
    if health.get('cooldown', {}).get('state') == 'active':
        return result('attention', 'rate_limit_cooldown')
    v3 = _script_processes(processes, 'run-mca-interleave-v3.py')
    v2 = _script_processes(processes, 'run-mca-interleave-v2.py')
    old = (_script_processes(processes, 'run-mca-stage-handoff.py')
           + _script_processes(processes, 'run-mca-observed-stage-handoff.py'))
    first = _script_processes(processes, 'collect-mca-area-first-pages-v3.py')
    detail = _script_processes(processes, 'collect-mca-incremental-details-v3.py')
    legacy_detail = _script_processes(processes, 'collect-mca-incremental-details.py')
    if (v2 or old or legacy_detail or any(len(group) > 1
                                          for group in (v3, first, detail))):
        return result('attention', 'duplicate_collection_process')
    if status.get('phase') == 'waiting':
        if tasks['v3']['state'] == 'Running' and not v3:
            return result('attention', 'v3_process_missing')
        if tasks['v3']['state'] == 'Ready' and v3:
            return result('attention', 'v3_process_without_running_task')
        if first or detail:
            return result('attention', 'v3_orphan_child_process')
        if health.get('hourlyBudget', {}).get('state') == 'exhausted':
            return result('waiting', 'hourly_budget_wait', 0, live=bool(v3))
        return result('waiting', 'v3_scheduler_waiting', 0, live=bool(v3))
    if status.get('phase') != 'running':
        return result('attention', 'v3_phase_invalid')
    if tasks['v3']['state'] != 'Running' or len(v3) != 1:
        return result('attention', 'v3_process_missing')
    if status.get('stage') == 'first-page-controller':
        wanted = status.get('activeFirstPageRunId')
        group = first
        code = 'v3_first_pages_collecting'
    elif status.get('stage') == 'incremental-detail-controller':
        wanted = status.get('activeDetailRunId')
        group = detail
        code = 'v3_incremental_details_collecting'
    else:
        return result('attention', 'v3_stage_invalid')
    if not isinstance(wanted, str) or child is not None and child.get('runId') != wanted:
        return result('attention', 'v3_child_status_mismatch')
    direct = [item for item in group if item['ppid'] == v3[0]['pid']]
    if not direct:
        age = _age(status.get('startedAtUtc'), now)
        if age is not None and age <= MISSING_CHILD_GRACE_SECONDS and child is None:
            return result('waiting', 'v3_child_starting', 0, live=True)
        return result('attention', 'v3_child_process_missing', live=True)
    if child is None:
        age = _verified_startup_age(direct[0], now, '--run-id', wanted)
        if age is None:
            return result('attention', 'v3_child_status_mismatch', live=True)
        report['lastSuccessfulResponseAtUtc'] = None
        report['noProgressSeconds'] = int(age)
        return result('waiting', 'v3_child_status_starting', 0, live=True)
    started = _time(child.get('startedAtUtc'))
    if child.get('phase') != 'running' or started is None or started > now:
        return result('attention', 'v3_child_status_mismatch', live=True)
    source = (health.get('stages', {}).get('firstPages', {}).get('lastSuccessfulResponseAtUtc')
              if status['stage'] == 'first-page-controller' else
              health.get('incrementalDetail', {}).get('lastVerifiedResponseAtUtc'))
    last = _time(source)
    if last is None or last < started or last > now:
        last = None
    report['lastSuccessfulResponseAtUtc'] = last.isoformat() if last else None
    report['noProgressSeconds'] = int((now - (last or started)).total_seconds())
    if report['noProgressSeconds'] > MAX_IDLE_SECONDS:
        return result('attention', 'collection_stalled', live=True)
    return result('healthy', code, 0, live=True)


def stable_observation(first, second, first_stage, second_stage,
                       first_child, second_child):
    """发现非原子读中进度变化，就不认证该快照。"""
    def without_clock(value):
        value = dict(value)
        value.pop('auditedAtUtc', None)
        return value
    return (without_clock(first) == without_clock(second)
            and first_stage == second_stage and first_child == second_child)


def assess_runtime(*, health, tasks, processes, stage_status, first_page_status,
                   observed_status, project, now, v2_status=None, v2_child_status=None,
                   v3_status=None, v3_child_status=None,
                   root=None):
    """只依据本机快照判断任务动作、父子进程链、限额和采集进展。"""
    first = health.get('stages', {}).get('firstPages', {})
    counts = first.get('reportedCounts', {})
    active_first = (isinstance(stage_status, dict) and stage_status.get('phase') == 'running'
                    and stage_status.get('stage') == 'first-page-controller')
    first_run_id = stage_status.get('activeFirstPageRunId') if active_first else None
    first_status_mismatch = (active_first and first_run_id is not None
                             and isinstance(first_page_status, dict)
                             and first_page_status.get('runId') != first_run_id)
    first_started = (_time(first_page_status.get('startedAtUtc'))
                     if isinstance(first_page_status, dict) else None)
    first_progress_ok = (active_first and not first_status_mismatch
                         and isinstance(first_page_status, dict)
                         and first_page_status.get('phase') == 'running'
                         and first_started is not None and first_started <= now)
    first_last = _time(first.get('lastSuccessfulResponseAtUtc'))
    first_last_for_run = (first_last if first_progress_ok and first_last is not None
                          and first_started <= first_last <= now else None)
    active_detail = (isinstance(stage_status, dict) and stage_status.get('phase') == 'running'
                     and stage_status.get('stage') == 'incremental-detail-controller')
    detail = health.get('incrementalDetail') if active_detail else None
    detail_status = detail.get('status') if isinstance(detail, dict) else None
    started = _time(detail_status.get('startedAtUtc')) if isinstance(detail_status, dict) else None
    response_time = detail.get('lastVerifiedResponseAtUtc') if isinstance(detail, dict) else None
    last = _time(response_time)
    detail_status_ok = (isinstance(detail_status, dict)
                        and detail_status.get('runId') == stage_status.get('activeDetailRunId')
                        and detail_status.get('phase') == 'running'
                        and started is not None and started <= now)
    detail_progress_ok = (detail_status_ok and (response_time is None
                          or last is not None and started <= last <= now))
    progress_anchor = (last or started) if detail_progress_ok else None
    if detail_progress_ok:
        reported_last = last.isoformat() if last else None
        reported_idle = int((now - progress_anchor).total_seconds())
    elif first_progress_ok:
        reported_last = first_last_for_run.isoformat() if first_last_for_run else None
        reported_idle = int((now - (first_last_for_run or first_started)).total_seconds())
    elif ((active_detail and detail_status is None)
          or (active_first and first_page_status is None)):
        reported_last = None
        reported_idle = None
    else:
        reported_last = health.get('lastSuccessfulResponseAtUtc')
        reported_idle = health.get('noProgressSeconds')
    report = {
        'schemaVersion': 1, 'auditedAtUtc': now.isoformat(),
        'state': 'attention', 'code': 'unclassified', 'exitCode': 1,
        'readOnly': True, 'processLivenessVerified': False,
        'snapshotVerified': False, 'nationalComplete': False, 'publishable': False,
        'currentStage': health.get('currentStage'),
        'counts': {key: counts.get(key) if type(counts.get(key)) is int else None
                   for key in ('seedCount', 'completedAreaCount', 'pendingAreaCount')},
        'lastSuccessfulResponseAtUtc': reported_last,
        'noProgressSeconds': reported_idle,
        'cooldownState': health.get('cooldown', {}).get('state'),
        'hourlyBudgetState': health.get('hourlyBudget', {}).get('state'),
    }

    def result(state, code, exit_code=1, *, live=False):
        report.update(state=state, code=code, exitCode=exit_code,
                      processLivenessVerified=live)
        return report

    if v3_status is not None:
        return _assess_v3_runtime(
            report, health=health, tasks=tasks, processes=processes,
            status=v3_status, child=v3_child_status, project=project,
            root=root, now=now)
    if v2_status is not None:
        return _assess_v2_runtime(
            report, health=health, tasks=tasks, processes=processes,
            status=v2_status, child=v2_child_status, project=project,
            root=root, now=now)

    if not isinstance(tasks, dict) or not isinstance(processes, list):
        return result('unavailable', 'windows_snapshot_invalid', 2)
    for key in ('stage', 'observed'):
        if not _task_action_ok(tasks.get(key), TASK_SCRIPTS[key], project):
            return result('attention', key + '_task_action_mismatch')
        if tasks[key].get('state') not in ('Running', 'Ready'):
            return result('attention', key + '_task_not_enabled')
    if health.get('cooldown', {}).get('state') == 'invalid':
        return result('attention', 'invalid_cooldown')
    if health.get('hourlyBudget', {}).get('state') == 'invalid':
        return result('attention', 'invalid_hourly_budget')
    if health.get('cooldown', {}).get('state') == 'active':
        return result('attention', 'rate_limit_cooldown')
    current = health.get('currentStage')
    if health.get('stages', {}).get(current, {}).get('state') == 'blocked':
        return result('attention', 'collection_stage_blocked')
    if ((isinstance(stage_status, dict) and stage_status.get('phase') in ('blocked', 'failed'))
            or (isinstance(observed_status, dict)
                and observed_status.get('phase') in ('blocked', 'failed'))):
        return result('attention', 'handoff_blocked')

    stage = _script_processes(processes, 'run-mca-stage-handoff.py')
    auto = _script_processes(processes, 'run-mca-area-first-pages-auto.py')
    collectors = _script_processes(processes, 'collect-mca-area-first-pages.py')
    incremental = _script_processes(processes, 'collect-mca-incremental-details.py')
    observed = _script_processes(processes, 'run-mca-observed-stage-handoff.py')
    if any(len(group) > 1 for group in (stage, auto, collectors, incremental, observed)):
        return result('attention', 'duplicate_collection_process')
    if (tasks['stage']['state'] == 'Running'
            or isinstance(stage_status, dict) and stage_status.get('phase') == 'running'):
        if not stage:
            return result('attention', 'stage_process_missing')
        if tasks['stage']['state'] != 'Running':
            return result('attention', 'stage_task_not_running')
    elif stage:
        return result('attention', 'stage_process_without_running_task')
    if tasks['observed']['state'] == 'Running' and not observed:
        return result('attention', 'observed_process_missing')
    if tasks['observed']['state'] == 'Ready' and observed:
        return result('attention', 'observed_process_without_running_task')

    if active_detail:
        direct_detail = [item for item in incremental if item['ppid'] == stage[0]['pid']]
        if detail_status is None:
            run_id = stage_status.get('activeDetailRunId')
            age = (_verified_startup_age(direct_detail[0], now, '--run-id', run_id)
                   if direct_detail and isinstance(run_id, str) else None)
            if age is None:
                return result('attention', 'incremental_detail_status_mismatch')
            report['noProgressSeconds'] = int(age)
            return result('waiting', 'incremental_detail_status_starting', 0, live=True)
        if not detail_status_ok:
            return result('attention', 'incremental_detail_status_mismatch')
        if detail_status.get('error') or detail_status.get('rateLimited') is True:
            return result('attention', 'incremental_detail_failed')
        if not direct_detail:
            if (now - started).total_seconds() > MISSING_CHILD_GRACE_SECONDS:
                return result('attention', 'incremental_detail_collector_missing')
            return result('waiting', 'incremental_detail_collector_starting', 0, live=True)
        if not detail_progress_ok:
            return result('attention', 'incremental_detail_progress_invalid', live=True)
        if health.get('hourlyBudget', {}).get('state') == 'exhausted':
            return result('waiting', 'hourly_budget_wait', 0, live=True)
        if report['noProgressSeconds'] > MAX_IDLE_SECONDS:
            return result('attention', 'collection_stalled', live=True)
        return result('healthy', 'incremental_details_collecting', 0, live=True)

    if active_first:
        direct_auto = [item for item in auto if item['ppid'] == stage[0]['pid']]
        if first_page_status is None:
            age = (_verified_startup_age(direct_auto[0], now, '--batch-prefix',
                                         'firstpage-20261119-auto')
                   if direct_auto and isinstance(first_run_id, str) and re.fullmatch(
                       r'firstpage-20261119-auto-[0-9]{4}', first_run_id) else None)
            if age is None:
                return result('attention', 'first_page_status_mismatch')
            report['noProgressSeconds'] = int(age)
            return result('waiting', 'first_page_status_starting', 0, live=True)
        if first_status_mismatch:
            return result('attention', 'first_page_status_mismatch')
        if not direct_auto:
            if (_age(stage_status.get('startedAtUtc'), now) or 0) > MISSING_CHILD_GRACE_SECONDS:
                return result('attention', 'first_page_controller_missing')
            return result('waiting', 'first_page_controller_starting', 0, live=True)
        if isinstance(first_page_status, dict) and first_page_status.get('phase') == 'running':
            direct_collector = [item for item in collectors
                                if item['ppid'] == direct_auto[0]['pid']]
            if not direct_collector:
                if (_age(first_page_status.get('startedAtUtc'), now) or 0) > MISSING_CHILD_GRACE_SECONDS:
                    return result('attention', 'collector_process_missing')
                return result('waiting', 'collector_starting', 0, live=True)
        if health.get('hourlyBudget', {}).get('state') == 'exhausted':
            return result('waiting', 'hourly_budget_wait', 0, live=True)
        no_progress = report['noProgressSeconds']
        if no_progress is None:
            no_progress = _age(stage_status.get('startedAtUtc'), now)
        if type(no_progress) in (int, float) and no_progress > MAX_IDLE_SECONDS:
            return result('attention', 'collection_stalled', live=True)
        return result('healthy', 'first_pages_collecting', 0, live=True)

    if stage_status is None and current == 'firstPages':
        return result('attention', 'stage_status_missing')
    if current == 'firstPages' and first.get('state') != 'reported_complete':
        if health.get('hourlyBudget', {}).get('state') == 'exhausted':
            return result('waiting', 'hourly_budget_wait', 0)
        if (health.get('noProgressSeconds') or 0) > MAX_IDLE_SECONDS:
            return result('attention', 'collection_stalled')
        return result('waiting', 'stage_scheduler_waiting', 0)
    if current is not None:
        return result('waiting', 'observed_handoff_waiting', 0,
                      live=bool(observed and tasks['observed']['state'] == 'Running'))
    return result('waiting', 'local_stages_reported_complete', 0)


def _read_status(path):
    value, state = HEALTH['read_object'](path)
    if state == 'invalid':
        raise ValueError('invalid_local_status')
    return value


def _incremental_detail_observation(root, stage_status, now):
    run_id = stage_status.get('activeDetailRunId')
    if not isinstance(run_id, str) or not re.fullmatch(r'inc-[0-9]{8}-[0-9]{4}', run_id):
        return {'status': None, 'lastVerifiedResponseAtUtc': None}
    output = root / 'national-incremental-details-20261119'
    status = _read_status(output / 'batch-runs' / f'{run_id}.status.json')
    last = None
    started = _time(status.get('startedAtUtc')) if isinstance(status, dict) else None
    if started is not None and started <= now:
        for path in (output / 'detail-checkpoints').glob('*/*.json'):
            if path.stat().st_mtime < started.timestamp():
                continue
            wrapper, state = HEALTH['read_object'](path)
            if state != 'present':
                raise ValueError('invalid_incremental_detail_checkpoint')
            DETAIL['checked_detail_wrapper'](path.stem, path.parent.name, wrapper)
            fetched = _time(wrapper.get('fetchedAtUtc'))
            if fetched is None:
                raise ValueError('invalid_incremental_detail_response_time')
            if started <= fetched <= now and (last is None or fetched > last):
                last = fetched
    return {'status': status, 'lastVerifiedResponseAtUtc': last.isoformat() if last else None}


def _local_observation(root, now):
    health = HEALTH['snapshot'](root, now=now)
    stage = _read_status(root / 'batch-runs/stage-handoff.status.json')
    v2 = _read_status(root / 'batch-runs/interleave-v2.status.json')
    v3 = _read_status(root / 'batch-runs/interleave-v3.status.json')
    if (isinstance(v2, dict) or isinstance(v3, dict)) and (
            health.get('hourlyBudget', {}).get('state') == 'invalid'
            or health.get('cooldown', {}).get('state') == 'invalid'):
        # The full response scan can cross a new budget reservation. Re-read
        # shared limits once with a fresh clock; persistent invalidity remains.
        cooldown, budget = HEALTH['shared_limits'](root, datetime.now(timezone.utc))
        health['cooldown'] = cooldown
        health['hourlyBudget'] = budget
    first_runs = root / 'national-area-first-pages-20261119/batch-runs'
    active_first_run = (stage.get('activeFirstPageRunId')
                        if isinstance(stage, dict) and stage.get('phase') == 'running'
                        and stage.get('stage') == 'first-page-controller' else None)
    if active_first_run is not None:
        child = (_read_status(first_runs / f'{active_first_run}.status.json')
                 if isinstance(active_first_run, str) and re.fullmatch(
                     r'firstpage-20261119-auto-[0-9]{4}', active_first_run) else None)
    else:
        child_paths = sorted(first_runs.glob('firstpage-20261119-auto-*.status.json'))
        child = _read_status(child_paths[-1]) if child_paths else None
    if (isinstance(stage, dict) and stage.get('phase') == 'running'
            and stage.get('stage') == 'incremental-detail-controller'):
        health['incrementalDetail'] = _incremental_detail_observation(root, stage, now)
    v2_child = None
    if isinstance(v2, dict) and v2.get('phase') == 'running':
        if v2.get('stage') == 'first-page-controller':
            run_id = v2.get('activeFirstPageRunId')
            if isinstance(run_id, str) and re.fullmatch(
                    r'firstpage-20261119-auto-[0-9]{4}', run_id):
                v2_child = _read_status(first_runs / f'{run_id}.status.json')
        elif v2.get('stage') == 'incremental-detail-controller':
            health['incrementalDetail'] = _incremental_detail_observation(root, v2, now)
            v2_child = health['incrementalDetail']['status']
    v3_child = None
    if isinstance(v3, dict) and v3.get('phase') == 'running':
        if v3.get('stage') == 'first-page-controller':
            run_id = v3.get('activeFirstPageRunId')
            if isinstance(run_id, str) and re.fullmatch(
                    r'firstpage-20261119-auto-[0-9]{4}', run_id):
                v3_child = _read_status(first_runs / f'{run_id}.status.json')
        elif v3.get('stage') == 'incremental-detail-controller':
            health['incrementalDetail'] = _incremental_detail_observation(root, v3, now)
            v3_child = health['incrementalDetail']['status']
    return {
        'health': health,
        'stage': stage,
        'v2': v2,
        'v2Child': v2_child,
        'v3': v3,
        'v3Child': v3_child,
        'observed': _read_status(root / 'batch-runs/observed-stage-handoff.status.json'),
        'child': child,
    }


def _windows_observation():
    completed = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', POWERSHELL_READ],
        capture_output=True, text=True, encoding='utf-8', errors='replace',
        timeout=30, check=False)
    if completed.returncode != 0:
        raise RuntimeError('windows_probe_failed')
    value = json.loads(completed.stdout)
    if (not isinstance(value, dict) or not isinstance(value.get('tasks'), list)
            or not isinstance(value.get('processes'), list)):
        raise ValueError('windows_probe_invalid')
    tasks = {key: next((row for row in value['tasks'] if row.get('name') == name), None)
             for key, name in TASK_NAMES.items()}
    return {'tasks': tasks, 'processes': runtime_processes(value['processes'])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    try:
        # 两次读取包含进度与进程的整个本机快照；变动时重采一次。
        for _ in range(2):
            before = _local_observation(args.root, now)
            windows_before = _windows_observation()
            after = _local_observation(args.root, now)
            windows_after = _windows_observation()
            if (stable_observation(before['health'], after['health'],
                                   before['stage'], after['stage'],
                                   before['child'], after['child'])
                    and before.get('v2') == after.get('v2')
                    and before.get('v2Child') == after.get('v2Child')
                    and before.get('v3') == after.get('v3')
                    and before.get('v3Child') == after.get('v3Child')
                    and before['observed'] == after['observed']
                    and windows_before == windows_after):
                assessment_now = datetime.now(timezone.utc)
                report = assess_runtime(
                    health=after['health'], tasks=windows_after['tasks'],
                    processes=windows_after['processes'],
                    stage_status=after['stage'], first_page_status=after['child'],
                    observed_status=after['observed'], project=PROJECT,
                    now=assessment_now, v2_status=after.get('v2'),
                    v2_child_status=after.get('v2Child'),
                    v3_status=after.get('v3'),
                    v3_child_status=after.get('v3Child'), root=args.root)
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return report['exitCode']
        code = 'snapshot_changed_during_read'
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        code = 'runtime_snapshot_unavailable'
    print(json.dumps({'schemaVersion': 1, 'state': 'unavailable', 'code': code,
                      'exitCode': 2, 'readOnly': True, 'nationalComplete': False,
                      'snapshotVerified': False, 'publishable': False}))
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
