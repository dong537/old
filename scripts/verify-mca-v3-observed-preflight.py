"""Offline V3 final-first-page evidence gate for a future observed-v3 runner.

Default operation is read-only. --arm-boundary exclusively records a private
pre-final attestation only when V3 is quiescent, the scheduler is disabled,
and 1..20 first pages remain. This script never requests the official site,
runs the final collector, or launches the level-three probe.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
V3 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                    run_name='mca_observed_v3_preflight')
TERMINAL = runpy.run_path(str(PROJECT / 'scripts/assess-mca-v3-terminal-boundary.py'),
                          run_name='mca_observed_v3_boundary')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_observed_v3_first_cache')
RUNTIME = runpy.run_path(str(PROJECT / 'scripts/check-mca-windows-runtime.py'),
                         run_name='mca_observed_v3_windows_runtime')
ROOT = V3['ROOT']
ATTEST_REL = Path('batch-runs/v3-firstpage-boundary.v1.json')
OLD_STATES = ('batch-runs/stage-handoff.status.json',
              'batch-runs/observed-stage-handoff.status.json')


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_object(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: expected JSON object')
    return raw, value


def quiet_runtime(observation: dict) -> None:
    if not isinstance(observation, dict) or not isinstance(observation.get('tasks'), dict):
        raise RuntimeError('Windows collection runtime unavailable')
    for name in ('stage', 'observed', 'v2', 'v3'):
        task = observation['tasks'].get(name)
        if not isinstance(task, dict) or task.get('state') != 'Disabled':
            raise RuntimeError('all MCA collection tasks must be disabled')
    processes = observation.get('processes')
    if not isinstance(processes, list):
        raise RuntimeError('collector process inventory unavailable')
    if processes:
        raise RuntimeError('an MCA collector process is still present')


def checkpoint_inventory(root: Path, count: int) -> str:
    """Bind all prior V3 checkpoints and their child status bytes."""
    if type(count) is not int or not 1 <= count < 9990:
        raise RuntimeError('V3 completed cycle count invalid')
    inventory = hashlib.sha256()
    for number in range(1, count + 1):
        paths = [*V3['checkpoint_paths'](root, number),
                 root / V3['FIRST_REL'] / 'batch-runs' /
                 (V3['first_id'](number) + '.status.json'),
                 root / V3['DETAIL_REL'] / 'batch-runs' /
                 (V3['detail_id'](number) + '.status.json')]
        for path in paths:
            relative = path.relative_to(root).as_posix()
            inventory.update(relative.encode('utf-8') + b':' +
                             bytes.fromhex(digest(path.read_bytes())))
    return inventory.hexdigest()


def build_boundary_attestation(root: Path, *, assess=None, runtime=None) -> dict:
    """Recheck a quiescent pre-final boundary; never write or request data."""
    root = Path(root).resolve()
    report = (assess or TERMINAL['assess'])(root)
    if report.get('assessment', {}).get('state') != 'candidate':
        raise RuntimeError('V3 final first-page boundary is not due')
    quiet_runtime((runtime or RUNTIME['_windows_observation'])())
    status_raw, state = read_object(root / V3['STATUS_REL'])
    first_raw, first_manifest = read_object(root / V3['FIRST_REL'] / 'manifest.json')
    detail_raw, _detail_manifest = read_object(root / V3['DETAIL_REL'] / 'manifest.json')
    modules = V3['modules']()
    proof, recovery_sha = V3['verify_migration'](root, modules)
    V3['verify_history'](root, state, proof)
    V3['audit_existing_details'](root, modules, proof, first_cycle=False)
    count = state['completedCycles']
    if (state.get('phase') != 'waiting' or state.get('stage') != 'first-page-controller'
            or digest(status_raw) != report.get('statusSha256')
            or digest(first_raw) != report.get('firstManifestSha256')
            or state.get('checkpointSha256') != report.get('lastCheckpointSha256')
            or report.get('nextFirstPageRunId') != V3['first_id'](count + 1)
            or report.get('nextDetailRunId') != V3['detail_id'](count + 1)
            or state.get('recoveryAttestationSha256') != recovery_sha
            or state.get('implementationSha256') != V3['implementation']()
            or first_manifest.get('sourceSeedSha256') != proof['seedSha256']
            or first_manifest.get('pendingAreaCount')
            != report['assessment'].get('pendingAreas')):
        raise RuntimeError('V3 boundary evidence changed')
    checkpoint, first_snapshot, detail_snapshot = V3['checkpoint_paths'](root, count)
    if (digest(checkpoint.read_bytes()) != state['checkpointSha256']
            or first_snapshot.read_bytes() != first_raw
            or detail_snapshot.read_bytes() != detail_raw):
        raise RuntimeError('last V3 checkpoint differs from the waiting manifests')
    frozen = {
        'schemaVersion': 1, 'kind': 'mca-v3-firstpage-boundary-v1',
        'createdAtUtc': datetime.now(timezone.utc).isoformat(),
        'v3StatusSha256': digest(status_raw),
        'v3RecoveryAttestationSha256': recovery_sha,
        'v3ImplementationSha256': state['implementationSha256'],
        'completedCycles': count, 'lastCheckpointSha256': state['checkpointSha256'],
        'checkpointInventorySha256': checkpoint_inventory(root, count),
        'priorFirstManifestSha256': digest(first_raw),
        'priorDetailManifestSha256': digest(detail_raw),
        'seedSha256': digest((root / 'national-area-tree-seeds-20261119.json').read_bytes()),
        'treeManifestSha256': digest((root / 'area-tree-20261119/manifest.json').read_bytes()),
        'oldStateSha256': {name: digest((root / name).read_bytes()) for name in OLD_STATES},
        'terminalFirstRunId': V3['first_id'](count + 1),
        'unstartedDetailRunId': V3['detail_id'](count + 1),
        'seedCount': first_manifest['seedCount'],
        'priorCompletedAreas': first_manifest['completedAreaCount'],
        'pendingAreas': first_manifest['pendingAreaCount'],
        'nationalComplete': False, 'snapshotVerified': False, 'publishable': False,
    }
    if (frozen['seedSha256'] != proof['seedSha256']
            or frozen['seedCount'] != 3289
            or frozen['pendingAreas'] not in range(1, 21)
            or frozen['priorCompletedAreas'] + frozen['pendingAreas'] != 3289):
        raise RuntimeError('official seed or final boundary coverage differs')
    return frozen


def arm_boundary(root: Path = ROOT, *, assess=None, runtime=None) -> dict:
    root = Path(root).resolve()
    destination = root / ATTEST_REL
    if destination.exists():
        raise RuntimeError('V3 boundary attestation already exists')
    modules = V3['modules']()
    # This lock ordering matches V3: controller first, then shared site lock.
    with modules['fetcher']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        with modules['fetcher']['exclusive_run_lock'](root):
            frozen = build_boundary_attestation(root, assess=assess, runtime=runtime)
            # Re-read the potentially moving sources before the one-time write.
            if (digest((root / V3['STATUS_REL']).read_bytes()) != frozen['v3StatusSha256']
                    or digest((root / V3['FIRST_REL'] / 'manifest.json').read_bytes())
                    != frozen['priorFirstManifestSha256']
                    or checkpoint_inventory(root, frozen['completedCycles'])
                    != frozen['checkpointInventorySha256']):
                raise RuntimeError('V3 boundary moved during attestation')
            quiet_runtime((runtime or RUNTIME['_windows_observation'])())
            payload = (json.dumps(frozen, ensure_ascii=False, sort_keys=True,
                                  separators=(',', ':')) + '\n').encode('utf-8')
            V3['exclusive'](destination, payload)
    return {'state': 'armed', 'boundaryAttestationSha256': digest(payload),
            'pendingAreas': frozen['pendingAreas'], 'terminalFirstRunId':
            frozen['terminalFirstRunId'], 'publishable': False}


def verify_armed_boundary(root: Path = ROOT, *, assess=None, runtime=None) -> dict:
    """Recompute a pre-final attestation before a separate final controller runs."""
    root = Path(root).resolve()
    path = root / ATTEST_REL
    raw, saved = read_object(path)
    created = saved.get('createdAtUtc')
    if not isinstance(created, str):
        raise RuntimeError('V3 boundary attestation time missing')
    try:
        moment = datetime.fromisoformat(created)
    except ValueError as error:
        raise RuntimeError('V3 boundary attestation time invalid') from error
    if moment.tzinfo is None or moment.astimezone(timezone.utc) > datetime.now(timezone.utc):
        raise RuntimeError('V3 boundary attestation time invalid')
    canonical = (json.dumps(saved, ensure_ascii=False, sort_keys=True,
                            separators=(',', ':')) + '\n').encode('utf-8')
    if raw != canonical:
        raise RuntimeError('V3 boundary attestation bytes are not canonical')
    expected = build_boundary_attestation(root, assess=assess, runtime=runtime)
    expected['createdAtUtc'] = created
    if saved != expected or path.read_bytes() != raw:
        raise RuntimeError('V3 boundary attestation or original bytes changed')
    return {'boundary': saved, 'boundaryAttestationSha256': digest(raw)}


def validate_final_metadata(boundary: dict, prior: dict, status: dict,
                            manifest: dict, seed_codes: list[str],
                            observations: dict) -> None:
    """Check the terminal child and exact newly observed area set."""
    pending = [code for code in seed_codes if code not in prior['observations']]
    if (not pending
            or boundary.get('seedCount') != len(seed_codes)
            or len(set(seed_codes)) != len(seed_codes)
            or boundary.get('priorCompletedAreas') != len(prior['observations'])
            or boundary.get('pendingAreas') != len(pending)
            or status.get('runId') != boundary.get('terminalFirstRunId')
            or status.get('phase') != 'finished' or status.get('exitCode') != 0
            or status.get('error') is not None or status.get('rateLimited') is not False
            or status.get('sourceSeedSha256') != boundary.get('seedSha256')
            or status.get('seedCount') != boundary.get('seedCount')
            or status.get('reusedCache') != boundary.get('priorCompletedAreas')
            or status.get('newlySaved') != len(pending)
            or status.get('attemptedAreas') != len(pending)
            or status.get('pendingAreas') != 0
            or status.get('lastAreaCode') != pending[-1]
            or type(status.get('requestsThisRun')) is not int
            or not len(pending) <= status['requestsThisRun'] <= 60
            or type(status.get('requestBudgetReached')) is not bool
            or manifest.get('seedCount') != len(seed_codes)
            or manifest.get('completedAreaCount') != len(seed_codes)
            or manifest.get('pendingAreaCount') != 0
            or manifest.get('allFirstPagesCached') is not True
            or any(manifest.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))
            or manifest.get('sourceSeedSha256') != boundary.get('seedSha256')
            or manifest.get('completedAreaCodes') != seed_codes
            or manifest.get('observations') != observations
            or any(observations.get(code) != value
                   for code, value in prior['observations'].items())):
        raise RuntimeError('terminal first-page status, coverage or source differs')


def check_final(root: Path = ROOT, *, runtime=None) -> dict:
    """Return only a private, read-only handoff assessment; never run probe."""
    root = Path(root).resolve()
    if not (root / ATTEST_REL).exists():
        _status_raw, current = read_object(root / V3['STATUS_REL'])
        _manifest_raw, first = read_object(root / V3['FIRST_REL'] / 'manifest.json')
        pending = first.get('pendingAreaCount')
        if (current.get('kind') == 'mca-reviewed-interleave-v3'
                and current.get('phase') in ('waiting', 'running')
                and current.get('publishable') is False
                and type(pending) is int and pending > 20):
            return {'state': 'not_due', 'readOnly': True, 'publishable': False,
                    'pendingAreas': pending}
        raise RuntimeError('V3 boundary attestation absent at terminal boundary')
    attestation_raw, boundary = read_object(root / ATTEST_REL)
    if (boundary.get('schemaVersion') != 1
            or boundary.get('kind') != 'mca-v3-firstpage-boundary-v1'
            or type(boundary.get('completedCycles')) is not int
            or boundary['completedCycles'] < 1
            or boundary.get('seedCount') != 3289
            or type(boundary.get('pendingAreas')) is not int
            or not 1 <= boundary['pendingAreas'] <= 20
            or boundary.get('priorCompletedAreas') != 3289 - boundary['pendingAreas']
            or boundary.get('terminalFirstRunId')
            != V3['first_id'](boundary['completedCycles'] + 1)
            or boundary.get('unstartedDetailRunId')
            != V3['detail_id'](boundary['completedCycles'] + 1)
            or not isinstance(boundary.get('oldStateSha256'), dict)
            or set(boundary['oldStateSha256']) != set(OLD_STATES)
            or any(boundary.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))):
        raise RuntimeError('V3 boundary attestation invalid')
    quiet_runtime((runtime or RUNTIME['_windows_observation'])())
    status_raw, state = read_object(root / V3['STATUS_REL'])
    if (digest(status_raw) != boundary['v3StatusSha256']
            or state.get('phase') != 'waiting'
            or state.get('stage') != 'first-page-controller'
            or state.get('completedCycles') != boundary['completedCycles']
            or state.get('checkpointSha256') != boundary['lastCheckpointSha256']
            or state.get('recoveryAttestationSha256')
            != boundary['v3RecoveryAttestationSha256']
            or state.get('implementationSha256') != V3['implementation']()
            or state.get('implementationSha256')
            != boundary['v3ImplementationSha256']
            or checkpoint_inventory(root, boundary['completedCycles'])
            != boundary['checkpointInventorySha256']
            or digest((root / V3['DETAIL_REL'] / 'manifest.json').read_bytes())
            != boundary['priorDetailManifestSha256']
            or digest((root / 'national-area-tree-seeds-20261119.json').read_bytes())
            != boundary['seedSha256']
            or digest((root / 'area-tree-20261119/manifest.json').read_bytes())
            != boundary['treeManifestSha256']
            or any(digest((root / name).read_bytes()) != sha
                   for name, sha in boundary['oldStateSha256'].items())):
        raise RuntimeError('V3 or predecessor evidence changed after boundary')
    modules = V3['modules']()
    proof, recovery_sha = V3['verify_migration'](root, modules)
    if (recovery_sha != boundary['v3RecoveryAttestationSha256']
            or proof['seedSha256'] != boundary['seedSha256']):
        raise RuntimeError('V3 recovery evidence changed after boundary')
    _checkpoint, prior_path, _detail = V3['checkpoint_paths'](
        root, boundary['completedCycles'])
    prior_raw, prior = read_object(prior_path)
    if digest(prior_raw) != boundary['priorFirstManifestSha256']:
        raise RuntimeError('prior first-page snapshot changed')
    first_root = root / V3['FIRST_REL']
    final_status_path = (first_root / 'batch-runs' /
                         (boundary['terminalFirstRunId'] + '.status.json'))
    final_status_raw, final_status = read_object(final_status_path)
    final_manifest_path = first_root / 'manifest.json'
    final_manifest_raw, final_manifest = read_object(final_manifest_path)
    seed_path = root / 'national-area-tree-seeds-20261119.json'
    document, seed_sha = FIRST['load_verified_seeds'](seed_path, root / 'area-tree-20261119')
    if seed_sha != boundary['seedSha256']:
        raise RuntimeError('official area seed changed')
    observations = FIRST['scan_cache'](first_root, document['seeds'], seed_sha)
    seed_codes = [seed['sbcode'] for seed in document['seeds']]
    validate_final_metadata(boundary, prior, final_status, final_manifest,
                            seed_codes, observations)
    expected = FIRST['progress_document'](seed_path, seed_sha, document['seeds'],
                                          observations)
    expected.pop('auditedAtUtc')
    actual = dict(final_manifest)
    actual.pop('auditedAtUtc', None)
    if actual != expected:
        raise RuntimeError('terminal first-page manifest differs from source pages')
    if (root / V3['DETAIL_REL'] / 'batch-runs' /
            (boundary['unstartedDetailRunId'] + '.status.json')).exists():
        raise RuntimeError('detail child started before terminal handoff review')
    inventory = hashlib.sha256()
    for code in seed_codes:
        path = first_root / f'area-{code}' / 'pages/00001.json'
        file_sha = digest(path.read_bytes())
        if file_sha != observations[code]['storedFileSha256']:
            raise RuntimeError('first-page source changed during final assessment')
        inventory.update(code.encode('ascii') + bytes.fromhex(file_sha))
    if (digest((root / ATTEST_REL).read_bytes()) != digest(attestation_raw)
            or (root / V3['STATUS_REL']).read_bytes() != status_raw
            or final_status_path.read_bytes() != final_status_raw
            or final_manifest_path.read_bytes() != final_manifest_raw
            or checkpoint_inventory(root, boundary['completedCycles'])
            != boundary['checkpointInventorySha256']):
        raise RuntimeError('terminal handoff evidence moved during assessment')
    return {'state': 'ready_for_handoff', 'readOnly': True, 'publishable': False,
            'boundaryAttestationSha256': digest(attestation_raw),
            'terminalStatusSha256': digest(final_status_raw),
            'terminalManifestSha256': digest(final_manifest_raw),
            'firstPageInventorySha256': inventory.hexdigest(),
            'completedAreaCount': len(seed_codes),
            'remainingLevel3Probe': 'not_started'}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--arm-boundary', action='store_true')
    action.add_argument('--check-final', action='store_true')
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        result = arm_boundary(args.root) if args.arm_boundary else check_final(args.root)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, IndexError) as error:
        result = {'state': 'blocked', 'readOnly': not args.arm_boundary,
                  'errorType': type(error).__name__,
                  'reasonCode': ('boundary_attestation_not_armed' if args.arm_boundary
                                 else 'final_handoff_evidence_unavailable_or_invalid'),
                  'publishable': False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['state'] in ('armed', 'ready_for_handoff', 'not_due') else 2


if __name__ == '__main__':
    raise SystemExit(main())
