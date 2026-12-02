"""V3-gated, serial level-three child probe; default invocation is offline.

Unlike the frozen predecessor, this runner accepts only a freshly reverified
V3 terminal-first-page handoff. It never edits old blocked handoff states.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
PRE = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v3-observed-preflight.py'),
                     run_name='mca_level3_v3_handoff')
OLD = runpy.run_path(str(PROJECT / 'scripts/probe-mca-level3-children.py'),
                     run_name='mca_level3_v3_pure_functions')
CORE = OLD['CORE']
AREA = OLD['AREA']
ROOT = OLD['ROOT']
PROBE_NAME = 'area-level3-probe-20261119'
HANDOFF_FIELDS = ('boundaryAttestationSha256', 'terminalStatusSha256',
                  'terminalManifestSha256', 'firstPageInventorySha256',
                  'completedAreaCount')
FINAL_PATH = PROJECT / 'scripts/run-mca-final-firstpage-v1.py'


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def handoff_digest(report: dict) -> str:
    if (not isinstance(report, dict)
            or report.get('state') != 'ready_for_handoff'
            or report.get('readOnly') is not True
            or report.get('publishable') is not False
            or report.get('completedAreaCount') != 3289):
        raise RuntimeError('V3 terminal handoff not verified')
    evidence = {key: report.get(key) for key in HANDOFF_FIELDS}
    for key in HANDOFF_FIELDS[:-1]:
        value = evidence[key]
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in '0123456789abcdef' for char in value)):
            raise RuntimeError('V3 terminal handoff digest invalid')
    raw = json.dumps(evidence, ensure_ascii=False, sort_keys=True,
                     separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def finished_handoff_digest(preflight: dict, finalized: dict) -> str:
    """Bind the complete-page audit to the separate finalized controller proof."""
    preliminary = handoff_digest(preflight)
    if (not isinstance(finalized, dict)
            or finalized.get('state') != 'finished_verified'
            or finalized.get('readOnly') is not True
            or finalized.get('publishable') is not False
            or finalized.get('completedAreaCount') != 3289
            or finalized.get('boundaryAttestationSha256')
            != preflight['boundaryAttestationSha256']):
        raise RuntimeError('final-firstpage controller has not finalized its proof')
    for key in ('finalStatusSha256', 'terminalProofSha256'):
        value = finalized.get(key)
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in '0123456789abcdef' for char in value)):
            raise RuntimeError('final-firstpage controller proof digest invalid')
    evidence = {'preflightSha256': preliminary,
                'finalStatusSha256': finalized['finalStatusSha256'],
                'terminalProofSha256': finalized['terminalProofSha256']}
    raw = json.dumps(evidence, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def ignore_current_probe(observation: dict, *, own_pid: int) -> dict:
    """Permit only this already-locked runner, never another MCA process."""
    processes = observation.get('processes')
    if not isinstance(processes, list):
        raise RuntimeError('MCA process inventory unavailable')
    others = []
    for process in processes:
        if not isinstance(process, dict):
            raise RuntimeError('MCA process inventory invalid')
        command = str(process.get('commandLine', '')).replace(chr(92), '/').lower()
        if (process.get('pid') == own_pid
                and '/probe-mca-level3-children-v3.py' in command):
            continue
        others.append(process)
    return {**observation, 'processes': others}


def probe_runtime():
    return ignore_current_probe(PRE['RUNTIME']['_windows_observation'](),
                                own_pid=os.getpid())


def reviewed_final(root: Path) -> dict:
    if not FINAL_PATH.is_file():
        raise RuntimeError('final-firstpage controller verifier unavailable')
    module = runpy.run_path(str(FINAL_PATH), run_name='mca_level3_v3_final_proof')
    return module['verify_finished'](root, runtime=probe_runtime)


def verified_handoff(root: Path, *, verify=None, final_verify=None) -> str:
    report = verify(root) if verify else PRE['check_final'](root, runtime=probe_runtime)
    # Reject incomplete pages before reading the finalized controller proof.
    handoff_digest(report)
    final = final_verify(root) if final_verify else reviewed_final(root)
    return finished_handoff_digest(report, final)


def require_prior_binding(probe: Path, binding: str) -> None:
    """Legacy batch audits do not know V3, so bind every prior V3 batch here."""
    manifest_path = probe / 'manifest.json'
    if manifest_path.exists():
        manifest = OLD['read_json'](manifest_path, 'probe manifest')
        if manifest.get('sourceHandoffSha256') != binding:
            raise RuntimeError('prior probe manifest has another V3 handoff')
    runs = probe / 'batch-runs'
    if runs.exists():
        for path in runs.iterdir():
            if (not path.is_file() or OLD['STATUS_NAME'].fullmatch(path.name) is None):
                raise RuntimeError('probe batch status inventory invalid')
            status = OLD['read_json'](path, 'probe batch status')
            if status.get('sourceHandoffSha256') != binding:
                raise RuntimeError('prior probe batch has another V3 handoff')


def progress(plan: dict, cache: dict, number: int, active: bool,
             binding: str) -> dict:
    return {**OLD['progress'](plan, cache, number, active),
            'sourceHandoffSha256': binding}


def run_batch(root: Path, batch_number: int, limiter, *, fetch=None,
              verify=None, final_verify=None, max_parents: int = 20,
              timeout: float = 30) -> dict:
    """Run at most one bounded child batch after a full V3 source audit."""
    root = Path(root).resolve()
    tree = root / 'area-tree-20261119'
    probe = root / PROBE_NAME
    if type(batch_number) is not int or not 1 <= batch_number <= 9999:
        raise ValueError('batch number must be 1..9999')
    if (type(max_parents) is not int or not 1 <= max_parents <= 20
            or not math.isfinite(timeout) or timeout <= 0):
        raise ValueError('max parents 1..20 and positive timeout required')
    fetch = fetch or AREA['fetch_child']
    with OLD['TREE_AUTO']['controller_lock'](root / 'batch-runs'):
        with CORE['exclusive_run_lock'](root):
            CORE['enforce_site_cooldown'](root)
            binding = verified_handoff(root, verify=verify,
                                       final_verify=final_verify)
            plan = OLD['source_plan'](tree)
            OLD['require_hourly_ledger'](root)
            cache = OLD['scan_cache'](plan, probe)
            OLD['prior_batch'](probe, plan, cache, batch_number)
            require_prior_binding(probe, binding)
            status_path = probe / 'batch-runs' / f'batch-{batch_number:04d}.status.json'
            status = {
                'schemaVersion': 1, 'batchNumber': batch_number,
                'phase': 'running', 'outcome': None,
                'sourceFingerprint': plan['sourceFingerprint'],
                'sourceHandoffSha256': binding,
                'plannedParentCount': len(plan['parents']),
                'startedAtUtc': now_utc(), 'endedAtUtc': None,
                'attemptedParents': 0, 'activeParentId': None,
                'requestsThisRun': 0, 'rateLimited': False,
                'error': None, 'publishable': False,
            }
            OLD['write_new_status'](status_path, status)
            CORE['save_json'](probe / 'manifest.json',
                              progress(plan, cache, batch_number, True, binding))
            error = None
            budget_stop = False
            try:
                for parent_id in cache['pendingIds'][:max_parents]:
                    if limiter.exhausted.is_set():
                        budget_stop = True
                        break
                    if verified_handoff(root, verify=verify,
                                        final_verify=final_verify) != binding:
                        raise RuntimeError('V3 handoff changed before child request')
                    status['attemptedParents'] += 1
                    status['activeParentId'] = parent_id
                    CORE['save_json'](status_path, status)
                    try:
                        wrapper = fetch(parent_id, limiter, timeout)
                    except CORE['BudgetExhausted']:
                        budget_stop = True
                        break
                    OLD['checked_children'](wrapper, parent_id)
                    CORE['save_json'](probe / 'responses' / f'{parent_id}.json', wrapper)
                    cache = OLD['scan_cache'](plan, probe)
                    CORE['save_json'](probe / 'manifest.json',
                                      progress(plan, cache, batch_number, True, binding))
                    if verified_handoff(root, verify=verify,
                                        final_verify=final_verify) != binding:
                        raise RuntimeError('V3 handoff changed after child response')
                    status['activeParentId'] = None
                    CORE['save_json'](status_path, status)
                if verified_handoff(root, verify=verify,
                                    final_verify=final_verify) != binding:
                    raise RuntimeError('V3 handoff changed before batch finalization')
            except BaseException as caught:
                # A signal or an unknown request outcome must never look like a
                # clean partial yield that a later invocation may retry.
                error = f'{type(caught).__name__}: {caught}'
            finally:
                if limiter.blocked.is_set():
                    CORE['save_json'](root / 'rate-limit.json', {
                        'reason': limiter.block_reason, 'detectedAtUtc': now_utc(),
                        'cooldownUntilUtc': limiter.cooldown_until_utc,
                    })
                status.update({
                    'phase': 'finished', 'endedAtUtc': now_utc(),
                    'outcome': ('blocked' if error or limiter.blocked.is_set() else
                                'complete' if cache['pendingParents'] == 0 else 'partial'),
                    'error': error, 'rateLimited': limiter.blocked.is_set(),
                    'requestBudgetReached': budget_stop or limiter.exhausted.is_set(),
                    'requestsThisRun': limiter.requests_started,
                    'savedResponses': cache['savedResponses'],
                    'pendingParents': cache['pendingParents'],
                    'responseInventorySha256': cache['responseInventorySha256'],
                })
                CORE['save_json'](probe / 'manifest.json',
                                  progress(plan, cache, batch_number, False, binding))
                CORE['save_json'](status_path, status)
            return status


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--batch-number', type=int)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--max-parents', type=int, default=20)
    parser.add_argument('--max-requests', type=int, default=20)
    parser.add_argument('--interval', type=float, default=60)
    parser.add_argument('--jitter', type=float, default=10)
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args(argv)
    if (type(args.max_parents) is not int or not 1 <= args.max_parents <= 20
            or type(args.max_requests) is not int or not 1 <= args.max_requests <= 20
            or not math.isfinite(args.interval) or args.interval < 60
            or not math.isfinite(args.jitter) or args.jitter < 0
            or not math.isfinite(args.timeout) or args.timeout <= 0):
        parser.error('bounded requests, >=60s interval and positive timeout required')
    if args.execute and args.batch_number is None:
        parser.error('--execute requires --batch-number')
    if not args.execute and args.batch_number is not None:
        parser.error('--batch-number is only valid with --execute')
    try:
        if not args.execute:
            report = PRE['check_final'](args.root, runtime=probe_runtime)
            state = report.get('state')
            result = {'state': 'not_ready', 'readOnly': True,
                      'publishable': False, 'handoffState': state}
            if state == 'ready_for_handoff':
                final = reviewed_final(args.root)
                result.update(state='ready_to_probe',
                              sourceHandoffSha256=finished_handoff_digest(report, final),
                              finalControllerState=final['state'])
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result['state'] == 'ready_to_probe' else 2
        limiter = CORE['RateLimiter'](
            args.interval, args.jitter, args.max_requests,
            hourly_state_path=Path(args.root) / 'hourly-request-budget.json')
        status = run_batch(args.root, args.batch_number, limiter,
                           max_parents=args.max_parents, timeout=args.timeout)
        print(json.dumps({'state': status['outcome'], 'batchNumber': args.batch_number,
                          'savedResponses': status['savedResponses'],
                          'pendingParents': status['pendingParents'],
                          'requestsThisRun': status['requestsThisRun'],
                          'rateLimited': status['rateLimited'], 'publishable': False},
                         ensure_ascii=False), flush=True)
        return 0 if status['outcome'] == 'complete' else 1 if status['outcome'] == 'partial' else 2
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'state': 'blocked', 'errorType': type(error).__name__,
                          'reasonCode': 'v3_level3_probe_preflight_or_run_failed',
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
