"""One-time MCA final first-page batch after an attested V3 waiting boundary.

Default invocation only inspects local state. --run-final can request the site
only after the separate boundary attestation has been armed and reverified.
--finalize is a later, read-only source audit plus a new private proof write.
No old V3, V2, or observed-handoff state is changed by this controller.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
PRE = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v3-observed-preflight.py'),
                     run_name='mca_final_firstpage_preflight')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_final_firstpage_collector')
LOCKED = runpy.run_path(str(PROJECT / 'scripts/collect-mca-final-firstpage-locked-v1.py'),
                        run_name='mca_final_firstpage_locked_collector')
BOUNDARY = runpy.run_path(str(PROJECT / 'scripts/assess-mca-v3-terminal-boundary.py'),
                          run_name='mca_final_firstpage_inspection')
ROOT = PRE['ROOT']
STATUS_REL = Path('batch-runs/final-firstpage-v1.status.json')
PROOF_REL = Path('batch-runs/final-firstpage-v1.proof.json')
MAX_REQUESTS = 60
INTERVAL_SECONDS = 60
JITTER_SECONDS = 10


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read(path: Path) -> tuple[bytes, dict]:
    return PRE['read_object'](path)


def write_exclusive(path: Path, value: dict) -> bytes:
    body = (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')
    PRE['V3']['exclusive'](path, body)
    return body


def replace_status(path: Path, value: dict) -> None:
    temporary = path.with_name(path.name + '.tmp')
    body = (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def require_boundary(root: Path, verified: dict) -> dict:
    """Validate the verifier result and immutable sources before a request."""
    if not isinstance(verified, dict) or not isinstance(verified.get('boundary'), dict):
        raise RuntimeError('armed V3 boundary verifier returned no proof')
    boundary = verified['boundary']
    raw = (root / PRE['ATTEST_REL']).read_bytes()
    if (verified.get('boundaryAttestationSha256') != PRE['digest'](raw)
            or boundary != json.loads(raw)
            or boundary.get('kind') != 'mca-v3-firstpage-boundary-v1'
            or type(boundary.get('pendingAreas')) is not int
            or not 1 <= boundary['pendingAreas'] <= 20
            or boundary.get('seedCount') != 3289
            or boundary.get('terminalFirstRunId')
            != PRE['V3']['first_id'](boundary['completedCycles'] + 1)
            or boundary.get('unstartedDetailRunId')
            != PRE['V3']['detail_id'](boundary['completedCycles'] + 1)
            or any(boundary.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('armed V3 boundary proof differs')
    return boundary


def require_immutable_sources(root: Path, boundary: dict,
                              attestation_sha: str) -> None:
    """Detect drift after the first-page runner without touching its new pages."""
    hashes = {
        PRE['V3']['STATUS_REL']: boundary['v3StatusSha256'],
        PRE['V3']['DETAIL_REL'] / 'manifest.json':
            boundary['priorDetailManifestSha256'],
        Path('national-area-tree-seeds-20261119.json'): boundary['seedSha256'],
        Path('area-tree-20261119/manifest.json'): boundary['treeManifestSha256'],
        **{Path(path): value for path, value in boundary['oldStateSha256'].items()},
    }
    if (PRE['digest']((root / PRE['ATTEST_REL']).read_bytes()) != attestation_sha
            or any(PRE['digest']((root / path).read_bytes()) != expected
                   for path, expected in hashes.items())
            or PRE['checkpoint_inventory'](root, boundary['completedCycles'])
            != boundary['checkpointInventorySha256']):
        raise RuntimeError('pre-final source or V3 history changed during run')


def classify_child(boundary: dict, child: dict) -> str:
    """A clean partial yield is a capacity event, never terminal success."""
    pending = boundary['pendingAreas']
    requests = child.get('requestsThisRun')
    saved = child.get('newlySaved')
    attempted = child.get('attemptedAreas')
    remaining = child.get('pendingAreas')
    if (child.get('runId') != boundary['terminalFirstRunId']
            or child.get('phase') != 'finished'
            or child.get('sourceSeedSha256') != boundary['seedSha256']
            or child.get('seedCount') != boundary['seedCount']
            or child.get('reusedCache') != boundary['priorCompletedAreas']
            or type(saved) is not int or not 0 <= saved <= pending
            or type(requests) is not int or not saved <= requests <= MAX_REQUESTS
            or type(attempted) is not int or not saved <= attempted <= pending
            or type(remaining) is not int or remaining != pending - saved):
        return 'invalid_child'
    if (child.get('exitCode') == 0 and child.get('error') is None
            and child.get('rateLimited') is False and remaining == 0
            and saved == pending and attempted == pending):
        return 'awaiting_final_audit'
    if (child.get('exitCode') == 1 and child.get('error') is None
            and child.get('rateLimited') is False and remaining > 0
            and child.get('requestBudgetReached') is True):
        return 'capacity_yield'
    return 'child_failed'


def default_runner(root: Path, run_id: str, *, max_areas: int,
                   max_requests: int, interval: int, jitter: int) -> dict:
    # The frozen transport writes error diagnostics under its own ROOT.
    # Never let the live runner target a different private cache root.
    if root != ROOT.resolve():
        raise RuntimeError('live MCA final collector root differs from transport root')
    _raw, boundary = read(root / PRE['ATTEST_REL'])
    if (run_id != boundary.get('terminalFirstRunId')
            or max_areas != boundary.get('pendingAreas')):
        raise RuntimeError('live runner differs from armed boundary')
    return LOCKED['run_batch_locked'](
        root, run_id, expected_seed_sha=boundary['seedSha256'],
        expected_completed=boundary['priorCompletedAreas'],
        max_areas=max_areas, max_requests=max_requests,
        interval=interval, jitter=jitter, timeout=30)


def run_final(root: Path = ROOT, *, verifier=None, runner=None,
              runtime=None) -> dict:
    """Send at most one bounded batch; never auto-resume a partial batch."""
    root = Path(root).resolve()
    status_path = root / STATUS_REL
    if status_path.exists() or (root / PROOF_REL).exists():
        raise RuntimeError('terminal controller already started; no repeat')
    lock = FIRST['FETCHER']['exclusive_run_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        if status_path.exists() or (root / PROOF_REL).exists():
            raise RuntimeError('terminal controller already started; no repeat')
        with lock(root):
            verified = (verifier or PRE['verify_armed_boundary'])(
                root, runtime=runtime)
            boundary = require_boundary(root, verified)
            FIRST['require_hourly_ledger'](root)
            FIRST['FETCHER']['enforce_site_cooldown'](root)
            ledger_path = root / 'hourly-request-budget.json'
            ledger_before_sha = PRE['digest'](ledger_path.read_bytes())
            run_id = boundary['terminalFirstRunId']
            child_path = (root / PRE['V3']['FIRST_REL'] / 'batch-runs' /
                          (run_id + '.status.json'))
            detail_path = (root / PRE['V3']['DETAIL_REL'] / 'batch-runs' /
                           (boundary['unstartedDetailRunId'] + '.status.json'))
            if child_path.exists() or detail_path.exists():
                raise RuntimeError('terminal or detail child already exists')
            initial = {
                'schemaVersion': 1, 'kind': 'mca-final-firstpage-v1',
                'phase': 'running', 'startedAtUtc': now_utc(),
                'boundaryAttestationSha256': verified['boundaryAttestationSha256'],
                'v3StatusSha256': boundary['v3StatusSha256'],
                'terminalFirstRunId': run_id,
                'pendingAreasAtStart': boundary['pendingAreas'],
                'maxAreas': boundary['pendingAreas'],
                'maxRequests': MAX_REQUESTS,
                'intervalSeconds': INTERVAL_SECONDS,
                'jitterSeconds': JITTER_SECONDS,
                'hourlyLedgerBeforeSha256': ledger_before_sha,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False,
            }
            write_exclusive(status_path, initial)
            try:
                result = (runner or default_runner)(
                    root, run_id, max_areas=boundary['pendingAreas'],
                    max_requests=MAX_REQUESTS, interval=INTERVAL_SECONDS,
                    jitter=JITTER_SECONDS)
                child_raw, child = read(child_path)
                if child != result:
                    raise RuntimeError('terminal child result differs from saved status')
                require_immutable_sources(root, boundary,
                                          verified['boundaryAttestationSha256'])
                FIRST['require_hourly_ledger'](root)
                ledger_after_sha = PRE['digest'](ledger_path.read_bytes())
                if child.get('requestsThisRun', 0) > 0 and ledger_after_sha == ledger_before_sha:
                    raise RuntimeError('request count has no shared ledger change')
                if detail_path.exists():
                    raise RuntimeError('detail child started during final first pages')
                classification = classify_child(boundary, child)
                final = {**initial, 'phase': classification,
                         'childStatusSha256': PRE['digest'](child_raw),
                         'requestsThisRun': child.get('requestsThisRun'),
                         'hourlyLedgerAfterSha256': ledger_after_sha,
                         'newlySaved': child.get('newlySaved'),
                         'pendingAreasAfterRun': child.get('pendingAreas'),
                         'endedAtUtc': now_utc()}
                if classification in ('invalid_child', 'child_failed'):
                    final['phase'] = 'blocked'
                    final['reasonCode'] = classification
                replace_status(status_path, final)
                return {'phase': final['phase'], 'reasonCode': final.get('reasonCode'),
                        'newlySaved': final.get('newlySaved'),
                        'pendingAreas': final.get('pendingAreasAfterRun'),
                        'requestsThisRun': final.get('requestsThisRun'),
                        'publishable': False}
            except Exception as error:
                # Preserve a partial child and the old V3 bytes; no automatic retry.
                child_sha = PRE['digest'](child_path.read_bytes()) if child_path.exists() else None
                blocked = {**initial, 'phase': 'blocked',
                           'reasonCode': 'terminal_run_exception',
                           'errorType': type(error).__name__,
                           'childStatusSha256': child_sha,
                           'endedAtUtc': now_utc()}
                replace_status(status_path, blocked)
                return {'phase': 'blocked', 'reasonCode': blocked['reasonCode'],
                        'errorType': blocked['errorType'], 'publishable': False}


def finalize(root: Path = ROOT, *, reviewer=None, runtime=None) -> dict:
    """Finish only after a separate read-only complete-source audit."""
    root = Path(root).resolve()
    status_path = root / STATUS_REL
    proof_path = root / PROOF_REL
    lock = FIRST['FETCHER']['exclusive_run_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        with lock(root):
            status_raw, status = read(status_path)
            if (status.get('kind') != 'mca-final-firstpage-v1'
                    or status.get('phase') != 'awaiting_final_audit'):
                raise RuntimeError('terminal batch is not awaiting audit')
            if proof_path.exists():
                raise RuntimeError('terminal proof already exists')
            reviewed = (reviewer or PRE['check_final'])(root, runtime=runtime)
            manifest_path = root / PRE['V3']['FIRST_REL'] / 'manifest.json'
            if (reviewed.get('state') != 'ready_for_handoff'
                    or reviewed.get('boundaryAttestationSha256')
                    != status['boundaryAttestationSha256']
                    or reviewed.get('terminalStatusSha256')
                    != status['childStatusSha256']
                    or reviewed.get('completedAreaCount') != 3289
                    or PRE['digest'](manifest_path.read_bytes())
                    != reviewed.get('terminalManifestSha256')
                    or status_path.read_bytes() != status_raw):
                raise RuntimeError('terminal independent audit disagrees')
            proof = {
                'schemaVersion': 1, 'kind': 'mca-final-firstpage-v1-proof',
                'createdAtUtc': now_utc(),
                'preFinalizeStatusSha256': PRE['digest'](status_raw),
                'boundaryAttestationSha256': status['boundaryAttestationSha256'],
                'terminalStatusSha256': reviewed['terminalStatusSha256'],
                'terminalManifestSha256': reviewed['terminalManifestSha256'],
                'firstPageInventorySha256': reviewed['firstPageInventorySha256'],
                'completedAreaCount': 3289,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False,
            }
            proof_raw = write_exclusive(proof_path, proof)
            final = {**status, 'phase': 'finished',
                     'proofSha256': PRE['digest'](proof_raw), 'auditedAtUtc': now_utc()}
            replace_status(status_path, final)
            return {'phase': 'finished', 'proofSha256': final['proofSha256'],
                    'completedAreaCount': 3289, 'publishable': False,
                    'downstreamStarted': False}


def verify_finished(root: Path = ROOT, *, reviewer=None, runtime=None) -> dict:
    """Read-only proof gate for a later level-three probe controller."""
    root = Path(root).resolve()
    status_path = root / STATUS_REL
    proof_path = root / PROOF_REL
    status_raw, status = read(status_path)
    if (status.get('schemaVersion') != 1
            or status.get('kind') != 'mca-final-firstpage-v1'
            or status.get('phase') != 'finished'
            or any(status.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('final first-page controller is not finished')
    proof_raw, proof = read(proof_path)
    canonical = (json.dumps(proof, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':')) + '\n').encode('utf-8')
    if (proof_raw != canonical or status.get('proofSha256') != PRE['digest'](proof_raw)
            or proof.get('schemaVersion') != 1
            or proof.get('kind') != 'mca-final-firstpage-v1-proof'
            or proof.get('completedAreaCount') != 3289
            or any(proof.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('final first-page proof is invalid')
    prior = dict(status)
    prior['phase'] = 'awaiting_final_audit'
    prior.pop('proofSha256', None)
    prior.pop('auditedAtUtc', None)
    prior_raw = (json.dumps(prior, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':')) + '\n').encode('utf-8')
    if (proof.get('preFinalizeStatusSha256') != PRE['digest'](prior_raw)
            or proof.get('boundaryAttestationSha256')
            != status.get('boundaryAttestationSha256')
            or proof.get('terminalStatusSha256') != status.get('childStatusSha256')):
        raise RuntimeError('final proof does not bind its predecessor status')
    reviewed = (reviewer or PRE['check_final'])(root, runtime=runtime)
    if (reviewed.get('state') != 'ready_for_handoff'
            or reviewed.get('boundaryAttestationSha256')
            != proof['boundaryAttestationSha256']
            or reviewed.get('terminalStatusSha256')
            != proof['terminalStatusSha256']
            or reviewed.get('terminalManifestSha256')
            != proof.get('terminalManifestSha256')
            or reviewed.get('firstPageInventorySha256')
            != proof.get('firstPageInventorySha256')
            or reviewed.get('completedAreaCount') != 3289
            or status_path.read_bytes() != status_raw
            or proof_path.read_bytes() != proof_raw):
        raise RuntimeError('finished proof differs from independently audited sources')
    return {'state': 'finished_verified', 'readOnly': True,
            'finalStatusSha256': PRE['digest'](status_raw),
            'terminalProofSha256': PRE['digest'](proof_raw),
            'boundaryAttestationSha256': proof['boundaryAttestationSha256'],
            'completedAreaCount': 3289, 'publishable': False}


def inspect(root: Path = ROOT) -> dict:
    root = Path(root).resolve()
    path = root / STATUS_REL
    if path.exists():
        _raw, state = read(path)
        return {'phase': state.get('phase'), 'reasonCode': state.get('reasonCode'),
                'pendingAreas': state.get('pendingAreasAfterRun',
                                          state.get('pendingAreasAtStart')),
                'readOnly': True, 'publishable': False}
    result = BOUNDARY['assess'](root)
    return {'phase': 'not_started', 'boundary': result.get('assessment'),
            'readOnly': True, 'publishable': False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--run-final', action='store_true')
    action.add_argument('--finalize', action='store_true')
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        result = (run_final(args.root) if args.run_final else
                  finalize(args.root) if args.finalize else inspect(args.root))
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        result = {'phase': 'blocked', 'errorType': type(error).__name__,
                  'reasonCode': 'preflight_or_audit_failed',
                  'publishable': False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return (0 if result['phase'] in ('not_started', 'awaiting_final_audit',
                                   'finished') else 2)


if __name__ == '__main__':
    raise SystemExit(main())
