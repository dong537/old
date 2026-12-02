"""Read-only verification of the one-shot MCA V4 grey list/detail batch.

This is an acceptance check, not a collector or a publication gate. It never
opens a network connection and never writes the private source tree.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import runpy

PROJECT = Path(__file__).resolve().parents[1]
V4 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v4.py'),
                    run_name='mca_v4_grey_verification')
ATTEST = V4['ATTEST']
V3 = V4['V3']
FIRST = V4['FIRST']
ROOT = V4['ROOT']
MIRROR = ATTEST['MIRROR']
SHA = re.compile(r'[0-9a-f]{64}\Z')
REVIEWED_PROOF_SHA = '9158da68ee1bf23aa0e2a4f2bc579f918a662904395b301af3c78bde5f04822a'


def read(path: Path) -> tuple[bytes, dict]:
    return V4['read'](path)


def frozen_ledger(mirror: Path, proof: dict) -> bytes:
    """Recover the attested pre-grey ledger from the immutable mirror object."""
    snapshot_sha = proof['sourceSha256']['mirrorSnapshot']
    if snapshot_sha != ATTEST['CASE']['mirror']:
        raise RuntimeError('V4 proof points to another private mirror')
    raw, snapshot = read(mirror / 'snapshots' / (snapshot_sha + '.json'))
    if (V4['digest'](raw) != snapshot_sha
            or snapshot.get('fileCount') != 1022
            or snapshot.get('sourceInventoryStable') is not True
            or snapshot.get('publishable') is not False):
        raise RuntimeError('frozen private mirror changed')
    entries = [item for item in snapshot.get('files', [])
               if item.get('sourceRelativePath') == 'hourly-request-budget.json']
    if len(entries) != 1:
        raise RuntimeError('frozen mirror ledger object missing or ambiguous')
    entry = entries[0]
    expected = proof['sourceSha256']['hourlyLedger']
    if (entry.get('sha256') != expected
            or entry.get('objectRelativePath') !=
            f'objects/{expected[:2]}/{expected}.json'):
        raise RuntimeError('mirror ledger binding differs from V4 proof')
    ledger_raw = (mirror / entry['objectRelativePath']).read_bytes()
    if V4['digest'](ledger_raw) != expected:
        raise RuntimeError('frozen ledger object changed')
    return ledger_raw


def verify_ledger_delta(before_raw: bytes, after_raw: bytes,
                        first: dict, detail: dict) -> tuple[int, int]:
    """Check booked slots independently of the child-reported counts."""
    before, after = json.loads(before_raw), json.loads(after_raw)
    if any(item.get('schemaVersion') != 1 or item.get('limit') != 60
           or item.get('windowSeconds') != 3600 for item in (before, after)):
        raise RuntimeError('shared ledger contract changed')
    old = [ATTEST['moment'](item) for item in before['requestStartedAtUtc']]
    new = [ATTEST['moment'](item) for item in after['requestStartedAtUtc']]
    first_count, detail_count = first.get('requestsThisRun'), detail.get('requestsThisRun')
    if (type(first_count) is not int or not 1 <= first_count <= 2
            or type(detail_count) is not int or not 1 <= detail_count <= 6
            or len(new) > 60 or old != sorted(set(old))
            or new != sorted(set(new)) or len(new) < first_count + detail_count):
        raise RuntimeError('V4 request counts or ledger order invalid')
    total = first_count + detail_count
    retained, booked = new[:-total], new[-total:]
    if (retained != old[len(old) - len(retained):]
            or len(retained) > len(old)
            or (booked and old and booked[0] <= old[-1])):
        raise RuntimeError('shared ledger changed outside V4 grey batch')
    first_slots, detail_slots = booked[:first_count], booked[first_count:]
    first_start, first_end = (ATTEST['moment'](first[key]) for key in
                              ('startedAtUtc', 'endedAtUtc'))
    detail_start, detail_end = (ATTEST['moment'](detail[key]) for key in
                                ('startedAtUtc', 'endedAtUtc'))
    if (first_start > first_end or first_end > detail_start
            or detail_start > detail_end
            or any(not first_start <= item <= first_end for item in first_slots)
            or any(not detail_start <= item <= detail_end for item in detail_slots)):
        raise RuntimeError('booked request slots disagree with child time windows')
    return first_count, detail_count


def verify_bundle(*, status: dict, proof: dict, proof_sha: str, checkpoint: dict,
                  checkpoint_raw: bytes, first: dict, first_raw: bytes,
                  detail: dict, detail_raw: bytes, first_manifest: bytes,
                  detail_manifest: bytes, first_snapshot: bytes,
                  detail_snapshot: bytes, before_ledger: bytes,
                  after_ledger: bytes) -> dict:
    """Validate immutable checkpoint bindings; suitable for synthetic fixtures."""
    if (status.get('schemaVersion') != 1
            or status.get('kind') != 'mca-reviewed-interleave-v4'
            or status.get('phase') != 'finished'
            or status.get('stage') != 'incremental-detail-controller'
            or status.get('proofSha256') != proof_sha
            or status.get('activeFirstPageRunId') != ATTEST['FIRST_SUCCESSOR']
            or status.get('activeDetailRunId') != ATTEST['DETAIL_SUCCESSOR']
            or status.get('checkpointName') != V4['CHECKPOINT_REL'].name
            or status.get('checkpointSha256') != V4['digest'](checkpoint_raw)
            or status.get('newListPages') != 1
            or status.get('newCompleteDetails') != 1
            or status.get('nationalComplete') is not False
            or status.get('publishable') is not False
            or status.get('implementationSha256') != V4['implementation']()):
        raise RuntimeError('V4 finished state differs from reviewed one-shot contract')
    if (checkpoint_raw != ATTEST['canonical'](checkpoint)
            or checkpoint.get('schemaVersion') != 1
            or checkpoint.get('kind') != 'mca-interleave-v4-one-shot-grey'
            or checkpoint.get('v4ProofSha256') != proof_sha
            or checkpoint.get('priorV3CheckpointSha256') != ATTEST['CASE']['checkpoint']
            or checkpoint.get('firstRunId') != ATTEST['FIRST_SUCCESSOR']
            or checkpoint.get('detailRunId') != ATTEST['DETAIL_SUCCESSOR']
            or checkpoint.get('newListPages') != 1
            or checkpoint.get('newCompleteDetails') != 1
            or checkpoint.get('nationalComplete') is not False
            or checkpoint.get('publishable') is not False):
        raise RuntimeError('V4 grey checkpoint differs from finished state')
    files = checkpoint.get('fileSha256', {})
    expected = {
        'firstStatus': V4['digest'](first_raw),
        'detailStatus': V4['digest'](detail_raw),
        'firstManifest': V4['digest'](first_manifest),
        'detailManifest': V4['digest'](detail_manifest),
        'hourlyLedger': V4['digest'](after_ledger),
    }
    if (files != expected or first_snapshot != first_manifest
            or detail_snapshot != detail_manifest
            or status.get('firstStatusSha256') != expected['firstStatus']
            or status.get('firstManifestSha256') != expected['firstManifest']
            or status.get('ledgerBeforeSha256') != V4['digest'](before_ledger)
            or status.get('ledgerFinalSha256') != expected['hourlyLedger']
            or status.get('ledgerBeforeSha256') !=
            proof['sourceSha256']['hourlyLedger']
            or not SHA.fullmatch(str(status.get('ledgerAfterFirstSha256', '')))):
        raise RuntimeError('V4 checkpoint, source snapshots or ledger hashes differ')
    if (first.get('runId') != ATTEST['FIRST_SUCCESSOR']
            or first.get('phase') != 'finished' or first.get('exitCode') != 1
            or first.get('error') is not None or first.get('rateLimited') is not False
            or first.get('newlySaved') != 1
            or first.get('lastAreaCode') != ATTEST['FAILED_CODE']
            or detail.get('runId') != ATTEST['DETAIL_SUCCESSOR']
            or detail.get('phase') != 'finished'
            or detail.get('exitCode') not in (0, 1)
            or detail.get('error') is not None
            or detail.get('rateLimited') is not False
            or detail.get('newlySavedDetails') != 1
            or detail.get('completedDetailCount') != proof['completedDetailCount'] + 1):
        raise RuntimeError('V4 child statuses differ from one-page/one-detail batch')
    first_count, detail_count = verify_ledger_delta(
        before_ledger, after_ledger, first, detail)
    started, ended = (ATTEST['moment'](status[key]) for key in
                      ('startedAtUtc', 'endedAtUtc'))
    if (started > ATTEST['moment'](first['startedAtUtc'])
            or ended < ATTEST['moment'](detail['endedAtUtc'])
            or ended > datetime.now(timezone.utc)):
        raise RuntimeError('V4 controller time window differs from child batches')
    return {'phase': 'verified_finished', 'newListPages': 1,
            'newCompleteDetails': 1, 'requestSlots': first_count + detail_count,
            'checkpointSha256': V4['digest'](checkpoint_raw),
            'nationalComplete': False, 'publishable': False}


def verify(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    """Re-audit the complete V4 outcome without changing source files."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT:
        raise RuntimeError('V4 source root differs from reviewed private cache')
    status_path = root / V4['STATUS_REL']
    if not status_path.exists():
        if (root / V4['CHECKPOINT_REL']).exists():
            raise RuntimeError('V4 checkpoint exists without controller state')
        return {'phase': 'not_started', 'nationalComplete': False, 'publishable': False}
    status_raw, status = read(status_path)
    if status.get('phase') == 'blocked':
        return {'phase': 'blocked', 'stage': status.get('stage'),
                'error': status.get('error'), 'nationalComplete': False,
                'publishable': False}
    if status.get('phase') == 'running':
        return {'phase': 'in_progress', 'stage': status.get('stage'),
                'nationalComplete': False, 'publishable': False}
    if status.get('phase') != 'finished':
        raise RuntimeError('unknown V4 controller phase')
    proof_raw, proof = read(root / ATTEST['PROOF_REL'])
    if (proof_raw != ATTEST['canonical'](proof)
            or proof.get('kind') != 'mca-firstpage-0013-clock-recovery-v4'
            or V4['digest'](proof_raw) != REVIEWED_PROOF_SHA
            or proof.get('sourceSha256', {}).get('batch-runs/interleave-v3.status.json')
            != ATTEST['CASE']['v3Status']
            or proof.get('sourceSha256', {}).get(
                'national-area-first-pages-20261119/batch-runs/' +
                ATTEST['FAILED_ID'] + '.status.json') != ATTEST['CASE']['failedStatus']
            or proof.get('sourceSha256', {}).get(
                'batch-runs/interleave-v3-checkpoints/cycle-0002.json')
            != ATTEST['CASE']['checkpoint']
            or proof.get('sourceSha256', {}).get('mirrorSnapshot') != ATTEST['CASE']['mirror']
            or proof.get('sourceSha256', {}).get('hourlyLedger') != ATTEST['CASE']['ledger']
            or proof.get('savedPageCount') != ATTEST['CASE']['pageCount']
            or proof.get('nextFirstRunId') != ATTEST['FIRST_SUCCESSOR']
            or proof.get('nextDetailRunId') != ATTEST['DETAIL_SUCCESSOR']
            or proof.get('publishable') is not False):
        raise RuntimeError('V4 pre-grey proof differs from frozen case')
    proof_sha = V4['digest'](proof_raw)
    bound_proof = {**proof, 'v4ProofSha256': proof_sha}
    V4['old_sources_unchanged'](root, bound_proof)
    before_ledger = frozen_ledger(mirror, proof)
    checkpoint_raw, checkpoint = read(root / V4['CHECKPOINT_REL'])
    first_dir, detail_dir = root / V3['FIRST_REL'], root / V3['DETAIL_REL']
    first_path = first_dir / 'batch-runs' / (ATTEST['FIRST_SUCCESSOR'] + '.status.json')
    detail_path = detail_dir / 'batch-runs' / (ATTEST['DETAIL_SUCCESSOR'] + '.status.json')
    first_raw, first = read(first_path)
    detail_raw, detail = read(detail_path)
    first_manifest = (first_dir / 'manifest.json').read_bytes()
    detail_manifest = (detail_dir / 'manifest.json').read_bytes()
    first_snapshot = (root / V4['FIRST_SNAPSHOT_REL']).read_bytes()
    detail_snapshot = (root / V4['DETAIL_SNAPSHOT_REL']).read_bytes()
    after_ledger = (root / 'hourly-request-budget.json').read_bytes()
    result = verify_bundle(
        status=status, proof=proof, proof_sha=proof_sha,
        checkpoint=checkpoint, checkpoint_raw=checkpoint_raw,
        first=first, first_raw=first_raw, detail=detail, detail_raw=detail_raw,
        first_manifest=first_manifest, detail_manifest=detail_manifest,
        first_snapshot=first_snapshot, detail_snapshot=detail_snapshot,
        before_ledger=before_ledger, after_ledger=after_ledger)
    frozen = json.loads(V3['checkpoint_paths'](root, 2)[1].read_bytes())
    prior_pages = frozen['observations']
    audited_first, _ = V4['audit_first'](root, bound_proof, prior_pages, first)
    if audited_first != first_manifest:
        raise RuntimeError('V4 first-page raw cache changed after checkpoint')
    modules = V3['modules']()
    audited_detail = V3['audit_detail_batch'](
        root, modules, ATTEST['DETAIL_SUCCESSOR'],
        previous_completed=proof['completedDetailCount'], max_ids=1, max_requests=6)
    if audited_detail != detail:
        raise RuntimeError('V4 dual-endpoint detail cache changed')
    stable = {status_path: status_raw, root / V4['CHECKPOINT_REL']: checkpoint_raw,
              first_path: first_raw, detail_path: detail_raw,
              first_dir / 'manifest.json': first_manifest,
              detail_dir / 'manifest.json': detail_manifest,
              root / 'hourly-request-budget.json': after_ledger}
    if any(path.read_bytes() != raw for path, raw in stable.items()):
        raise RuntimeError('V4 source changed during read-only verification')
    V4['old_sources_unchanged'](root, bound_proof)
    if (root / ATTEST['PROOF_REL']).read_bytes() != proof_raw:
        raise RuntimeError('V4 proof changed during read-only verification')
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', required=True)
    parser.parse_args(argv)
    try:
        result = verify()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return (0 if result['phase'] == 'verified_finished'
                else 1 if result['phase'] in ('not_started', 'in_progress') else 2)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({'phase': 'blocked', 'error': f'{type(error).__name__}: {error}',
                          'nationalComplete': False, 'publishable': False},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
