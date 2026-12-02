"""Attest the frozen V3 first-page -0013 clock-HEAD failure offline.

The old controller, status, checkpoint, HTTP pages and ledger are read only.
Only --attest writes a new, immutable V4 proof; neither action requests MCA.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
MIRROR = PROJECT.parent / 'newdata/mca-private-raw-20261119'
V3 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                    run_name='mca_v4_prior_controller')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v4_first_audit')
RUNTIME = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v3-observed-preflight.py'),
                         run_name='mca_v4_runtime_check')
PROOF_REL = Path('batch-runs/firstpage-0013.clock-recovery-v4.json')
FAILED_ID = 'firstpage-20261119-auto-0013'
FIRST_SUCCESSOR = 'firstpage-20261119-auto-0014'
DETAIL_SUCCESSOR = 'inc-20261119-0008'
FAILED_CODE = '320800000000'
CASE = {
    'v3Status': '9cce8ad46c0784bb12e740776d7cf7a592864dd9d7c554fd1fddc05bc62cc044',
    'failedStatus': '8d9ba536c48c683d16327182ff54bc8c2027162228424ee92bbf2c74aaf7c07f',
    'checkpoint': 'efb033c093b88ff21faaf040b2dc8eb2b8441c7524b7e21ad5ca7ac4989378e5',
    'firstFrozen': 'f3b3900bd3058816ee32615d633574163cbaa67f715546713df4cb51dba1b546',
    'firstLive': '2431ec10e2f163471711125c7558d8bbf1dec3be1b812824a476310f4f200d3e',
    'detailFrozen': '2834d87002859e083eec5809f47f24d142aeea6efb77c8e9df88ce9373591d34',
    'ledger': 'e3021c37bb4639b479158e63a22a65c395cc6f0d87e6110f79853b1d6d19a154',
    'mirror': 'bb2e6080bd126699039d4d0f16def6ef965953b217940288410a01df39893589',
    'seed': 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
    'pageCount': 158,
}


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_object(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: JSON object required')
    return raw, value


def moment(value: str) -> datetime:
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        raise RuntimeError('timestamp lacks timezone')
    return when.astimezone(timezone.utc)


def compare_manifest(frozen: dict, live: dict) -> None:
    """Only the legacy collector's pre-request audit timestamp may drift."""
    if set(frozen) != set(live) or frozen.get('auditedAtUtc') == live.get('auditedAtUtc'):
        raise RuntimeError('first-page manifest drift is not the reviewed clock case')
    old, new = dict(frozen), dict(live)
    old.pop('auditedAtUtc')
    new.pop('auditedAtUtc')
    if old != new or moment(live['auditedAtUtc']) <= moment(frozen['auditedAtUtc']):
        raise RuntimeError('first-page manifest changed beyond auditedAtUtc')


def validate_failed_boundary(v3: dict, failed: dict, checkpoint: dict,
                             ordered: list[str]) -> None:
    if (v3.get('kind') != 'mca-reviewed-interleave-v3'
            or v3.get('phase') != 'blocked'
            or v3.get('stage') != 'first-page-controller'
            or v3.get('activeFirstPageRunId') != FAILED_ID
            or v3.get('completedCycles') != 2
            or v3.get('checkpointName') != 'cycle-0002.json'
            or v3.get('checkpointSha256') != CASE['checkpoint']
            or v3.get('error') != 'RuntimeError: V3 first-page child failed; detail request not sent'
            or v3.get('publishable') is not False
            or checkpoint.get('cycleNumber') != 2
            or checkpoint.get('firstPageRunId') != 'firstpage-20261119-auto-0012'
            or checkpoint.get('detailRunId') != 'inc-20261119-0007'
            or checkpoint.get('pendingAreas') != 3289 - CASE['pageCount']
            or checkpoint.get('fileSha256', {}).get('firstManifest') != CASE['firstFrozen']
            or checkpoint.get('fileSha256', {}).get('detailManifest') != CASE['detailFrozen']
            or failed.get('runId') != FAILED_ID
            or failed.get('phase') != 'finished' or failed.get('exitCode') != 2
            or failed.get('error') != 'FetchError: server clock calibration failed: URLError'
            or failed.get('rateLimited') is not False
            or failed.get('requestBudgetReached') is not False
            or failed.get('sourceSeedSha256') != CASE['seed']
            or failed.get('seedCount') != 3289
            or failed.get('reusedCache') != CASE['pageCount']
            or failed.get('attemptedAreas') != 1
            or failed.get('newlySaved') != 0
            or failed.get('pendingAreas') != 3289 - CASE['pageCount']
            or failed.get('requestsThisRun') != 1
            or failed.get('lastAreaCode') != FAILED_CODE
            or len(ordered) != 3289
            or ordered[CASE['pageCount']] != FAILED_CODE):
        raise RuntimeError('V3 clock failure differs from the reviewed boundary')


