"""One bounded V4 cycle per future Windows scheduled-task invocation.

This file does not install or enable a task. No automatic retries.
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
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
CONTROLLER = PROJECT / 'scripts/run-mca-interleave-v4-continuation.py'
HISTORY = PROJECT / 'scripts/verify-mca-v4-continuation-history.py'
TASK_NAME = 'Eldercare-MCA-Interleave-V4-Continuation-20261120'
# Scheduler bookkeeping is separate from the immutable collection inventory.
# A receipt under ROOT would invalidate the last verified mirror snapshot.
SCHEDULER_ROOT = (PROJECT / 'data/private/mca-v4-continuation-scheduler-20261120').resolve()
ACK_DIR = SCHEDULER_ROOT / 'acks'
RUN_DIR = SCHEDULER_ROOT / 'runs'
STOP_PATH = ROOT / 'batch-runs/interleave-v4-continuation.stop'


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
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
                   'wb') as output:
        output.write(canonical(value))
        output.flush()
        os.fsync(output.fileno())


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
            or value.get('kind') != 'mca-v4-scheduler-reviewed-cycle'
            or value.get('cycleNumber') != cycle
            or value.get('phase') != 'ok'
            or type(value.get('cumulativeRequestSlots')) is not int
            or value['cumulativeRequestSlots'] < 0
            or value.get('publishable') is not False):
        raise GateError('prior_ack_invalid')
    return value


def save_ack(value: dict) -> None:
    exclusive(ack_path(value['cycleNumber']), {
        'schemaVersion': 1, 'kind': 'mca-v4-scheduler-reviewed-cycle',
        'verifiedAtUtc': now_utc(), 'publishable': False, **value})


def record(value: dict) -> None:
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    name = f'{timestamp}-{uuid.uuid4().hex}.json'
    exclusive(RUN_DIR / name, {'schemaVersion': 1,
                               'kind': 'mca-v4-scheduler-run',
                               'recordedAtUtc': now_utc(),
                               'publishable': False, **value})


def emergency_stop(value: dict) -> None:
    if STOP_PATH.exists():
        return
    exclusive(STOP_PATH, {'schemaVersion': 1,
                          'kind': 'mca-v4-scheduler-emergency-stop',
                          'stoppedAtUtc': now_utc(), 'publishable': False,
                          'reasonCode': value.get('reasonCode', 'unknown')})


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


def invoke_json(name: str, action: str, *, max_areas: int = 1,
                max_ids: int = 1) -> tuple[int, dict]:
    if name == 'controller' and action in ('check', 'once'):
        command = [sys.executable, str(CONTROLLER), f'--{action}',
                   '--max-areas', str(max_areas), '--max-ids', str(max_ids)]
        timeout = 3600 if action == 'once' else 900
    elif name == 'history' and action == 'check':
        command = [sys.executable, str(HISTORY), '--check']
        timeout = 900
    else:
        raise GateError('unknown_child_command')
    if not Path(sys.executable).is_absolute() or not Path(command[1]).is_absolute():
        raise GateError('child_path_not_absolute')
    result = subprocess.run(command, cwd=PROJECT, capture_output=True,
                            text=True, timeout=timeout, check=False)
    try:
        # The in-process first-page collector prints one status line before
        # the controller prints its own final --once result. Other commands
        # must still have exactly one JSON line; arbitrary log text is never
        # treated as a successful controller response.
        if not isinstance(result.stdout, str):
            raise ValueError('child stdout is not text')
        lines = result.stdout.splitlines()
        if not lines or any(not line.strip() for line in lines):
            raise ValueError('child stdout has empty lines')
        if len(lines) == 1:
            body = json.loads(lines[0])
        elif len(lines) == 2 and name == 'controller' and action == 'once':
            first, body = (json.loads(line) for line in lines)
            cycle = body.get('cycle') if isinstance(body, dict) else None
            if (not isinstance(first, dict) or type(cycle) is not int
                    or not 1 <= cycle < 9990
                    or first.get('runId') !=
                        f'firstpage-20261119-auto-{cycle + 14:04d}'
                    or first.get('phase') != 'finished'
                    or first.get('publishable') is not False
                    or type(first.get('exitCode')) is not int
                    or first['exitCode'] not in (0, 1, 2)
                    or body.get('phase') not in
                        ('waiting', 'first_pages_complete', 'blocked')):
                raise ValueError('unexpected first-page or controller output')
        else:
            raise ValueError('unexpected child stdout line count')
    except (TypeError, ValueError) as error:
        raise GateError(f'{name}_{action}_invalid_json') from error
    if not isinstance(body, dict):
        raise GateError(f'{name}_{action}_not_object')
    return result.returncode, body


def bounded(max_areas: int, max_ids: int) -> None:
    # Only the manual grey batch and the reviewed hourly batch are admitted.
    if (type(max_areas) is not int or type(max_ids) is not int
            or (max_areas, max_ids) not in ((1, 1), (10, 5))):
        raise GateError('expanded_batch_not_reviewed')


def admitted_precheck(invoke, *, max_areas: int, max_ids: int) -> dict:
    code, value = invoke('controller', 'check', max_areas=max_areas,
                         max_ids=max_ids)
    if (code != 0 or value.get('phase') not in
            ('ready', 'waiting_capacity', 'first_pages_complete')
            or value.get('publishable') is not False
            or type(value.get('requestsSent')) is not int
            or value['requestsSent'] != 0):
        raise GateError('controller_precheck_blocked')
    return value


def verified_prior(pre: dict, invoke, load_ack) -> dict | None:
    cycle = pre.get('cycle')
    if type(cycle) is not int or not 1 <= cycle < 9990:
        raise GateError('precheck_cycle_invalid')
    if cycle == 1:
        return None
    ack = load_ack(cycle - 1)
    if ack is None:
        raise GateError('prior_ack_missing')
    expected_checkpoint = pre.get('priorCheckpointSha256')
    if (ack.get('cycleNumber') != cycle - 1 or ack.get('phase') != 'ok'
            or ack.get('publishable') is not False
            or type(ack.get('cumulativeRequestSlots')) is not int
            or ack['cumulativeRequestSlots'] < 0
            or (expected_checkpoint is None
                and pre.get('phase') != 'waiting_capacity')
            or (expected_checkpoint is not None
                and ack.get('checkpointSha256') != expected_checkpoint)):
        raise GateError('prior_ack_invalid')
    code, proof = invoke('history', 'check')
    if (code != 0 or proof.get('phase') != 'verified_waiting'
            or proof.get('publishable') is not False
            or proof.get('completedCycles') != cycle - 1
            or proof.get('checkpointSha256') != ack.get('checkpointSha256')
            or proof.get('mirrorSnapshotSha256') != ack.get('mirrorSnapshotSha256')
            or type(proof.get('requestSlots')) is not int
            or proof.get('requestSlots') != ack['cumulativeRequestSlots']):
        raise GateError('prior_history_invalid')
    return proof


def verified_result(pre: dict, once: dict, invoke, *, prior_slots: int) -> dict:
    code, proof = invoke('history', 'check')
    expected_phase = ('verified_waiting' if once.get('phase') == 'waiting'
                      else 'first_pages_complete')
    if (code != 0 or proof.get('phase') != expected_phase
            or proof.get('publishable') is not False
            or proof.get('completedCycles') != once.get('cycle')
            or proof.get('checkpointSha256') != once.get('checkpointSha256')
            or proof.get('mirrorSnapshotSha256') != once.get('mirrorSnapshotSha256')
            or proof.get('savedPageCount') !=
            pre.get('priorSavedPageCount', -1) + once.get('newListPages', -1)
            or proof.get('completedDetailCount') !=
            pre.get('priorCompletedDetailCount', -1)
            + once.get('newCompleteDetails', -1)
            or type(proof.get('requestSlots')) is not int
            or proof['requestSlots'] < prior_slots):
        raise GateError('post_history_invalid')
    return proof


def run_cycle(*, invoke=invoke_json, load_ack=load_ack, save_ack=save_ack,
              record=record, stop=emergency_stop, disable=disable_self,
              max_areas: int = 1, max_ids: int = 1) -> dict:
    """One scheduled tick; no more than one controller --once invocation."""
    report = {'phase': 'running', 'startedAtUtc': now_utc(),
              'endedAtUtc': None, 'publishable': False}
    try:
        if Path.cwd().resolve() != PROJECT:
            raise GateError('project_working_directory_invalid')
        bounded(max_areas, max_ids)
        pre = admitted_precheck(invoke, max_areas=max_areas, max_ids=max_ids)
        report['cycle'] = pre.get('cycle', pre.get('completedCycles'))
        if pre['phase'] == 'first_pages_complete':
            code, proof = invoke('history', 'check')
            if (code != 0 or proof.get('phase') != 'first_pages_complete'
                    or proof.get('publishable') is not False
                    or proof.get('completedCycles') != pre.get('completedCycles')
                    or proof.get('checkpointSha256') != pre.get('checkpointSha256')
                    or type(proof.get('requestSlots')) is not int
                    or proof['requestSlots'] < 0):
                raise GateError('terminal_history_invalid')
            disable()
            report.update(phase='terminal_verified',
                          cycle=proof['completedCycles'], requestsSent=0,
                          checkpointSha256=proof['checkpointSha256'],
                          mirrorSnapshotSha256=proof['mirrorSnapshotSha256'],
                          cumulativeRequestSlots=proof['requestSlots'],
                          endedAtUtc=now_utc())
            record(report)
            return report
        prior = verified_prior(pre, invoke, load_ack)
        prior_slots = 0 if prior is None else prior['requestSlots']
        if pre['phase'] == 'waiting_capacity':
            report.update(phase='waiting_capacity', requestsSent=0,
                          cumulativeRequestSlots=prior_slots,
                          endedAtUtc=now_utc())
            record(report)
            return report
        code, once = invoke('controller', 'once', max_areas=max_areas,
                            max_ids=max_ids)
        if code == 0 and once.get('phase') == 'waiting_capacity':
            if once.get('requestsSent') != 0:
                raise GateError('capacity_return_claims_requests')
            report.update(phase='waiting_capacity', requestsSent=0,
                          endedAtUtc=now_utc())
            record(report)
            return report
        if (code != 0 or once.get('phase') not in
                ('waiting', 'first_pages_complete')
                or once.get('cycle') != pre['cycle']
                or once.get('publishable') is not False):
            raise GateError('controller_once_failed')
        proof = verified_result(pre, once, invoke, prior_slots=prior_slots)
        receipt = {'phase': 'ok', 'cycleNumber': once['cycle'],
                   'source': 'scheduled',
                   'checkpointSha256': proof['checkpointSha256'],
                   'mirrorSnapshotSha256': proof['mirrorSnapshotSha256'],
                   'cumulativeRequestSlots': proof['requestSlots'],
                   'publishable': False}
        save_ack(receipt)
        if proof['phase'] == 'first_pages_complete':
            disable()
        report.update(phase='ok', cycle=once['cycle'],
                      verificationPhase=proof['phase'],
                      newListPages=once['newListPages'],
                      newCompleteDetails=once['newCompleteDetails'],
                      cycleRequestSlots=proof['requestSlots'] - prior_slots,
                      cumulativeRequestSlots=proof['requestSlots'],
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
                  save_ack=save_ack, max_areas: int = 1,
                  max_ids: int = 1) -> dict:
    """Manual, no-request bridge from a reviewed cycle to future scheduling."""
    bounded(max_areas, max_ids)
    pre = admitted_precheck(invoke, max_areas=max_areas, max_ids=max_ids)
    if pre['phase'] not in ('ready', 'waiting_capacity') or pre.get('cycle', 0) < 2:
        raise GateError('manual_adoption_requires_prior_cycle')
    cycle = pre['cycle'] - 1
    if load_ack(cycle) is not None:
        raise GateError('prior_ack_already_exists')
    code, proof = invoke('history', 'check')
    if (code != 0 or proof.get('phase') != 'verified_waiting'
            or proof.get('publishable') is not False
            or proof.get('completedCycles') != cycle
            or (pre.get('priorCheckpointSha256') is None
                and pre['phase'] != 'waiting_capacity')
            or (pre.get('priorCheckpointSha256') is not None
                and proof.get('checkpointSha256') !=
                pre['priorCheckpointSha256'])
            or type(proof.get('requestSlots')) is not int
            or proof['requestSlots'] < 0):
        raise GateError('manual_adoption_history_invalid')
    receipt = {'phase': 'ok', 'cycleNumber': cycle, 'source': 'manual-adoption',
               'checkpointSha256': proof['checkpointSha256'],
               'mirrorSnapshotSha256': proof['mirrorSnapshotSha256'],
               'cumulativeRequestSlots': proof['requestSlots'],
               'publishable': False}
    save_ack(receipt)
    return {'phase': 'manual_adopted', 'cycle': cycle,
            'checkpointSha256': proof['checkpointSha256'],
            'mirrorSnapshotSha256': proof['mirrorSnapshotSha256'],
            'cumulativeRequestSlots': proof['requestSlots'],
            'requestsSent': 0, 'publishable': False}


def preflight(*, invoke=invoke_json, load_ack=load_ack,
              max_areas: int = 1, max_ids: int = 1) -> dict:
    """Read-only proof that a future scheduled tick can safely enter."""
    bounded(max_areas, max_ids)
    pre = admitted_precheck(invoke, max_areas=max_areas, max_ids=max_ids)
    if pre['phase'] == 'first_pages_complete':
        code, proof = invoke('history', 'check')
        if code != 0 or proof.get('phase') != 'first_pages_complete':
            raise GateError('terminal_history_invalid')
    elif pre.get('cycle', 1) > 1:
        verified_prior(pre, invoke, load_ack)
    return {'phase': 'eligible' if pre['phase'] == 'ready' else pre['phase'],
            'cycle': pre.get('cycle', pre.get('completedCycles')),
            'requestsSent': 0, 'publishable': False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--run', action='store_true')
    action.add_argument('--preflight', action='store_true')
    action.add_argument('--adopt-current', action='store_true')
    parser.add_argument('--max-areas', type=int, default=1)
    parser.add_argument('--max-ids', type=int, default=1)
    args = parser.parse_args(argv)
    try:
        if args.run:
            result = run_cycle(max_areas=args.max_areas, max_ids=args.max_ids)
        elif args.preflight:
            bounded(args.max_areas, args.max_ids)
            if Path.cwd().resolve() != PROJECT:
                raise GateError('project_working_directory_invalid')
            result = preflight(max_areas=args.max_areas, max_ids=args.max_ids)
        else:
            bounded(args.max_areas, args.max_ids)
            if Path.cwd().resolve() != PROJECT:
                raise GateError('project_working_directory_invalid')
            result = adopt_current(max_areas=args.max_areas,
                                   max_ids=args.max_ids)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if result['phase'] not in ('blocked', 'failed') else 2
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
