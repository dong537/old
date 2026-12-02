"""One bounded V5 continuation cycle per reviewed hourly scheduled tick.

This wrapper does not install or enable a task. All receipts are outside the
MCA source inventory. A failed tick writes a V5 stop and disables its task;
there is no automatic retry or automatic recovery.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid


PROJECT = Path(__file__).resolve().parents[1]
CONTROLLER = PROJECT / 'scripts/run-mca-interleave-v5-continuation.py'
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
TASK_NAME = 'Eldercare-MCA-Interleave-V5-Continuation-20261120'
SCHEDULER_ROOT = (PROJECT / 'data/private/'
                  'mca-v5-continuation-scheduler-20261120').resolve()
ACK_DIR = SCHEDULER_ROOT / 'acks'
RUN_DIR = SCHEDULER_ROOT / 'runs'
# The collector checks this exact sentinel. Its .stop suffix is excluded from
# the JSON/JS source inventory, while run/ack receipts stay outside ROOT.
STOP_PATH = ROOT / 'batch-runs/interleave-v5-continuation.stop'
MAX_AREAS, MAX_IDS = 10, 5
BASELINE_SLOTS = 99  # Attested V4 cycle 7 (88) + interrupted first stage (11).


class GateError(RuntimeError):
    def __init__(self, reason_code: str):
        super().__init__(reason_code)
        self.reason_code = reason_code


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def exclusive(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                           0o600), 'wb') as output:
        output.write(canonical(value))
        output.flush()
        os.fsync(output.fileno())


def bounded(max_areas: int, max_ids: int) -> None:
    if (type(max_areas) is not int or type(max_ids) is not int
            or (max_areas, max_ids) != (MAX_AREAS, MAX_IDS)):
        raise GateError('batch_size_not_reviewed')


def ack_path(cycle: int) -> Path:
    if type(cycle) is not int or not 1 <= cycle < 9990:
        raise GateError('cycle_invalid')
    return ACK_DIR / f'cycle-{cycle:04d}.json'


def load_ack(cycle: int) -> dict | None:
    path = ack_path(cycle)
    if not path.exists():
        return None
    raw = path.read_bytes()
    value = json.loads(raw)
    if (not isinstance(value, dict) or raw != canonical(value)
            or value.get('schemaVersion') != 1
            or value.get('kind') != 'mca-v5-scheduler-reviewed-cycle'
            or value.get('cycleNumber') != cycle
            or value.get('phase') != 'ok'
            or value.get('source') not in ('manual-adoption', 'scheduled')
            or type(value.get('savedPageCount')) is not int
            or type(value.get('completedDetailCount')) is not int
            or type(value.get('cumulativeRequestSlots')) is not int
            or value['cumulativeRequestSlots'] < BASELINE_SLOTS
            or value.get('publishable') is not False):
        raise GateError('prior_ack_invalid')
    return value


def save_ack(value: dict) -> None:
    exclusive(ack_path(value['cycleNumber']), {
        'schemaVersion': 1,
        'kind': 'mca-v5-scheduler-reviewed-cycle',
        'verifiedAtUtc': now_utc(),
        **value,
    })


def record(value: dict) -> None:
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    name = f'{timestamp}-{uuid.uuid4().hex}.json'
    exclusive(RUN_DIR / name, {
        'schemaVersion': 1,
        'kind': 'mca-v5-scheduler-run',
        'recordedAtUtc': now_utc(),
        'publishable': False,
        **value,
    })


def emergency_stop(value: dict) -> None:
    if STOP_PATH.exists():
        raise GateError('v5_stop_already_present')
    exclusive(STOP_PATH, {
        'schemaVersion': 1,
        'kind': 'mca-v5-scheduler-emergency-stop',
        'stoppedAtUtc': now_utc(),
        'reasonCode': value.get('reasonCode', 'unknown'),
        'publishable': False,
    })


def disable_self() -> None:
    script = (
        "$ErrorActionPreference='Stop';"
        f"$task=Get-ScheduledTask -TaskPath '\\' -TaskName '{TASK_NAME}' "
        '-ErrorAction Stop;'
        'Disable-ScheduledTask -InputObject $task -ErrorAction Stop | Out-Null;'
        f"$state=[string](Get-ScheduledTask -TaskPath '\\' -TaskName '{TASK_NAME}' "
        "-ErrorAction Stop).State;"
        "if($state -ne 'Disabled'){exit 3}")
    result = subprocess.run(
        ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
        capture_output=True, text=True, timeout=45, check=False)
    if result.returncode != 0:
        raise GateError('self_disable_failed')


def invoke_json(name: str, action: str, *, max_areas: int = MAX_AREAS,
                max_ids: int = MAX_IDS) -> tuple[int, dict]:
    bounded(max_areas, max_ids)
    if name != 'controller' or action not in ('check', 'once', 'history'):
        raise GateError('unknown_child_command')
    command = [sys.executable, str(CONTROLLER), f'--{action}',
               '--max-areas', str(max_areas), '--max-ids', str(max_ids),
               '--scheduler-parent-pid', str(os.getpid())]
    if not Path(sys.executable).is_absolute() or not CONTROLLER.is_absolute():
        raise GateError('child_path_not_absolute')
    # A scheduled tick has check + prior history + once + post history. Keep
    # their combined ceiling below the task's PT2H hard stop, leaving time
    # to persist a stop/receipt and disable the task on failure.
    timeout = 3600 if action == 'once' else 300
    result = subprocess.run(command, cwd=PROJECT, capture_output=True,
                            text=True, timeout=timeout, check=False)
    try:
        if not isinstance(result.stdout, str):
            raise ValueError('child stdout must be text')
        lines = result.stdout.splitlines()
        if not lines or any(not line.strip() for line in lines):
            raise ValueError('child stdout has empty lines')
        if len(lines) == 1:
            value = json.loads(lines[0])
        elif len(lines) == 2 and action == 'once':
            first, value = (json.loads(line) for line in lines)
            cycle = value.get('cycle') if isinstance(value, dict) else None
            expected_run_id = (f'firstpage-20261119-auto-{cycle + 21:04d}'
                               if type(cycle) is int and 2 <= cycle < 9990
                               else None)
            if (not isinstance(first, dict)
                    or first.get('runId') != expected_run_id
                    or first.get('phase') != 'finished'
                    or first.get('publishable') is not False
                    or first.get('rateLimited') is not False
                    or first.get('error') is not None
                    or type(first.get('exitCode')) is not int
                    or first['exitCode'] not in (0, 1)
                    or type(first.get('newlySaved')) is not int
                    or not 1 <= first['newlySaved'] <= max_areas
                    or type(first.get('requestsThisRun')) is not int
                    or not first['newlySaved'] <= first['requestsThisRun'] <= max_areas + 1
                    or value.get('phase') not in
                        ('waiting', 'first_pages_complete', 'blocked')
                    or (value.get('phase') in ('waiting', 'first_pages_complete')
                        and (value.get('newListPages') != first['newlySaved']
                             or type(value.get('requestSlots')) is not int
                             or value['requestSlots'] < first['requestsThisRun']))):
                raise ValueError('unexpected first-page status line')
        else:
            raise ValueError('unexpected child stdout line count')
    except (TypeError, ValueError) as error:
        raise GateError(f'{action}_invalid_json') from error
    if not isinstance(value, dict):
        raise GateError(f'{action}_not_object')
    return result.returncode, value


def admitted_check(invoke, *, max_areas: int, max_ids: int) -> dict:
    code, value = invoke('controller', 'check', max_areas=max_areas,
                         max_ids=max_ids)
    if (code != 0 or value.get('schemaVersion') != 1
            or value.get('kind') != 'mca-v5-continuation'
            or value.get('phase') not in
                ('ready', 'waiting_capacity', 'first_pages_complete')
            or type(value.get('cycle')) is not int
            or not 1 <= value['cycle'] < 9990
            or type(value.get('savedPageCount')) is not int
            or type(value.get('completedDetailCount')) is not int
            or type(value.get('cumulativeRequestSlots')) is not int
            or value.get('requestsSent') != 0
            or any(value.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise GateError('controller_precheck_blocked')
    return value


def verified_prior(pre: dict, invoke, get_ack) -> dict:
    cycle = pre['cycle']
    if cycle < 2:
        raise GateError('manual_grey_required')
    ack = get_ack(cycle - 1)
    if ack is None:
        raise GateError('prior_ack_missing')
    if (ack.get('cycleNumber') != cycle - 1
            or ack.get('phase') != 'ok'
            or ack.get('checkpointSha256') !=
                pre.get('priorCheckpointSha256')
            or ack.get('savedPageCount') != pre['savedPageCount']
            or ack.get('completedDetailCount') !=
                pre['completedDetailCount']
            or ack.get('cumulativeRequestSlots') !=
                pre['cumulativeRequestSlots']
            or ack.get('publishable') is not False):
        raise GateError('prior_ack_invalid')
    code, history = invoke('controller', 'history',
                           max_areas=MAX_AREAS, max_ids=MAX_IDS)
    expected_phase = ('verified_first_pages_complete'
                      if pre['phase'] == 'first_pages_complete'
                      else 'verified_waiting')
    if (code != 0 or history.get('schemaVersion') != 1
            or history.get('kind') != 'mca-v5-continuation'
            or history.get('phase') != expected_phase
            or history.get('completedCycles') != cycle - 1
            or history.get('checkpointSha256') !=
                ack['checkpointSha256']
            or history.get('mirrorSnapshotSha256') !=
                ack['mirrorSnapshotSha256']
            or history.get('savedPageCount') != ack['savedPageCount']
            or history.get('completedDetailCount') !=
                ack['completedDetailCount']
            or history.get('cumulativeRequestSlots') !=
                ack['cumulativeRequestSlots']
            or history.get('requestsSent') != 0
            or any(history.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise GateError('prior_history_invalid')
    return history


def verified_result(pre: dict, once: dict, invoke) -> dict:
    code, proof = invoke('controller', 'history',
                         max_areas=MAX_AREAS, max_ids=MAX_IDS)
    terminal = once['phase'] == 'first_pages_complete'
    expected_phase = ('verified_first_pages_complete' if terminal
                      else 'verified_waiting')
    if (code != 0 or proof.get('schemaVersion') != 1
            or proof.get('kind') != 'mca-v5-continuation'
            or proof.get('phase') != expected_phase
            or proof.get('completedCycles') != pre['cycle']
            or proof.get('checkpointSha256') !=
                once['checkpointSha256']
            or proof.get('mirrorSnapshotSha256') !=
                once['mirrorSnapshotSha256']
            or proof.get('savedPageCount') !=
                pre['savedPageCount'] + once['newListPages']
            or proof.get('completedDetailCount') !=
                pre['completedDetailCount'] + once['newCompleteDetails']
            or proof.get('cumulativeRequestSlots') !=
                pre['cumulativeRequestSlots'] + once['requestSlots']
            or proof.get('requestsSent') != 0
            or any(proof.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise GateError('post_history_invalid')
    return proof


def run_cycle(*, invoke=invoke_json, load_ack=load_ack, save_ack=save_ack,
              record=record, stop=emergency_stop, disable=disable_self,
              max_areas: int = MAX_AREAS, max_ids: int = MAX_IDS,
              entry_error: str | None = None) -> dict:
    """One tick; cycle 1 is deliberately never run by the scheduler."""
    report = {'phase': 'running', 'startedAtUtc': now_utc(),
              'endedAtUtc': None, 'publishable': False}
    try:
        if entry_error is not None:
            raise GateError(entry_error)
        if Path.cwd().resolve() != PROJECT:
            raise GateError('project_working_directory_invalid')
        bounded(max_areas, max_ids)
        if STOP_PATH.exists():
            raise GateError('v5_stop_present')
        pre = admitted_check(invoke, max_areas=max_areas, max_ids=max_ids)
        report['cycle'] = pre['cycle']
        if pre['phase'] == 'first_pages_complete':
            verified_prior(pre, invoke, load_ack)
            disable()
            report.update(phase='terminal_verified', requestsSent=0,
                          cumulativeRequestSlots=pre['cumulativeRequestSlots'],
                          endedAtUtc=now_utc())
            record(report)
            return report
        verified_prior(pre, invoke, load_ack)
        if pre['phase'] == 'waiting_capacity':
            report.update(phase='waiting_capacity', requestsSent=0,
                          cumulativeRequestSlots=pre['cumulativeRequestSlots'],
                          endedAtUtc=now_utc())
            record(report)
            return report
        code, once = invoke('controller', 'once', max_areas=max_areas,
                            max_ids=max_ids)
        if code == 0 and once.get('phase') == 'waiting_capacity':
            if (once.get('schemaVersion') != 1
                    or once.get('kind') != 'mca-v5-continuation'
                    or once.get('cycle') != pre['cycle']
                    or once.get('requestsSent') != 0
                    or once.get('cumulativeRequestSlots') !=
                        pre['cumulativeRequestSlots']
                    or once.get('savedPageCount') != pre['savedPageCount']
                    or once.get('completedDetailCount') !=
                        pre['completedDetailCount']
                    or any(once.get(flag) is not False for flag in
                           ('nationalComplete', 'snapshotVerified', 'publishable'))):
                raise GateError('capacity_return_claims_requests')
            report.update(phase='waiting_capacity', requestsSent=0,
                          cumulativeRequestSlots=pre['cumulativeRequestSlots'],
                          endedAtUtc=now_utc())
            record(report)
            return report
        if (code != 0 or once.get('schemaVersion') != 1
                or once.get('kind') != 'mca-v5-continuation'
                or once.get('phase') not in ('waiting', 'first_pages_complete')
                or once.get('cycle') != pre['cycle']
                or type(once.get('newListPages')) is not int
                or not 1 <= once['newListPages'] <= max_areas
                or type(once.get('newCompleteDetails')) is not int
                or not 0 <= once['newCompleteDetails'] <= max_ids
                or type(once.get('requestSlots')) is not int
                or not 1 <= once['requestSlots'] <= 37
                or once.get('requestsSent') != once['requestSlots']
                or once.get('cumulativeRequestSlots') !=
                    pre['cumulativeRequestSlots'] + once['requestSlots']
                or once.get('savedPageCount') !=
                    pre['savedPageCount'] + once['newListPages']
                or once.get('completedDetailCount') !=
                    pre['completedDetailCount'] + once['newCompleteDetails']
                or not isinstance(once.get('checkpointSha256'), str)
                or not isinstance(once.get('mirrorSnapshotSha256'), str)
                or any(once.get(flag) is not False for flag in
                       ('nationalComplete', 'snapshotVerified', 'publishable'))):
            raise GateError('controller_once_failed')
        proof = verified_result(pre, once, invoke)
        save_ack({
            'phase': 'ok', 'cycleNumber': pre['cycle'],
            'source': 'scheduled',
            'checkpointSha256': proof['checkpointSha256'],
            'mirrorSnapshotSha256': proof['mirrorSnapshotSha256'],
            'savedPageCount': proof['savedPageCount'],
            'completedDetailCount': proof['completedDetailCount'],
            'cumulativeRequestSlots': proof['cumulativeRequestSlots'],
            'publishable': False,
        })
        if proof['phase'] == 'verified_first_pages_complete':
            disable()
        report.update(phase='ok', cycle=pre['cycle'],
                      verificationPhase=proof['phase'],
                      newListPages=once['newListPages'],
                      newCompleteDetails=once['newCompleteDetails'],
                      cycleRequestSlots=once['requestSlots'],
                      cumulativeRequestSlots=proof['cumulativeRequestSlots'],
                      checkpointSha256=proof['checkpointSha256'],
                      mirrorSnapshotSha256=proof['mirrorSnapshotSha256'],
                      endedAtUtc=now_utc())
        record(report)
        return report
    except Exception as error:
        report.update(phase='blocked', endedAtUtc=now_utc(),
                      reasonCode=(error.reason_code if isinstance(error, GateError)
                                  else 'scheduler_exception'),
                      errorType=type(error).__name__)
        try:
            stop(report)
        except Exception as stop_error:
            report['stopErrorType'] = type(stop_error).__name__
        try:
            disable()
        except Exception as disable_error:
            report['disableErrorType'] = type(disable_error).__name__
        try:
            record(report)
        except Exception as record_error:
            report['recordErrorType'] = type(record_error).__name__
        return report


def adopt_current(*, invoke=invoke_json, load_ack=load_ack,
                  save_ack=save_ack, max_areas: int = MAX_AREAS,
                  max_ids: int = MAX_IDS) -> dict:
    """No-request manual receipt for a separately verified V5 grey cycle 1."""
    bounded(max_areas, max_ids)
    pre = admitted_check(invoke, max_areas=max_areas, max_ids=max_ids)
    if pre['phase'] not in ('ready', 'waiting_capacity') or pre['cycle'] != 2:
        raise GateError('manual_adoption_requires_cycle_one')
    if load_ack(1) is not None:
        raise GateError('prior_ack_already_exists')
    code, history = invoke('controller', 'history',
                           max_areas=max_areas, max_ids=max_ids)
    if (code != 0 or history.get('schemaVersion') != 1
            or history.get('kind') != 'mca-v5-continuation'
            or history.get('phase') != 'verified_waiting'
            or history.get('completedCycles') != 1
            or history.get('checkpointSha256') !=
                pre.get('priorCheckpointSha256')
            or history.get('savedPageCount') != pre['savedPageCount']
            or history.get('completedDetailCount') !=
                pre['completedDetailCount']
            or history.get('cumulativeRequestSlots') !=
                pre['cumulativeRequestSlots']
            or history.get('requestsSent') != 0
            or any(history.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise GateError('manual_adoption_history_invalid')
    save_ack({
        'phase': 'ok', 'cycleNumber': 1, 'source': 'manual-adoption',
        'checkpointSha256': history['checkpointSha256'],
        'mirrorSnapshotSha256': history['mirrorSnapshotSha256'],
        'savedPageCount': history['savedPageCount'],
        'completedDetailCount': history['completedDetailCount'],
        'cumulativeRequestSlots': history['cumulativeRequestSlots'],
        'publishable': False,
    })
    return {'phase': 'manual_adopted', 'cycle': 1,
            'checkpointSha256': history['checkpointSha256'],
            'mirrorSnapshotSha256': history['mirrorSnapshotSha256'],
            'cumulativeRequestSlots': history['cumulativeRequestSlots'],
            'requestsSent': 0, 'publishable': False}


def preflight(*, invoke=invoke_json, load_ack=load_ack,
              max_areas: int = MAX_AREAS, max_ids: int = MAX_IDS) -> dict:
    """Only prior manual grey + history permits task installation/enabling."""
    bounded(max_areas, max_ids)
    if STOP_PATH.exists():
        raise GateError('v5_stop_present')
    pre = admitted_check(invoke, max_areas=max_areas, max_ids=max_ids)
    if pre['phase'] not in ('ready', 'waiting_capacity'):
        raise GateError('terminal_stage_not_schedulable')
    verified_prior(pre, invoke, load_ack)
    return {'phase': 'eligible' if pre['phase'] == 'ready' else pre['phase'],
            'cycle': pre['cycle'], 'requestsSent': 0,
            'publishable': False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--preflight', action='store_true')
    action.add_argument('--adopt-current', action='store_true')
    parser.add_argument('--max-areas', type=int, default=MAX_AREAS)
    parser.add_argument('--max-ids', type=int, default=MAX_IDS)
    try:
        args = parser.parse_args(argv)
    except SystemExit as error:
        if error.code == 0:
            return 0
        # A damaged scheduled action must not exit before writing a stop and
        # disabling the task; the next hourly tick must never retry it.
        result = run_cycle(entry_error='scheduler_arguments_invalid')
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2
    try:
        if args.run:
            # run_cycle owns admission failures so they use the same
            # emergency-stop/disable path as failures after a request.
            result = run_cycle(max_areas=args.max_areas,
                               max_ids=args.max_ids)
        else:
            bounded(args.max_areas, args.max_ids)
            if Path.cwd().resolve() != PROJECT:
                raise GateError('project_working_directory_invalid')
            if args.preflight:
                result = preflight(max_areas=args.max_areas,
                                   max_ids=args.max_ids)
            else:
                result = adopt_current(max_areas=args.max_areas,
                                       max_ids=args.max_ids)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result['phase'] in ('blocked', 'failed') else 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'reasonCode': (error.reason_code
                                         if isinstance(error, GateError)
                                         else 'wrapper_preflight_failed'),
                          'errorType': type(error).__name__,
                          'requestsSent': 0, 'publishable': False},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