def verify_frozen_chain(root: Path, v3: dict, prior: dict) -> None:
    """Run the V3 chain validator against a copy with its frozen live pointer."""
    with tempfile.TemporaryDirectory(prefix='mca-v4-v3-chain-') as name:
        copy_root = Path(name)
        for number in (1, 2):
            for path in (*V3['checkpoint_paths'](root, number),
                         root / V3['FIRST_REL'] / 'batch-runs' /
                         (V3['first_id'](number) + '.status.json'),
                         root / V3['DETAIL_REL'] / 'batch-runs' /
                         (V3['detail_id'](number) + '.status.json')):
                target = copy_root / path.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
        for source, target in (
                (V3['checkpoint_paths'](root, 2)[1],
                 copy_root / V3['FIRST_REL'] / 'manifest.json'),
                (V3['checkpoint_paths'](root, 2)[2],
                 copy_root / V3['DETAIL_REL'] / 'manifest.json')):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        V3['verify_history'](copy_root, v3, prior)


def verify_mirror(mirror: Path, hashes: dict[str, str]) -> None:
    pointer = json.loads((mirror / 'latest.json').read_bytes())
    if pointer != {'schemaVersion': 1, 'snapshotSha256': CASE['mirror']}:
        raise RuntimeError('private mirror pointer changed')
    raw = (mirror / 'snapshots' / (CASE['mirror'] + '.json')).read_bytes()
    if digest(raw) != CASE['mirror']:
        raise RuntimeError('private mirror snapshot changed')
    snapshot = json.loads(raw)
    if (snapshot.get('fileCount') != 1022
            or snapshot.get('sourceInventoryStable') is not True
            or snapshot.get('rawBodyCounts', {}).get('rawBodiesInvalid') != 0
            or snapshot.get('publishable') is not False):
        raise RuntimeError('private mirror inventory invalid')
    files = snapshot.get('files')
    if not isinstance(files, list) or len(files) != snapshot['fileCount']:
        raise RuntimeError('private mirror file list invalid')
    by_path = {item['sourceRelativePath']: item['sha256'] for item in files}
    if len(by_path) != len(files) or any(by_path.get(name) != value
                                       for name, value in hashes.items()):
        raise RuntimeError('private mirror misses reviewed failure bytes')


