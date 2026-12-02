"""Offline handoff proof from the verified MCA V4 grey batch to continuation.

--attest exclusively creates one private proof while holding controller, tree
and site locks. --check verifies frozen evidence even after later live manifests
and the rolling request ledger move forward. Neither command accesses MCA.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import runpy

PROJECT = Path(__file__).resolve().parents[1]
GREY = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v4-grey.py'),
                      run_name='mca_v4_grey_handoff_verifier')
V4 = GREY['V4']
ATTEST = GREY['ATTEST']
V3 = GREY['V3']
ROOT = GREY['ROOT']
MIRROR = GREY['MIRROR']
PROOF_REL = Path('batch-runs/interleave-v4-grey-handoff.json')
OLD_MIRROR_SHA = ATTEST['CASE']['mirror']
GREY_MIRROR_SHA = '51b3721f17ed8e618355526d9802830740a3ae96096f4800ff6e14a1d420d043'
GREY_CHECKPOINT_SHA = '961f26b5b2a9b1a6e8dcbd3b019a83499c066f1be2374476de1894a6d2b39a3e'
NEXT_FIRST = 'firstpage-20261119-auto-0015'
NEXT_DETAIL = 'inc-20261119-0009'
SHA = re.compile(r'[0-9a-f]{64}\Z')
MUTABLE = {'hourly-request-budget.json',
           'national-area-first-pages-20261119/manifest.json',
           'national-incremental-details-20261119/manifest.json'}
FIXED = (
    'batch-runs/interleave-v3.status.json',
    'batch-runs/interleave-v3-checkpoints/cycle-0002.json',
    'batch-runs/firstpage-0013.clock-recovery-v4.json',
    'batch-runs/interleave-v4.status.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.detail-manifest.json',
    'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0013.status.json',
    'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0014.status.json',
    'national-incremental-details-20261119/batch-runs/inc-20261119-0008.status.json',
)
GREY_NEW_REQUIRED = {
    'batch-runs/firstpage-0013.clock-recovery-v4.json',
    'batch-runs/interleave-v4.status.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json',
    'batch-runs/interleave-v4-checkpoints/grey-0001.detail-manifest.json',
    'national-area-first-pages-20261119/area-320800000000/pages/00001.json',
    'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0014.status.json',
    'national-incremental-details-20261119/batch-runs/inc-20261119-0008.status.json',
}


def digest(data: bytes) -> str:
    return V4['digest'](data)


def canonical(value: dict) -> bytes:
    return ATTEST['canonical'](value)


def read(path: Path) -> tuple[bytes, dict]:
    return V4['read'](path)


def snapshot_inventory(mirror: Path, snapshot_sha: str, *, root: Path | None = None,
                       expected_count: int) -> tuple[dict, dict[str, str]]:
    """Verify every content-addressed object; optionally compare source bytes."""
    if not SHA.fullmatch(snapshot_sha):
        raise RuntimeError('private mirror SHA invalid')
    raw, snapshot = read(mirror / 'snapshots' / (snapshot_sha + '.json'))
    files = snapshot.get('files')
    if (digest(raw) != snapshot_sha or snapshot.get('schemaVersion') != 1
            or snapshot.get('fileCount') != expected_count
            or snapshot.get('sourceInventoryStable') is not True
            or snapshot.get('rawBodyCounts', {}).get('rawBodiesInvalid') != 0
            or snapshot.get('nationalComplete') is not False
            or snapshot.get('publishable') is not False
            or not isinstance(files, list) or len(files) != expected_count):
        raise RuntimeError('private mirror snapshot differs from reviewed inventory')
    inventory: dict[str, str] = {}
    for item in files:
        name, item_sha, object_name = (item.get(key) for key in
                                       ('sourceRelativePath', 'sha256', 'objectRelativePath'))
        if (not isinstance(name, str) or not isinstance(item_sha, str)
                or not SHA.fullmatch(item_sha) or not isinstance(object_name, str)):
            raise RuntimeError('mirror inventory entry invalid')
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts or name in inventory:
            raise RuntimeError('mirror source path invalid or repeated')
        if object_name != f'objects/{item_sha[:2]}/{item_sha}{relative.suffix}':
            raise RuntimeError('mirror object path differs from content address')
        object_raw = (mirror / object_name).read_bytes()
        if digest(object_raw) != item_sha or len(object_raw) != item.get('bytes'):
            raise RuntimeError(f'{name}: mirror object bytes changed')
        if root is not None and (root / relative).read_bytes() != object_raw:
            raise RuntimeError(f'{name}: source differs from mirrored grey snapshot')
        inventory[name] = item_sha
    return snapshot, inventory


def derive_new_sources(old: dict[str, str], new: dict[str, str]) -> dict[str, str]:
    changed = {name for name in old.keys() & new.keys()
               if old[name] != new[name]}
    added = {name: sha for name, sha in new.items() if name not in old}
    if (changed != MUTABLE or len(added) != 13
            or not GREY_NEW_REQUIRED <= set(added)
            or set(old) - set(new)):
        raise RuntimeError('grey mirror delta differs from reviewed batch')
    return added


def audit(root: Path = ROOT, *, mirror: Path = MIRROR, grey_verify=None) -> dict:
    """Use only before continuation changes live manifests or the ledger."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT:
        raise RuntimeError('V4 handoff source root differs from reviewed cache')
    result = (grey_verify or GREY['verify'])(root, mirror=mirror)
    if (result.get('phase') != 'verified_finished'
            or result.get('checkpointSha256') != GREY_CHECKPOINT_SHA
            or result.get('newListPages') != 1
            or result.get('newCompleteDetails') != 1
            or result.get('requestSlots') != 5):
        raise RuntimeError('V4 grey outcome not independently verified')
    pointer = json.loads((mirror / 'latest.json').read_bytes())
    if pointer != {'schemaVersion': 1, 'snapshotSha256': GREY_MIRROR_SHA}:
        raise RuntimeError('private mirror latest is not the verified grey batch')
    _, prior = snapshot_inventory(mirror, OLD_MIRROR_SHA, expected_count=1022)
    _, current = snapshot_inventory(mirror, GREY_MIRROR_SHA, root=root,
                                    expected_count=1035)
    added = derive_new_sources(prior, current)
    first_snapshot = (root / V4['FIRST_SNAPSHOT_REL']).read_bytes()
    detail_snapshot = (root / V4['DETAIL_SNAPSHOT_REL']).read_bytes()
    ledger = (root / 'hourly-request-budget.json').read_bytes()
    first_manifest = json.loads(first_snapshot)
    detail_manifest = json.loads(detail_snapshot)
    if (first_manifest.get('completedAreaCount') != 159
            or detail_manifest.get('completedDetailCount') != 41
            or detail_manifest.get('completedAreaCount') != 159
            or current.get('national-area-first-pages-20261119/manifest.json')
            != digest(first_snapshot)
            or current.get('national-incremental-details-20261119/manifest.json')
            != digest(detail_snapshot)
            or current.get('hourly-request-budget.json') != digest(ledger)
            or digest((root / V4['CHECKPOINT_REL']).read_bytes()) != GREY_CHECKPOINT_SHA):
        raise RuntimeError('grey manifests, ledger or checkpoint differs from mirror')
    fixed = {name: digest((root / name).read_bytes()) for name in FIXED}
    if any(current.get(name) != value for name, value in fixed.items()):
        raise RuntimeError('frozen grey source differs from private mirror')
    return {
        'schemaVersion': 1, 'kind': 'mca-v4-grey-continuation-handoff',
        'createdAtUtc': datetime.now(timezone.utc).isoformat(),
        'greyCheckpointSha256': GREY_CHECKPOINT_SHA,
        'firstManifestSha256': digest(first_snapshot),
        'detailManifestSha256': digest(detail_snapshot),
        'ledgerSha256': digest(ledger),
        'mirrorSnapshotSha256': GREY_MIRROR_SHA,
        'savedPageCount': 159, 'completedDetailCount': 41,
        'nextFirstRunId': NEXT_FIRST, 'nextDetailRunId': NEXT_DETAIL,
        'v4GreyProofSha256': digest((root / ATTEST['PROOF_REL']).read_bytes()),
        'fixedSourceSha256': fixed, 'newSourceSha256': added,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }


def check(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    """Verify immutable handoff evidence after live sources have advanced."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT:
        raise RuntimeError('V4 handoff source root differs from reviewed cache')
    raw, saved = read(root / PROOF_REL)
    if (raw != canonical(saved) or saved.get('schemaVersion') != 1
            or saved.get('kind') != 'mca-v4-grey-continuation-handoff'
            or saved.get('greyCheckpointSha256') != GREY_CHECKPOINT_SHA
            or saved.get('mirrorSnapshotSha256') != GREY_MIRROR_SHA
            or saved.get('savedPageCount') != 159
            or saved.get('completedDetailCount') != 41
            or saved.get('nextFirstRunId') != NEXT_FIRST
            or saved.get('nextDetailRunId') != NEXT_DETAIL
            or saved.get('nationalComplete') is not False
            or saved.get('snapshotVerified') is not False
            or saved.get('publishable') is not False):
        raise RuntimeError('V4 handoff proof schema or reviewed boundary differs')
    fixed = saved.get('fixedSourceSha256')
    added = saved.get('newSourceSha256')
    if (not isinstance(fixed, dict) or set(fixed) != set(FIXED)
            or not isinstance(added, dict) or len(added) != 13
            or not GREY_NEW_REQUIRED <= set(added)
            or any(not isinstance(value, str) or not SHA.fullmatch(value)
                   for value in (*fixed.values(), *added.values()))):
        raise RuntimeError('V4 handoff source bindings invalid')
    _, prior = snapshot_inventory(mirror, OLD_MIRROR_SHA, expected_count=1022)
    _, frozen = snapshot_inventory(mirror, GREY_MIRROR_SHA, expected_count=1035)
    if (derive_new_sources(prior, frozen) != added
            or any(frozen.get(name) != value or digest((root / name).read_bytes()) != value
                   for name, value in {**fixed, **added}.items())
            or saved['firstManifestSha256'] !=
            digest((root / V4['FIRST_SNAPSHOT_REL']).read_bytes())
            or saved['detailManifestSha256'] !=
            digest((root / V4['DETAIL_SNAPSHOT_REL']).read_bytes())
            or saved['ledgerSha256'] != frozen.get('hourly-request-budget.json')
            or saved['firstManifestSha256'] !=
            frozen.get('national-area-first-pages-20261119/manifest.json')
            or saved['detailManifestSha256'] !=
            frozen.get('national-incremental-details-20261119/manifest.json')
            or saved['v4GreyProofSha256'] !=
            digest((root / ATTEST['PROOF_REL']).read_bytes())):
        raise RuntimeError('frozen V4 grey proof, source or mirror changed')
    return {'proofSha256': digest(raw), 'proof': saved}


def attest(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None,
           grey_verify=None) -> dict:
    """Create the proof once while holding controller, tree and site locks."""
    root = Path(root).resolve()
    if root != ROOT:
        raise RuntimeError('V4 handoff source root differs from reviewed cache')
    modules = V3['modules']()
    lock = modules['fetcher']['exclusive_run_lock']
    tree_lock = modules['tree']['controller_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with lock(root):
                V4['runtime_quiet'](runtime)
                V4['require_stops_clear'](root)
                if (root / PROOF_REL).exists():
                    raise RuntimeError('V4 grey handoff proof already exists')
                value = audit(root, mirror=mirror, grey_verify=grey_verify)
                # Recompute the acceptance result under the same locks before writing.
                result = (grey_verify or GREY['verify'])(root, mirror=mirror)
                if (result.get('phase') != 'verified_finished'
                        or result.get('checkpointSha256') != value['greyCheckpointSha256']):
                    raise RuntimeError('grey source changed during V4 handoff attestation')
                raw = canonical(value)
                V3['exclusive'](root / PROOF_REL, raw)
    return {'phase': 'attested', 'proofSha256': digest(raw),
            'publishable': False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--attest', action='store_true')
    action.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    try:
        value = attest() if args.attest else check()
        print(json.dumps(value, ensure_ascii=False), flush=True)
        return 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
