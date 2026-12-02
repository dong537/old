"""Read-only, bounded MCA runtime check for a separately reviewed V5 bridge."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time


PROJECT = Path(__file__).resolve().parents[1]
SCHEDULER_SCRIPT = (PROJECT / 'scripts/run-mca-v5-continuation-scheduled.py').resolve()

TASK_NAMES = (
    'Eldercare-MCA-FirstPages-Handoff',
    'Eldercare-MCA-Interleave-V2-20261119',
    'Eldercare-MCA-Interleave-V3-20261119',
    'Eldercare-MCA-Observed-Stage-Handoff-20261119',
    'Eldercare-MCA-Roots-20261119',
    'Eldercare-MCA-Stage-Handoff-20261119',
    'Eldercare-MCA-Tree-20261119',
    'Eldercare-MCA-Tree-Auto-20261119',
    'Eldercare-MCA-Interleave-V4-Continuation-20261120',
)
TASKS_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
    '$names=@(' + ','.join("'" + name + "'" for name in TASK_NAMES) + ');'
    "$rows=@(Get-ScheduledTask -TaskPath '\\' -TaskName $names -ErrorAction Stop | "
    "ForEach-Object {[pscustomobject]@{name=$_.TaskName;state=[string]$_.State}});"
    'ConvertTo-Json -InputObject $rows -Compress -Depth 3'
)
PROCESSES_SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
    '$rows=@(Get-CimInstance Win32_Process '
    '-Filter "Name=\'python.exe\' OR Name=\'pythonw.exe\'" '
    '-ErrorAction Stop | ForEach-Object '
    '{[pscustomobject]@{pid=$_.ProcessId;name=$_.Name;commandLine=$_.CommandLine}});'
    'ConvertTo-Json -InputObject $rows -Compress -Depth 3'
)
COLLECTOR_SCRIPT = re.compile(
    r'(?:^|[\s"/])(?:run|collect|fetch|probe|recapture)-mca-'
    r'[a-z0-9-]+\.py(?=$|[\s"])')


class RuntimeProbeError(RuntimeError):
    """Stage-specific failure that never includes process command lines."""

    def __init__(self, stage: str, reason: str, elapsed_ms: int | None = None):
        self.stage = stage
        self.reason = reason
        self.elapsed_ms = elapsed_ms
        super().__init__(f'local_runtime_probe:{stage}:{reason}')


def _read_stage(stage: str, script: str, timeout: int, runner) -> tuple[object, int]:
    started = time.perf_counter()
    try:
        result = runner(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
            capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        raise RuntimeProbeError(stage, 'timeout',
                                round((time.perf_counter() - started) * 1000)) from error
    except OSError as error:
        raise RuntimeProbeError(stage, 'spawn_failed',
                                round((time.perf_counter() - started) * 1000)) from error
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    if result.returncode != 0:
        raise RuntimeProbeError(stage, 'command_failed', elapsed_ms)
    try:
        return json.loads(result.stdout), elapsed_ms
    except (TypeError, ValueError) as error:
        raise RuntimeProbeError(stage, 'invalid_json', elapsed_ms) from error


def _validated_tasks(rows: object, elapsed_ms: int) -> dict[str, str]:
    if not isinstance(rows, list) or len(rows) != len(TASK_NAMES):
        raise RuntimeProbeError('tasks', 'incomplete', elapsed_ms)
    states: dict[str, str] = {}
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'name', 'state'}
                or not isinstance(row['name'], str)
                or not isinstance(row['state'], str)
                or row['name'] in states):
            raise RuntimeProbeError('tasks', 'invalid_shape', elapsed_ms)
        states[row['name']] = row['state']
    if set(states) != set(TASK_NAMES):
        raise RuntimeProbeError('tasks', 'incomplete', elapsed_ms)
    if any(state != 'Disabled' for state in states.values()):
        raise RuntimeProbeError('tasks', 'task_not_disabled', elapsed_ms)
    return states


def _trusted_scheduler_parent(command: str, process_name: str,
                              allowed_modes: tuple[str, ...]) -> bool:
    try:
        words = [word.strip('"') for word in shlex.split(command, posix=False)]
        return (len(words) == 7
                and Path(words[0]).name.lower() == process_name
                and Path(words[1]).is_absolute()
                and Path(words[1]).resolve() == SCHEDULER_SCRIPT
                and words[2].removeprefix('--') in allowed_modes
                and words[2].startswith('--')
                and words[3:] == ['--max-areas', '10', '--max-ids', '5'])
    except ValueError:
        return False


def _require_no_collectors(rows: object, scheduler_parent_pid: int | None,
                           allowed_modes: tuple[str, ...],
                           elapsed_ms: int) -> None:
    if not isinstance(rows, list):
        raise RuntimeProbeError('processes', 'invalid_shape', elapsed_ms)
    seen: set[int] = set()
    parent_observed = False
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'pid', 'name', 'commandLine'}
                or type(row['pid']) is not int or row['pid'] <= 0
                or row['pid'] in seen
                or row['name'] not in ('python.exe', 'pythonw.exe')):
            raise RuntimeProbeError('processes', 'invalid_shape', elapsed_ms)
        seen.add(row['pid'])
        if row['pid'] == os.getpid():
            continue
        if row['pid'] == scheduler_parent_pid:
            parent_observed = True
            if (not isinstance(row['commandLine'], str)
                    or not _trusted_scheduler_parent(
                        row['commandLine'], row['name'], allowed_modes)):
                raise RuntimeProbeError(
                    'processes', 'scheduler_parent_invalid', elapsed_ms)
            continue
        if not isinstance(row['commandLine'], str):
            raise RuntimeProbeError('processes', 'command_line_unavailable', elapsed_ms)
        if COLLECTOR_SCRIPT.search(row['commandLine'].replace('\\', '/').lower()):
            raise RuntimeProbeError('processes', 'collector_process_present', elapsed_ms)
    if scheduler_parent_pid is not None and not parent_observed:
        raise RuntimeProbeError('processes', 'scheduler_parent_missing', elapsed_ms)


def observe_quiet_runtime(*, scheduler_parent_pid: int | None = None,
                          scheduler_allowed_modes: tuple[str, ...] = ('run',),
                          task_timeout: int = 15,
                          process_timeout: int = 15, runner=None) -> dict:
    """Require all nine tasks disabled and no unapproved MCA Python process.

    The calling Python PID is always allowed. A parent scheduler PID is only
    allowed when it is this process's parent and its CIM command line matches
    the reviewed wrapper action. An unavailable observation blocks.
    """
    if (type(task_timeout) is not int or task_timeout <= 0
            or type(process_timeout) is not int or process_timeout <= 0):
        raise ValueError('probe timeouts must be positive whole seconds')
    if (not isinstance(scheduler_allowed_modes, tuple)
            or not scheduler_allowed_modes
            or len(set(scheduler_allowed_modes)) != len(scheduler_allowed_modes)
            or not set(scheduler_allowed_modes) <=
            {'run', 'preflight', 'adopt-current'}):
        raise ValueError('unreviewed scheduler parent mode')
    if (scheduler_parent_pid is not None and
            (type(scheduler_parent_pid) is not int
             or scheduler_parent_pid <= 0
             or scheduler_parent_pid != os.getppid())):
        raise ValueError('scheduler parent PID differs from OS parent')
    run = runner if runner is not None else subprocess.run
    task_rows, task_ms = _read_stage('tasks', TASKS_SCRIPT, task_timeout, run)
    states = _validated_tasks(task_rows, task_ms)
    process_rows, process_ms = _read_stage(
        'processes', PROCESSES_SCRIPT, process_timeout, run)
    _require_no_collectors(
        process_rows, scheduler_parent_pid, scheduler_allowed_modes, process_ms)
    return {
        'tasks': states,
        'processes': [],
        'timingsMs': {'tasks': task_ms, 'processes': process_ms},
        'observedAtUtc': datetime.now(timezone.utc).isoformat(),
    }