def audit(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    """Read all failure evidence; this function never touches the network."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    modules = V3['modules']()
    prior, v3_proof_sha = V3['verify_migration'](root, modules)
    status_path = root / V3['STATUS_REL']
    first_dir, detail_dir = root / V3['FIRST_REL'], root / V3['DETAIL_REL']
    first_path = first_dir / 'manifest.json'
    detail_path = detail_dir / 'manifest.json'
    failed_path = first_dir / 'batch-runs' / (FAILED_ID + '.status.json')
    checkpoint_path, frozen_first_path, frozen_detail_path = V3['checkpoint_paths'](root, 2)
    paths = {
        'batch-runs/interleave-v3.status.json': status_path,
        'national-area-first-pages-20261119/batch-runs/' + FAILED_ID + '.status.json': failed_path,
        'batch-runs/interleave-v3-checkpoints/cycle-0002.json': checkpoint_path,
        'national-area-first-pages-20261119/manifest.json': first_path,
    }
    raw = {name: path.read_bytes() for name, path in paths.items()}
    hashes = {name: digest(data) for name, data in raw.items()}
    for key, name in (('v3Status', 'batch-runs/interleave-v3.status.json'),
                      ('failedStatus', 'national-area-first-pages-20261119/batch-runs/' + FAILED_ID + '.status.json'),
                      ('checkpoint', 'batch-runs/interleave-v3-checkpoints/cycle-0002.json'),
                      ('firstLive', 'national-area-first-pages-20261119/manifest.json')):
        if hashes[name] != CASE[key]:
            raise RuntimeError(f'{key} changed before V4 attestation')
    frozen_first, frozen = read_object(frozen_first_path)
    frozen_detail, _detail_frozen = read_object(frozen_detail_path)
    current_first, live = read_object(first_path)
    current_detail, detail_live = read_object(detail_path)
    if (digest(frozen_first) != CASE['firstFrozen']
            or digest(frozen_detail) != CASE['detailFrozen']
            or current_first != raw['national-area-first-pages-20261119/manifest.json']
            or current_detail != frozen_detail):
        raise RuntimeError('frozen/live V3 manifests differ')
    compare_manifest(frozen, live)
    v3, failed, checkpoint = (json.loads(raw[name]) for name in (
        'batch-runs/interleave-v3.status.json',
        'national-area-first-pages-20261119/batch-runs/' + FAILED_ID + '.status.json',
        'batch-runs/interleave-v3-checkpoints/cycle-0002.json'))
    if (v3.get('recoveryAttestationSha256') != v3_proof_sha
            or v3.get('implementationSha256') != V3['implementation']()
            or checkpoint.get('implementationSha256') != v3['implementationSha256']):
        raise RuntimeError('V3 implementation or recovery proof changed')
    verify_frozen_chain(root, v3, prior)
    seeds, seed_sha = FIRST['load_verified_seeds'](
        root / 'national-area-tree-seeds-20261119.json', root / 'area-tree-20261119')
    ordered = [seed['sbcode'] for seed in seeds['seeds']]
    validate_failed_boundary(v3, failed, checkpoint, ordered)
    observations = FIRST['scan_cache'](first_dir, seeds['seeds'], seed_sha)
    if (seed_sha != CASE['seed'] or len(observations) != CASE['pageCount']
            or set(observations) != set(ordered[:CASE['pageCount']])
            or live.get('completedAreaCodes') != ordered[:CASE['pageCount']]
            or (first_dir / f'area-{FAILED_CODE}/pages/00001.json').exists()
            or (first_dir / 'batch-runs' / (FIRST_SUCCESSOR + '.status.json')).exists()
            or (detail_dir / 'batch-runs' / (DETAIL_SUCCESSOR + '.status.json')).exists()):
        raise RuntimeError('page inventory or unstarted successors differ')
    expected = FIRST['progress_document'](root / 'national-area-tree-seeds-20261119.json',
                                          seed_sha, seeds['seeds'], observations)
    expected.pop('auditedAtUtc')
    current = dict(live)
    current.pop('auditedAtUtc')
    if current != expected:
        raise RuntimeError('first-page manifest differs from verified raw pages')
    queue, completed = V3['_detail_cache'](root, modules, prior)
    if (len(completed) != checkpoint['completedDetailCount']
            or detail_live.get('completedDetailCount') != len(completed)
            or detail_live.get('sourceInventorySha256') != queue['sourceInventorySha256']
            or detail_live.get('sourceFirstPageManifestSha256') != CASE['firstFrozen']):
        raise RuntimeError('detail cache differs from frozen V3 boundary')
    ledger_path = root / 'hourly-request-budget.json'
    ledger_raw, ledger = read_object(ledger_path)
    FIRST['require_hourly_ledger'](root)
    slots = [moment(value) for value in ledger['requestStartedAtUtc']]
    if (digest(ledger_raw) != CASE['ledger'] or len(slots) != 51
            or slots != sorted(set(slots))
            or len([t for t in slots if moment(failed['startedAtUtc']) <= t
                    <= moment(failed['endedAtUtc'])]) != 1
            or slots[-1] < moment(failed['startedAtUtc'])
            or slots[-1] > moment(failed['endedAtUtc'])):
        raise RuntimeError('failed HEAD request slot differs from shared ledger')
    mirror_hashes = {**hashes}
    verify_mirror(mirror, mirror_hashes)
    return {
        'schemaVersion': 1, 'kind': 'mca-firstpage-0013-clock-recovery-v4',
        'createdAtUtc': datetime.now(timezone.utc).isoformat(),
        'v3RecoveryAttestationSha256': v3_proof_sha,
        'sourceSha256': {**hashes, 'frozenFirstManifest': CASE['firstFrozen'],
                         'frozenDetailManifest': CASE['detailFrozen'],
                         'liveDetailManifest': digest(current_detail),
                         'hourlyLedger': digest(ledger_raw),
                         'mirrorSnapshot': CASE['mirror']},
        'seedSha256': seed_sha, 'savedPageCount': len(observations),
        'completedDetailCount': len(completed),
        'failedRunId': FAILED_ID, 'failedCode': FAILED_CODE,
        'failedRequestSlots': 1, 'nextFirstRunId': FIRST_SUCCESSOR,
        'nextDetailRunId': DETAIL_SUCCESSOR,
        'failureClass': 'clock_head_urlerror_reason_unrecorded',
        'nationalComplete': False, 'publishable': False,
    }


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def check(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    root = Path(root).resolve()
    raw, saved = read_object(root / PROOF_REL)
    if raw != canonical(saved):
        raise RuntimeError('V4 proof bytes are not canonical')
    expected = audit(root, mirror=mirror)
    expected['createdAtUtc'] = saved.get('createdAtUtc')
    if saved != expected or moment(saved['createdAtUtc']) > datetime.now(timezone.utc):
        raise RuntimeError('V4 proof or source evidence changed')
    return {'proofSha256': digest(raw), 'proof': saved}


def attest(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None) -> dict:
    root = Path(root).resolve()
    modules = V3['modules']()
    lock = modules['fetcher']['exclusive_run_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        with lock(root):
            RUNTIME['quiet_runtime']((runtime or RUNTIME['RUNTIME']['_windows_observation'])())
            if (root / PROOF_REL).exists():
                raise RuntimeError('V4 proof already exists')
            value = audit(root, mirror=mirror)
            raw = canonical(value)
            V3['exclusive'](root / PROOF_REL, raw)
    return {'phase': 'attested', 'proofSha256': digest(raw), 'publishable': False}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--attest', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = check() if args.check else attest()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
