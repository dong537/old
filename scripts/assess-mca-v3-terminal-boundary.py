"""Read-only assessment for the final MCA V3 first-page batch.

V3 deliberately accepts only partial first-page cycles. Before its final
batch, the scheduler must be stopped and a separate reviewed successor must
handle the collector's clean exit code 0. This command never requests the
site, creates a checkpoint, or modifies private collection state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
V3 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                    run_name='mca_terminal_boundary_audit')
ROOT = V3['ROOT']
MAX_FINAL_AREAS = 20


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def evaluate_boundary(status: dict, manifest: dict, *, seed_sha: str,
                      next_first_exists: bool, next_detail_exists: bool) -> dict:
    """Classify a locally consistent V3 snapshot without authorizing a run."""
    if status.get('kind') != 'mca-reviewed-interleave-v3':
        raise ValueError('unexpected V3 state kind')
    if status.get('publishable') is not False or status.get('nationalComplete') is not False:
        raise ValueError('private V3 state has invalid publication flags')
    if status.get('phase') != 'waiting':
        return {'state': 'not_quiescent', 'reason': 'v3_not_waiting'}
    count = status.get('completedCycles')
    if type(count) is not int or count < 0:
        raise ValueError('invalid V3 cycle count')
    if count == 0:
        return {'state': 'not_due', 'reason': 'initial_detail_cycle'}
    if status.get('stage') != 'first-page-controller':
        raise ValueError('unexpected V3 waiting stage')
    seed_count = manifest.get('seedCount')
    completed = manifest.get('completedAreaCount')
    pending = manifest.get('pendingAreaCount')
    if (manifest.get('sourceSeedSha256') != seed_sha
            or type(seed_count) is not int or seed_count != 3289
            or type(completed) is not int or type(pending) is not int
            or completed + pending != seed_count or not 0 <= pending <= seed_count
            or manifest.get('publishable') is not False
            or manifest.get('nationalComplete') is not False
            or manifest.get('snapshotVerified') is not False):
        raise ValueError('first-page manifest coverage or source differs')
    if pending == 0:
        raise ValueError('V3 waiting checkpoint already claims terminal coverage')
    if manifest.get('allFirstPagesCached') is not False:
        raise ValueError('partial first-page manifest has terminal flag')
    if next_first_exists or next_detail_exists:
        raise ValueError('successor batch exists at waiting boundary')
    if pending > MAX_FINAL_AREAS:
        return {'state': 'not_due', 'reason': 'more_than_one_batch_remaining',
                'pendingAreas': pending}
    return {'state': 'candidate', 'reason': 'final_batch_requires_new_controller',
            'pendingAreas': pending, 'completedCycles': count,
            'requiresSchedulerStopped': True, 'requiresProcessLivenessCheck': True}


def assess(root: Path = ROOT) -> dict:
    root = Path(root).resolve()
    status_path = root / V3['STATUS_REL']
    status_raw, status = V3['read_object'](status_path)
    if status.get('phase') != 'waiting':
        return {'schemaVersion': 1, 'scope': 'private_mca_v3_terminal_boundary',
                'readOnly': True, 'publishable': False,
                'assessment': evaluate_boundary(status, {}, seed_sha='',
                                                next_first_exists=False,
                                                next_detail_exists=False)}
    modules = V3['modules']()
    proof, attestation_sha = V3['verify_migration'](root, modules)
    if (status.get('recoveryAttestationSha256') != attestation_sha
            or status.get('implementationSha256') != V3['implementation']()):
        raise RuntimeError('V3 attestation or implementation differs')
    V3['verify_history'](root, status, proof)
    if status.get('completedCycles', 0) > 0:
        V3['audit_existing_details'](root, modules, proof, first_cycle=False)
    manifest_path = root / V3['FIRST_REL'] / 'manifest.json'
    manifest_raw, manifest = V3['read_object'](manifest_path)
    number = status['completedCycles'] + 1
    next_first_id = V3['first_id'](number)
    next_detail_id = V3['detail_id'](number)
    result = evaluate_boundary(
        status, manifest, seed_sha=proof['seedSha256'],
        next_first_exists=(root / V3['FIRST_REL'] / 'batch-runs' /
                           (next_first_id + '.status.json')).exists(),
        next_detail_exists=(root / V3['DETAIL_REL'] / 'batch-runs' /
                            (next_detail_id + '.status.json')).exists())
    if status_path.read_bytes() != status_raw or manifest_path.read_bytes() != manifest_raw:
        raise RuntimeError('V3 status or first-page manifest changed during assessment')
    return {'schemaVersion': 1, 'scope': 'private_mca_v3_terminal_boundary',
            'readOnly': True, 'publishable': False,
            'statusSha256': digest(status_raw),
            'firstManifestSha256': digest(manifest_raw),
            'lastCheckpointSha256': status.get('checkpointSha256'),
            'nextFirstPageRunId': next_first_id,
            'nextDetailRunId': next_detail_id,
            'assessment': result}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        report = assess(args.root)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        report = {'schemaVersion': 1, 'scope': 'private_mca_v3_terminal_boundary',
                  'readOnly': True, 'publishable': False,
                  'assessment': {'state': 'invalid', 'reason': type(error).__name__}}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 2 if report['assessment']['state'] == 'invalid' else 0


if __name__ == '__main__':
    raise SystemExit(main())
