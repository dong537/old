"""Manual, one-cycle MCA V4 continuation after the attested grey batch.

No scheduler is installed here. --check reads only. --once runs one bounded
serial first-page/detail cycle under stage, tree and site locks; no retry on
HTTP, clock, network, business-code, cache or mirror errors. Old V1-V4 states,
checkpoint files and implementation bytes are never rewritten.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess

PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
MIRROR = (PROJECT.parent / 'newdata/mca-private-raw-20261119').resolve()
HANDOFF = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v4-grey-handoff.py'),
                         run_name='mca_v4_continuation_handoff')
V3 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v3.py'),
                    run_name='mca_v4_continuation_prior')
V4 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v4.py'),
                    run_name='mca_v4_continuation_grey')
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v4_continuation_first_audit')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                     run_name='mca_v4_continuation_detail_audit')
LOCKED = runpy.run_path(str(PROJECT / 'scripts/collect-mca-v4-continuation-locked.py'),
                        run_name='mca_v4_continuation_collector')
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'),
                      run_name='mca_v4_continuation_private_mirror')
WIN = runpy.run_path(str(PROJECT / 'scripts/check-mca-windows-runtime.py'),
                     run_name='mca_v4_continuation_runtime')
STATUS_REL = Path('batch-runs/interleave-v4-continuation.status.json')
CHECKPOINT_DIR = Path('batch-runs/interleave-v4-continuation-checkpoints')
IMPLEMENTATION_FILES = (
    'run-mca-interleave-v4-continuation.py',
    'collect-mca-v4-continuation-locked.py',
    'attest-mca-v4-grey-handoff.py',
    'verify-mca-v4-grey.py',
    'run-mca-interleave-v4.py',
    'run-mca-interleave-v3.py',
    'run-mca-interleave-v2.py',
    'collect-mca-v4-under-controller-lock.py',
    'collect-mca-area-first-pages.py',
    'collect-mca-incremental-details.py',
    'collect-mca-observed-details.py',
    'fetch-mca-detail-expiry-v3.py',
    'fetch-mca-institutions.py',
    'build-mca-area-seeds.py',
    'mca_clock_v2.py',
    'mca-interleave-state.py',
    'sync-mca-newdata.py',
    'check-mca-windows-runtime.py',
    'mca-collection-health.py',
)
TASK_NAMES = (
    'Eldercare-MCA-FirstPages-Handoff',
    'Eldercare-MCA-Interleave-V2-20261119',
    'Eldercare-MCA-Interleave-V3-20261119',
    'Eldercare-MCA-Observed-Stage-Handoff-20261119',
    'Eldercare-MCA-Roots-20261119',
    'Eldercare-MCA-Stage-Handoff-20261119',
    'Eldercare-MCA-Tree-20261119',
    'Eldercare-MCA-Tree-Auto-20261119',
)
STOP_FILES = (
    'batch-runs/stage-handoff.stop', 'batch-runs/interleave-v2.stop',
    'batch-runs/interleave-v3.stop', 'batch-runs/interleave-v4.stop',
    'batch-runs/interleave-v4-continuation.stop',
    'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop',
)


class Permit:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.active = False
        self.stage = None


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read(path: Path) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: JSON object required')
    return raw, value


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def exclusive(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())


def save_status(root: Path, state: dict, *, first=False) -> bytes:
    target = root / STATUS_REL
    raw = canonical(state)
    if first:
        exclusive(target, raw)
    else:
        temporary = target.with_name(target.name + '.tmp')
        exclusive(temporary, raw)
        os.replace(temporary, target)
    return raw


def implementation() -> dict[str, str]:
    return {name: sha((PROJECT / 'scripts' / name).read_bytes())
            for name in IMPLEMENTATION_FILES}


def cycle_paths(root: Path, number: int) -> dict[str, Path]:
    if type(number) is not int or not 1 <= number < 9990:
        raise RuntimeError('continuation cycle number invalid')
    base = Path(root) / CHECKPOINT_DIR / f'cycle-{number:04d}'
    return {
        'checkpoint': base.with_suffix('.json'),
        'firstManifest': base.with_name(base.name + '.first-manifest.json'),
        'detailManifest': base.with_name(base.name + '.detail-manifest.json'),
        'ledgerBefore': base.with_name(base.name + '.ledger-before.json'),
        'ledgerFirst': base.with_name(base.name + '.ledger-first.json'),
        'ledgerFinal': base.with_name(base.name + '.ledger-final.json'),
        'waitingStatus': base.with_name(base.name + '.waiting-status.json'),
        'mirrorReceipt': base.with_name(base.name + '.mirror-receipt.json'),
    }


def run_ids(number: int) -> tuple[str, str]:
    if type(number) is not int or not 1 <= number < 9990:
        raise RuntimeError('continuation cycle number invalid')
    return (f'firstpage-20261119-auto-{number + 14:04d}',
            f'inc-20261119-{number + 8:04d}')


def capacity_plan(slots: list[datetime], now: datetime, *, pending: int,
                  max_areas: int, max_ids: int) -> dict | None:
    if (type(pending) is not int or not 0 <= pending <= 3289
            or type(max_areas) is not int or not 1 <= max_areas <= 20
            or type(max_ids) is not int or not 1 <= max_ids <= 12
            or now.tzinfo is None or slots != sorted(set(slots))):
        raise ValueError('invalid bounded continuation capacity plan')
    if pending == 0:
        return None
    first_areas = min(max_areas, pending)
    first_cap = min(20, first_areas + 1)  # one HEAD, then at most one POST/area
    detail_cap = min(30, max(6, 5 * max_ids + 1))
    recent = sum(item > now - timedelta(hours=1) for item in slots)
    available = 60 - recent
    if available < first_cap + detail_cap:
        return None
    return {'firstAreaCap': first_areas, 'firstRequestCap': first_cap,
            'detailIdCap': max_ids, 'detailRequestCap': detail_cap,
            'available': available}


def validate_first_progress(status: dict, before: list[str], after: list[str],
                            seeds: list[str], *, run_id: str, seed_sha: str,
                            max_areas: int, max_requests: int) -> str:
    if (len(seeds) != len(set(seeds)) or before != seeds[:len(before)]
            or after != seeds[:len(after)] or len(after) <= len(before)
            or len(after) - len(before) > max_areas):
        raise RuntimeError('first-page source prefix changed')
    added = len(after) - len(before)
    attempted = status.get('attemptedAreas')
    if (type(attempted) is not int or attempted not in (added, added + 1)
            or attempted > max_areas or len(before) + attempted > len(seeds)
            or (attempted == added + 1 and
                status.get('requestBudgetReached') is not True)):
        raise RuntimeError('first-page attempted area is not a clean capacity yield')
    if (status.get('runId') != run_id or status.get('phase') != 'finished'
            or status.get('error') is not None or status.get('rateLimited') is not False
            or status.get('sourceSeedSha256') != seed_sha
            or status.get('seedCount') != len(seeds)
            or status.get('reusedCache') != len(before)
            or status.get('newlySaved') != added
            or status.get('pendingAreas') != len(seeds) - len(after)
            or status.get('lastAreaCode') != seeds[len(before) + attempted - 1]
            or type(status.get('requestsThisRun')) is not int
            or not added <= status['requestsThisRun'] <= max_requests):
        raise RuntimeError('first-page child status differs from new raw prefix')
    if len(after) == len(seeds):
        if status.get('exitCode') != 0 or status.get('pendingAreas') != 0:
            raise RuntimeError('first-page terminal exit/status mismatch')
        return 'complete'
    if status.get('exitCode') == 0:
        raise RuntimeError('first-page terminal exit before all seed areas')
    if status.get('exitCode') != 1:
        raise RuntimeError('first-page partial exit invalid')
    return 'partial'


def confirm_mirror(snapshot: dict, required: dict[str, str]) -> None:
    if (not isinstance(snapshot, dict)
            or snapshot.get('sourceInventoryStable') is not True
            or snapshot.get('publishable') is not False
            or snapshot.get('rawBodyCounts', {}).get('rawBodiesInvalid') != 0
            or not isinstance(snapshot.get('files'), list)):
        raise RuntimeError('private mirror inventory invalid')
    files = snapshot['files']
    indexed = {item['sourceRelativePath']: item['sha256'] for item in files}
    if len(indexed) != len(files) or any(indexed.get(key) != value
                                        for key, value in required.items()):
        raise RuntimeError('private mirror missing waiting state or source bytes')


def require_mirror_pointer(mirror: Path, snapshot_sha: str) -> None:
    _, pointer = read(mirror / 'latest.json')
    if pointer != {'schemaVersion': 1, 'snapshotSha256': snapshot_sha}:
        raise RuntimeError('private mirror latest pointer differs from reviewed snapshot')


def ledger(root: Path) -> tuple[bytes, list[datetime]]:
    FIRST['require_hourly_ledger'](root)
    raw, value = read(root / 'hourly-request-budget.json')
    slots = [V4['ATTEST']['moment'](item)
             for item in value['requestStartedAtUtc']]
    if slots != sorted(set(slots)) or len(slots) > 60:
        raise RuntimeError('shared request ledger invalid')
    return raw, slots


def runtime_observation() -> dict:
    """Read all eight legacy task states and MCA process inventory."""
    old = WIN['_windows_observation']()
    if not isinstance(old, dict) or not isinstance(old.get('processes'), list):
        raise RuntimeError('MCA process observation unavailable')
    names = ','.join("'" + item + "'" for item in TASK_NAMES)
    script = (f'$names=@({names}); '
              '$rows=@(foreach($name in $names){'
              '$t=Get-ScheduledTask -TaskName $name -ErrorAction Stop;'
              '[pscustomobject]@{name=$name;state=[string]$t.State}});'
              '$rows|ConvertTo-Json -Compress')
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive',
                             '-Command', script], capture_output=True, text=True,
                            timeout=30, check=False)
    if result.returncode != 0:
        raise RuntimeError('MCA scheduled task observation failed')
    rows = json.loads(result.stdout)
    if not isinstance(rows, list):
        raise RuntimeError('MCA task observation incomplete')
    return {'tasks': {row['name']: row['state'] for row in rows},
            'processes': old['processes']}


def quiet_runtime(observation: dict) -> None:
    if (not isinstance(observation, dict)
            or not isinstance(observation.get('tasks'), dict)
            or set(observation['tasks']) != set(TASK_NAMES)
            or any(value != 'Disabled' for value in observation['tasks'].values())
            or observation.get('processes') != []):
        raise RuntimeError('all eight MCA tasks must be disabled and collectors idle')


def require_stop_and_cooldown(root: Path) -> None:
    if any((root / name).exists() for name in STOP_FILES):
        raise RuntimeError('MCA stop file present')
    FIRST['FETCHER']['enforce_site_cooldown'](root)


def snapshot_source(root: Path, mirror: Path, snapshot_sha: str,
                    required: dict[str, str], *, complete: bool = False) -> dict:
    raw, snapshot = read(mirror / 'snapshots' / (snapshot_sha + '.json'))
    if sha(raw) != snapshot_sha or snapshot.get('sourceRoot') != str(root):
        raise RuntimeError('private mirror snapshot bytes or source root changed')
    confirm_mirror(snapshot, required)
    indexed = {item['sourceRelativePath']: item for item in snapshot['files']}
    if complete:
        if (snapshot.get('fileCount') != len(indexed)
                or set(indexed) != {path.as_posix()
                                    for path in SYNC['inventory'](root)}):
            raise RuntimeError('private mirror source inventory incomplete')
        for name, item in indexed.items():
            relative = Path(name)
            digest = item.get('sha256')
            object_name = item.get('objectRelativePath')
            if (relative.is_absolute() or '..' in relative.parts
                    or not isinstance(digest, str) or len(digest) != 64
                    or not isinstance(object_name, str)
                    or object_name !=
                    f'objects/{digest[:2]}/{digest}{relative.suffix.lower()}'):
                raise RuntimeError('private mirror source or object path invalid')
            object_path = mirror / object_name
            if object_path.is_symlink():
                raise RuntimeError('private mirror object link invalid')
            object_raw = object_path.read_bytes()
            if (sha(object_raw) != digest or len(object_raw) != item.get('bytes')
                    or (root / relative).read_bytes() != object_raw):
                raise RuntimeError(f'private mirror original changed: {name}')
    for name, expected in required.items():
        item = indexed[name]
        relative = Path(item.get('objectRelativePath', ''))
        if (relative.is_absolute() or '..' in relative.parts
                or relative.as_posix() != f'objects/{expected[:2]}/{expected}.json'
                or sha((mirror / relative).read_bytes()) != expected):
            raise RuntimeError('private mirror object does not match source bytes')
    return snapshot


def source_audit(root: Path) -> tuple[dict, dict, str, list[str]]:
    seeds, seed_sha = FIRST['load_verified_seeds'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119')
    if seed_sha != 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094':
        raise RuntimeError('reviewed official area seed changed')
    observations = FIRST['scan_cache'](root / V3['FIRST_REL'],
                                       seeds['seeds'], seed_sha)
    expected = FIRST['progress_document'](
        root / 'national-area-tree-seeds-20261119.json',
        seed_sha, seeds['seeds'], observations)
    actual_raw, actual = read(root / V3['FIRST_REL'] / 'manifest.json')
    expected.pop('auditedAtUtc')
    actual = dict(actual)
    actual.pop('auditedAtUtc', None)
    if actual != expected or not 0 <= len(observations) <= len(seeds['seeds']):
        raise RuntimeError('continuation first-page manifest differs from raw cache')
    ordered = [seed['sbcode'] for seed in seeds['seeds']]
    if set(observations) != set(ordered[:len(observations)]):
        raise RuntimeError('first-page cache no longer follows official seed prefix')
    return seeds, observations, seed_sha, ordered


def verify_grey_originals(root: Path, mirror: Path, snapshot_sha: str) -> None:
    """Bind every pre-continuation source byte, not just grey-batch deltas."""
    _, frozen = HANDOFF['snapshot_inventory'](
        mirror, snapshot_sha, expected_count=1035)
    mutable = HANDOFF['MUTABLE']
    for name, expected in frozen.items():
        if name in mutable:
            continue
        if sha((root / name).read_bytes()) != expected:
            raise RuntimeError(f'grey historical source changed: {name}')


def source_hashes(root: Path) -> dict[str, str]:
    """Inventory raw list/detail originals, including unfinished endpoints."""
    categories = {'institutionListPage', 'institutionDetailPair',
                  'detailEndpointCheckpoint', 'detailSourceBinding'}
    return {relative.as_posix(): sha((root / relative).read_bytes())
            for relative in SYNC['inventory'](root)
            if SYNC['category'](relative) in categories}


def detail_audit(root: Path, modules: dict, *, run_id: str | None = None,
                 previous: int | None = None, max_ids: int = 1,
                 max_requests: int = 6,
                 allow_zero_when_complete: bool = False) -> tuple[dict, set[str], dict | None]:
    proof, _ = V3['verify_migration'](root, modules)
    queue, completed = V3['_detail_cache'](root, modules, proof)
    audited = None
    if run_id is not None:
        audited = V3['audit_detail_batch'](
            root, modules, run_id, previous_completed=previous,
            max_ids=max_ids, max_requests=max_requests)
        zero_complete = (allow_zero_when_complete
                         and audited.get('newlySavedDetails') == 0
                         and len(completed) == queue['uniqueIdCount']
                         and audited.get('requestsThisRun') == 0
                         and audited.get('exitCode') == 0)
        if ((audited.get('newlySavedDetails', 0) < 1 and not zero_complete)
                or audited.get('completedDetailCount') != len(completed)
                or audited.get('rateLimited') is not False):
            raise RuntimeError('new dual-endpoint detail is missing or invalid')
    return queue, completed, audited


def added_source_hashes(root: Path, before: dict[str, str],
                        added_codes: list[str], known_ids: set[str]) -> dict[str, str]:
    after = source_hashes(root)
    if any(after.get(name) != digest for name, digest in before.items()):
        raise RuntimeError('historical raw source changed during continuation')
    added = {name: digest for name, digest in after.items() if name not in before}
    expected_pages = {f'national-area-first-pages-20261119/'
                      f'area-{code}/pages/00001.json' for code in added_codes}
    new_pages = {name for name in added
                 if name.startswith('national-area-first-pages-20261119/')}
    if new_pages != expected_pages or not expected_pages:
        raise RuntimeError('new first-page source inventory differs from batch')
    for name in added.keys() - expected_pages:
        parts = Path(name).parts
        if (not parts or parts[0] != 'national-incremental-details-20261119'
                or not ((len(parts) == 3 and parts[1] in ('sources', 'details')
                         and parts[2].endswith('.json')
                         and parts[2][:-5] in known_ids)
                        or (len(parts) == 4 and parts[1] == 'detail-checkpoints'
                            and parts[2] in known_ids
                            and parts[3] in ('orgBaseDetail.json',
                                             'yangLaoOrgDetail.json')))):
            raise RuntimeError(f'new detail source inventory invalid: {name}')
    return dict(sorted(added.items()))


def validate_cycle_boundary(cp: dict, first: dict, waiting: dict, *,
                            ledger_before: str, expected_prior_ledger: str,
                            is_last: bool) -> None:
    if ledger_before != expected_prior_ledger:
        raise RuntimeError('continuation cross-cycle ledger chain broken')
    complete = cp.get('firstOutcome') == 'complete'
    if complete:
        if (cp.get('savedPageCount') != 3289 or first.get('exitCode') != 0
                or first.get('pendingAreas') != 0 or not is_last
                or waiting.get('phase') != 'first_pages_complete'):
            raise RuntimeError('continuation terminal first-page proof invalid')
    elif (cp.get('firstOutcome') != 'partial'
          or cp.get('savedPageCount', 3289) >= 3289
          or first.get('exitCode') != 1
          or type(first.get('pendingAreas')) is not int
          or first['pendingAreas'] <= 0
          or waiting.get('phase') != 'waiting'):
        raise RuntimeError('continuation terminal/partial first-page proof invalid')


def verify_cycle_history(root: Path, handoff: dict, state: dict,
                         *, mirror: Path = MIRROR) -> dict:
    """Use immutable per-cycle snapshots, never the old V3 live-manifest rule."""
    count = state.get('completedCycles')
    if (type(count) is not int or not 1 <= count < 9990
            or state.get('implementationSha256') != implementation()
            or state.get('handoffProofSha256') != handoff['proofSha256']
            or state.get('phase') not in ('waiting', 'first_pages_complete')
            or state.get('nationalComplete') is not False
            or state.get('snapshotVerified') is not False
            or state.get('publishable') is not False):
        raise RuntimeError('continuation waiting state invalid')
    previous_sha = handoff['proof']['greyCheckpointSha256']
    previous_pages = handoff['proof']['savedPageCount']
    previous_details = handoff['proof']['completedDetailCount']
    previous_ledger = handoff['proof']['ledgerSha256']
    last = None
    for number in range(1, count + 1):
        paths = cycle_paths(root, number)
        cp_raw, cp = read(paths['checkpoint'])
        first_id, detail_id = run_ids(number)
        hashes = cp.get('fileSha256')
        if (cp_raw != canonical(cp)
                or cp.get('schemaVersion') != 1
                or cp.get('kind') != 'mca-v4-continuation-cycle'
                or cp.get('cycleNumber') != number
                or cp.get('priorCheckpointSha256') != previous_sha
                or cp.get('handoffProofSha256') != handoff['proofSha256']
                or cp.get('implementationSha256') != state['implementationSha256']
                or cp.get('firstRunId') != first_id
                or cp.get('detailRunId') != detail_id
                or type(cp.get('savedPageCount')) is not int
                or not previous_pages < cp['savedPageCount'] <= 3289
                or type(cp.get('completedDetailCount')) is not int
                or not previous_details <= cp['completedDetailCount']
                or cp.get('nationalComplete') is not False
                or cp.get('publishable') is not False
                or not isinstance(hashes, dict)
                or set(hashes) != {'firstManifest', 'detailManifest',
                                   'ledgerBefore', 'ledgerFirst', 'ledgerFinal',
                                   'firstStatus', 'detailStatus'}):
            raise RuntimeError(f'continuation cycle {number} checkpoint invalid')
        files = {key: paths[key].read_bytes() for key in
                 ('firstManifest', 'detailManifest', 'ledgerBefore',
                  'ledgerFirst', 'ledgerFinal')}
        first_path = (root / V3['FIRST_REL'] / 'batch-runs' /
                      (first_id + '.status.json'))
        detail_path = (root / V3['DETAIL_REL'] / 'batch-runs' /
                       (detail_id + '.status.json'))
        files['firstStatus'], files['detailStatus'] = (
            first_path.read_bytes(), detail_path.read_bytes())
        if any(sha(raw) != hashes[key] for key, raw in files.items()):
            raise RuntimeError(f'continuation cycle {number} frozen file changed')
        first, detail = json.loads(files['firstStatus']), json.loads(files['detailStatus'])
        if (first.get('runId') != first_id or first.get('phase') != 'finished'
                or first.get('exitCode') not in (0, 1)
                or first.get('error') is not None
                or first.get('rateLimited') is not False
                or first.get('newlySaved') != cp['savedPageCount'] - previous_pages
                or detail.get('runId') != detail_id
                or detail.get('phase') != 'finished'
                or detail.get('exitCode') not in (0, 1)
                or detail.get('error') is not None
                or detail.get('rateLimited') is not False
                or detail.get('newlySavedDetails')
                != cp['completedDetailCount'] - previous_details):
            raise RuntimeError(f'continuation cycle {number} child status changed')
        V4['ledger_delta'](
            [V4['ATTEST']['moment'](x) for x in
             json.loads(files['ledgerBefore'])['requestStartedAtUtc']],
            [V4['ATTEST']['moment'](x) for x in
             json.loads(files['ledgerFirst'])['requestStartedAtUtc']],
            first, cap=cp['firstRequestCap'])
        V4['ledger_delta'](
            [V4['ATTEST']['moment'](x) for x in
             json.loads(files['ledgerFirst'])['requestStartedAtUtc']],
            [V4['ATTEST']['moment'](x) for x in
             json.loads(files['ledgerFinal'])['requestStartedAtUtc']],
            detail, cap=cp['detailRequestCap'])
        source_hashes = cp.get('addedSourceSha256')
        if (not isinstance(source_hashes, dict) or not source_hashes
                or any(sha((root / name).read_bytes()) != expected
                       for name, expected in source_hashes.items())):
            raise RuntimeError(f'continuation cycle {number} raw sources changed')
        waiting_raw = paths['waitingStatus'].read_bytes()
        receipt_raw, receipt = read(paths['mirrorReceipt'])
        waiting = json.loads(waiting_raw)
        validate_cycle_boundary(
            cp, first, waiting, ledger_before=hashes['ledgerBefore'],
            expected_prior_ledger=previous_ledger, is_last=number == count)
        if (receipt_raw != canonical(receipt)
                or receipt.get('schemaVersion') != 1
                or receipt.get('kind') != 'mca-v4-continuation-mirror-receipt'
                or receipt.get('publishable') is not False
                or receipt.get('cycleNumber') != number
                or receipt.get('checkpointSha256') != sha(cp_raw)
                or receipt.get('waitingStatusSha256') != sha(waiting_raw)
                or waiting.get('phase') not in ('waiting', 'first_pages_complete')
                or waiting.get('completedCycles') != number
                or waiting.get('checkpointSha256') != sha(cp_raw)
                or waiting.get('mirrorReceiptName') != paths['mirrorReceipt'].name
                or waiting.get('nationalComplete') is not False
                or waiting.get('snapshotVerified') is not False
                or waiting.get('publishable') is not False):
            raise RuntimeError(f'continuation cycle {number} mirror receipt invalid')
        required = {
            STATUS_REL.as_posix(): sha(waiting_raw),
            (V3['FIRST_REL'] / 'manifest.json').as_posix(): hashes['firstManifest'],
            (V3['DETAIL_REL'] / 'manifest.json').as_posix(): hashes['detailManifest'],
            'hourly-request-budget.json': hashes['ledgerFinal'],
            paths['checkpoint'].relative_to(root).as_posix(): sha(cp_raw),
            paths['waitingStatus'].relative_to(root).as_posix(): sha(waiting_raw),
            first_path.relative_to(root).as_posix(): hashes['firstStatus'],
            detail_path.relative_to(root).as_posix(): hashes['detailStatus'],
            **{paths[key].relative_to(root).as_posix(): hashes[key]
               for key in ('firstManifest', 'detailManifest', 'ledgerBefore',
                           'ledgerFirst', 'ledgerFinal')},
            **source_hashes,
        }
        snapshot_source(root, mirror, receipt['mirrorSnapshotSha256'], required)
        previous_sha = sha(cp_raw)
        previous_pages = cp['savedPageCount']
        previous_details = cp['completedDetailCount']
        previous_ledger = hashes['ledgerFinal']
        last = (paths, files, waiting_raw)
    assert last is not None
    paths, files, waiting_raw = last
    if (state.get('checkpointName') != paths['checkpoint'].name
            or state.get('checkpointSha256') != previous_sha
            or state.get('mirrorReceiptName') != paths['mirrorReceipt'].name
            or (root / STATUS_REL).read_bytes() != waiting_raw
            or (root / V3['FIRST_REL'] / 'manifest.json').read_bytes()
            != files['firstManifest']
            or (root / V3['DETAIL_REL'] / 'manifest.json').read_bytes()
            != files['detailManifest']
            or (root / 'hourly-request-budget.json').read_bytes()
            != files['ledgerFinal']):
        raise RuntimeError('continuation live pointer differs from last checkpoint')
    return {'checkpointSha256': previous_sha,
            'savedPageCount': previous_pages,
            'completedDetailCount': previous_details,
            'completedCycles': count,
            'mirrorSnapshotSha256': receipt['mirrorSnapshotSha256']}


def check(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None,
          max_areas: int = 1, max_ids: int = 1) -> dict:
    """Read-only admission report; --once recomputes it inside all three locks."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT or mirror != MIRROR:
        raise RuntimeError('continuation source or private mirror root differs')
    quiet_runtime((runtime or runtime_observation)())
    require_stop_and_cooldown(root)
    handoff = HANDOFF['check'](root, mirror=mirror)
    proof = handoff['proof']
    verify_grey_originals(root, mirror, proof['mirrorSnapshotSha256'])
    if (proof.get('kind') != 'mca-v4-grey-continuation-handoff'
            or proof.get('savedPageCount') != 159
            or proof.get('completedDetailCount') != 41
            or proof.get('nextFirstRunId') != run_ids(1)[0]
            or proof.get('nextDetailRunId') != run_ids(1)[1]
            or proof.get('publishable') is not False):
        raise RuntimeError('reviewed grey handoff proof differs')
    status_path = root / STATUS_REL
    if status_path.exists():
        _raw, state = read(status_path)
        if state.get('phase') in ('blocked', 'running_first',
                                  'running_detail', 'verifying'):
            raise RuntimeError('continuation is blocked or has an unfinished cycle')
        previous = verify_cycle_history(root, handoff, state, mirror=mirror)
        require_mirror_pointer(mirror, previous['mirrorSnapshotSha256'])
        if state['phase'] == 'first_pages_complete':
            return {'phase': 'first_pages_complete', **previous,
                    'requestsSent': 0, 'publishable': False}
        number = previous['completedCycles'] + 1
    else:
        previous = {'checkpointSha256': proof['greyCheckpointSha256'],
                    'savedPageCount': proof['savedPageCount'],
                    'completedDetailCount': proof['completedDetailCount'],
                    'completedCycles': 0}
        number = 1
        if (sha((root / V3['FIRST_REL'] / 'manifest.json').read_bytes())
                != proof['firstManifestSha256']
                or sha((root / V3['DETAIL_REL'] / 'manifest.json').read_bytes())
                != proof['detailManifestSha256']
                or sha((root / 'hourly-request-budget.json').read_bytes())
                != proof['ledgerSha256']):
            raise RuntimeError('live grey source changed before first continuation')
        require_mirror_pointer(mirror, proof['mirrorSnapshotSha256'])
    paths = cycle_paths(root, number)
    first_id, detail_id = run_ids(number)
    if (any(path.exists() for path in paths.values())
            or (root / V3['FIRST_REL'] / 'batch-runs' /
                (first_id + '.status.json')).exists()
            or (root / V3['DETAIL_REL'] / 'batch-runs' /
                (detail_id + '.status.json')).exists()):
        raise RuntimeError('continuation successor ID or checkpoint already exists')
    _seeds, observations, _seed_sha, ordered = source_audit(root)
    if len(observations) != previous['savedPageCount']:
        raise RuntimeError('first-page cache differs from last frozen checkpoint')
    modules = V3['modules']()
    queue, completed, _audited = detail_audit(root, modules)
    if len(completed) != previous['completedDetailCount']:
        raise RuntimeError('incremental detail cache differs from last checkpoint')
    ledger_raw, slots = ledger(root)
    if number == 1 and sha(ledger_raw) != proof['ledgerSha256']:
        raise RuntimeError('shared ledger differs from grey handoff')
    pending = len(ordered) - len(observations)
    if pending == 0:
        raise RuntimeError('all first pages already observed; use terminal proof')
    plan = capacity_plan(slots, datetime.now(timezone.utc), pending=pending,
                         max_areas=max_areas, max_ids=max_ids)
    if plan is None:
        return {'phase': 'waiting_capacity', 'cycle': number,
                'savedPageCount': len(observations),
                'completedDetailCount': len(completed),
                'requestsSent': 0, 'publishable': False}
    return {'phase': 'ready', 'cycle': number,
            'handoffProofSha256': handoff['proofSha256'],
            'priorCheckpointSha256': previous['checkpointSha256'],
            'priorSavedPageCount': len(observations),
            'priorCompletedDetailCount': len(completed),
            'firstRunId': first_id, 'detailRunId': detail_id,
            'seedSha256': _seed_sha, **plan,
            'requestsSent': 0, 'publishable': False}


def freeze_cycle(root: Path, ready: dict, first: dict, detail: dict,
                 first_manifest: bytes, detail_manifest: bytes,
                 ledger_before: bytes, ledger_first: bytes,
                 ledger_final: bytes, added_sources: dict[str, str],
                 *, completed_detail_count: int, first_outcome: str,
                 implementation_sha: dict[str, str]) -> tuple[dict, str]:
    number = ready['cycle']
    paths = cycle_paths(root, number)
    first_path = (root / V3['FIRST_REL'] / 'batch-runs' /
                  (ready['firstRunId'] + '.status.json'))
    detail_path = (root / V3['DETAIL_REL'] / 'batch-runs' /
                   (ready['detailRunId'] + '.status.json'))
    files = {
        'firstStatus': first_path.read_bytes(),
        'detailStatus': detail_path.read_bytes(),
        'firstManifest': first_manifest,
        'detailManifest': detail_manifest,
        'ledgerBefore': ledger_before,
        'ledgerFirst': ledger_first,
        'ledgerFinal': ledger_final,
    }
    if (json.loads(files['firstStatus']) != first
            or json.loads(files['detailStatus']) != detail):
        raise RuntimeError('child status changed before continuation freeze')
    payload = {
        'schemaVersion': 1, 'kind': 'mca-v4-continuation-cycle',
        'cycleNumber': number,
        'priorCheckpointSha256': ready['priorCheckpointSha256'],
        'handoffProofSha256': ready['handoffProofSha256'],
        'implementationSha256': implementation_sha,
        'firstRunId': ready['firstRunId'],
        'detailRunId': ready['detailRunId'],
        'firstRequestCap': ready['firstRequestCap'],
        'detailRequestCap': ready['detailRequestCap'],
        'firstOutcome': first_outcome,
        'savedPageCount': ready['priorSavedPageCount'] + first['newlySaved'],
        'completedDetailCount': completed_detail_count,
        'newListPages': first['newlySaved'],
        'newCompleteDetails': detail['newlySavedDetails'],
        'fileSha256': {key: sha(raw) for key, raw in files.items()},
        'addedSourceSha256': dict(sorted(added_sources.items())),
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }
    if (not added_sources or payload['newListPages'] < 1
            or payload['newCompleteDetails'] < 0):
        raise RuntimeError('empty continuation cycle cannot be frozen')
    for key in ('firstManifest', 'detailManifest', 'ledgerBefore',
                'ledgerFirst', 'ledgerFinal'):
        exclusive(paths[key], files[key])
    if any(paths[key].read_bytes() != files[key] for key in
           ('firstManifest', 'detailManifest', 'ledgerBefore',
            'ledgerFirst', 'ledgerFinal')):
        raise RuntimeError('continuation manifest or ledger changed while freezing')
    cp_raw = canonical(payload)
    exclusive(paths['checkpoint'], cp_raw)
    return payload, sha(cp_raw)


def mirror_required(root: Path, ready: dict, checkpoint: dict,
                    checkpoint_sha: str, waiting_status_sha: str) -> dict[str, str]:
    paths = cycle_paths(root, ready['cycle'])
    file_hashes = checkpoint['fileSha256']
    first_path = (root / V3['FIRST_REL'] / 'batch-runs' /
                  (ready['firstRunId'] + '.status.json'))
    detail_path = (root / V3['DETAIL_REL'] / 'batch-runs' /
                   (ready['detailRunId'] + '.status.json'))
    return {
        STATUS_REL.as_posix(): waiting_status_sha,
        (V3['FIRST_REL'] / 'manifest.json').as_posix(): file_hashes['firstManifest'],
        (V3['DETAIL_REL'] / 'manifest.json').as_posix(): file_hashes['detailManifest'],
        'hourly-request-budget.json': file_hashes['ledgerFinal'],
        paths['waitingStatus'].relative_to(root).as_posix(): waiting_status_sha,
        paths['checkpoint'].relative_to(root).as_posix(): checkpoint_sha,
        first_path.relative_to(root).as_posix(): file_hashes['firstStatus'],
        detail_path.relative_to(root).as_posix(): file_hashes['detailStatus'],
        **{paths[key].relative_to(root).as_posix(): file_hashes[key]
           for key in ('firstManifest', 'detailManifest',
                       'ledgerBefore', 'ledgerFirst', 'ledgerFinal')},
        **checkpoint['addedSourceSha256'],
    }


def default_mirror_sync(root: Path, mirror: Path) -> str:
    result = SYNC['sync'](root, mirror)
    snapshot_sha = result.get('snapshotSha256')
    pointer = json.loads((mirror / 'latest.json').read_bytes())
    if (not isinstance(snapshot_sha, str) or len(snapshot_sha) != 64
            or pointer != {'schemaVersion': 1, 'snapshotSha256': snapshot_sha}):
        raise RuntimeError('private mirror pointer differs after sync')
    return snapshot_sha


def run_once(root: Path = ROOT, *, mirror: Path = MIRROR, runtime=None,
             max_areas: int = 1, max_ids: int = 1,
             first_runner=None, detail_runner=None, mirror_sync=None) -> dict:
    """Run at most one cycle; all request and commit work holds three locks."""
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    if root != ROOT or mirror != MIRROR:
        raise RuntimeError('continuation source or mirror root differs')
    modules = V3['modules']()
    lock = modules['fetcher']['exclusive_run_lock']
    tree_lock = modules['tree']['controller_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with lock(root):
                ready = check(root, mirror=mirror, runtime=runtime,
                              max_areas=max_areas, max_ids=max_ids)
                if ready['phase'] != 'ready':
                    return ready
                prior_status = (read(root / STATUS_REL)[1]
                                if (root / STATUS_REL).exists() else None)
                if (prior_status is not None and
                        (prior_status.get('phase') != 'waiting'
                         or prior_status.get('completedCycles') != ready['cycle'] - 1)):
                    raise RuntimeError('continuation prior cycle is not waiting')
                seeds, before, seed_sha, ordered = source_audit(root)
                queue_before, completed_before, _ = detail_audit(root, modules)
                originals_before = source_hashes(root)
                if (len(before) != ready['priorSavedPageCount']
                        or len(completed_before) != ready['priorCompletedDetailCount']
                        or seed_sha != ready['seedSha256']):
                    raise RuntimeError('continuation source moved under site lock')
                before_raw, before_slots = ledger(root)
                current_plan = capacity_plan(
                    before_slots, datetime.now(timezone.utc),
                    pending=len(ordered) - len(before),
                    max_areas=max_areas, max_ids=max_ids)
                if (current_plan is None or
                        any(ready[key] != current_plan[key] for key in
                            ('firstAreaCap', 'firstRequestCap',
                             'detailIdCap', 'detailRequestCap'))):
                    return {'phase': 'waiting_capacity', 'cycle': ready['cycle'],
                            'requestsSent': 0, 'publishable': False}
                if implementation() != (prior_status['implementationSha256']
                                        if prior_status else implementation()):
                    raise RuntimeError('continuation implementation changed')
                active = {
                    'schemaVersion': 1, 'kind': 'mca-v4-continuation',
                    'phase': 'running_first', 'stage': 'first-page-controller',
                    'startedAtUtc': now_utc(), 'endedAtUtc': None,
                    'handoffProofSha256': ready['handoffProofSha256'],
                    'implementationSha256': implementation(),
                    'completedCycles': ready['cycle'] - 1,
                    'checkpointName': prior_status['checkpointName'] if prior_status else None,
                    'checkpointSha256': ready['priorCheckpointSha256'],
                    'activeFirstPageRunId': ready['firstRunId'],
                    'activeDetailRunId': None,
                    'ledgerBeforeSha256': sha(before_raw),
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False,
                }
                save_status(root, active, first=prior_status is None)
                permit = Permit(root)
                permit.active = True
                try:
                    permit.stage = 'first-page-controller'
                    if active['implementationSha256'] != implementation():
                        raise RuntimeError('implementation changed before first request')
                    first = (first_runner or LOCKED['first_page'])(
                        root, ready['firstRunId'], permit=permit,
                        max_areas=ready['firstAreaCap'],
                        max_requests=ready['firstRequestCap'])
                    if (first.get('exitCode') not in (0, 1)
                            or first.get('error') is not None
                            or first.get('rateLimited') is not False):
                        raise RuntimeError('continuation first-page child failed; detail not sent')
                    _seeds, after, after_seed, _ordered = source_audit(root)
                    if (after_seed != seed_sha
                            or any(after.get(code) != record for code, record in before.items())):
                        raise RuntimeError('previous first-page originals changed')
                    first_raw, persisted_first = read(
                        root / V3['FIRST_REL'] / 'batch-runs' /
                        (ready['firstRunId'] + '.status.json'))
                    if persisted_first != first:
                        raise RuntimeError('first-page status bytes changed after child')
                    first_outcome = validate_first_progress(
                        first, ordered[:len(before)], ordered[:len(after)], ordered,
                        run_id=ready['firstRunId'], seed_sha=seed_sha,
                        max_areas=ready['firstAreaCap'],
                        max_requests=ready['firstRequestCap'])
                    first_manifest = (root / V3['FIRST_REL'] / 'manifest.json').read_bytes()
                    first_ledger, first_slots = ledger(root)
                    V4['ledger_delta'](before_slots, first_slots, first,
                                       cap=ready['firstRequestCap'])
                    quiet_runtime((runtime or runtime_observation)())
                    require_stop_and_cooldown(root)
                    available = 60 - sum(item > datetime.now(timezone.utc)
                                         - timedelta(hours=1) for item in first_slots)
                    if available < ready['detailRequestCap']:
                        raise RuntimeError('detail request budget changed after first-page batch')
                    queue_now, completed_now, _ = detail_audit(root, modules)
                    if len(completed_now) != len(completed_before):
                        raise RuntimeError('incremental detail cache changed during first stage')
                    active.update(phase='running_detail',
                                  stage='incremental-detail-controller',
                                  activeDetailRunId=ready['detailRunId'],
                                  firstStatusSha256=sha(first_raw),
                                  firstManifestSha256=sha(first_manifest),
                                  ledgerAfterFirstSha256=sha(first_ledger))
                    save_status(root, active)
                    permit.stage = 'incremental-detail-controller'
                    if active['implementationSha256'] != implementation():
                        raise RuntimeError('implementation changed before detail request')
                    detail = (detail_runner or LOCKED['detail'])(
                        root, ready['detailRunId'], permit=permit,
                        max_ids=ready['detailIdCap'],
                        max_requests=ready['detailRequestCap'])
                    if (detail.get('exitCode') not in (0, 1)
                            or detail.get('error') is not None
                            or detail.get('rateLimited') is not False):
                        raise RuntimeError('continuation dual-endpoint detail child failed')
                    queue_after, completed_after, audited = detail_audit(
                        root, modules, run_id=ready['detailRunId'],
                        previous=len(completed_now),
                        max_ids=ready['detailIdCap'],
                        max_requests=ready['detailRequestCap'],
                        allow_zero_when_complete=True)
                    if (audited != detail
                            or not 0 <= detail['newlySavedDetails'] <= ready['detailIdCap']
                            or (root / V3['FIRST_REL'] / 'manifest.json').read_bytes()
                            != first_manifest):
                        raise RuntimeError('detail child or first-page source changed')
                    detail_manifest = (root / V3['DETAIL_REL'] / 'manifest.json').read_bytes()
                    final_ledger, final_slots = ledger(root)
                    V4['ledger_delta'](first_slots, final_slots, detail,
                                       cap=ready['detailRequestCap'])
                    if active['implementationSha256'] != implementation():
                        raise RuntimeError('implementation changed during cycle')
                    if HANDOFF['check'](root, mirror=mirror)['proofSha256'] != ready['handoffProofSha256']:
                        raise RuntimeError('grey handoff proof changed during continuation')
                    verify_grey_originals(root, mirror, HANDOFF['GREY_MIRROR_SHA'])
                    added_ids = completed_after - completed_now
                    if len(added_ids) != detail['newlySavedDetails']:
                        raise RuntimeError('new detail IDs differ from status')
                    added = added_source_hashes(
                        root, originals_before, ordered[len(before):len(after)],
                        {item['institutionId'] for item in queue_after['items']})
                    active.update(phase='verifying', stage='source-and-mirror-audit')
                    save_status(root, active)
                    checkpoint, checkpoint_sha = freeze_cycle(
                        root, ready, first, detail,
                        first_manifest, detail_manifest,
                        before_raw, first_ledger, final_ledger,
                        added, completed_detail_count=len(completed_after),
                        first_outcome=first_outcome,
                        implementation_sha=active['implementationSha256'])
                    paths = cycle_paths(root, ready['cycle'])
                    phase = ('first_pages_complete' if first_outcome == 'complete'
                             else 'waiting')
                    waiting = {
                        **active, 'phase': phase, 'stage': 'first-page-controller',
                        'endedAtUtc': now_utc(),
                        'completedCycles': ready['cycle'],
                        'checkpointName': paths['checkpoint'].name,
                        'checkpointSha256': checkpoint_sha,
                        'mirrorReceiptName': paths['mirrorReceipt'].name,
                        'savedPageCount': checkpoint['savedPageCount'],
                        'completedDetailCount': checkpoint['completedDetailCount'],
                        'newListPages': checkpoint['newListPages'],
                        'newCompleteDetails': checkpoint['newCompleteDetails'],
                        'ledgerFinalSha256': sha(final_ledger),
                    }
                    waiting_raw = save_status(root, waiting)
                    exclusive(paths['waitingStatus'], waiting_raw)
                    required = mirror_required(root, ready, checkpoint,
                                               checkpoint_sha, sha(waiting_raw))
                    mirror_sha = (mirror_sync or default_mirror_sync)(root, mirror)
                    require_mirror_pointer(mirror, mirror_sha)
                    snapshot_source(root, mirror, mirror_sha, required,
                                    complete=True)
                    receipt = {
                        'schemaVersion': 1,
                        'kind': 'mca-v4-continuation-mirror-receipt',
                        'cycleNumber': ready['cycle'],
                        'checkpointSha256': checkpoint_sha,
                        'waitingStatusSha256': sha(waiting_raw),
                        'mirrorSnapshotSha256': mirror_sha,
                        'publishable': False,
                    }
                    exclusive(paths['mirrorReceipt'], canonical(receipt))
                    return {'phase': phase, 'cycle': ready['cycle'],
                            'newListPages': checkpoint['newListPages'],
                            'newCompleteDetails': checkpoint['newCompleteDetails'],
                            'checkpointSha256': checkpoint_sha,
                            'mirrorSnapshotSha256': mirror_sha,
                            'publishable': False}
                except Exception as error:
                    blocked = {**active, 'phase': 'blocked',
                               'endedAtUtc': now_utc(),
                               'error': f'{type(error).__name__}: {error}',
                               'publishable': False}
                    save_status(root, blocked)
                    return {'phase': 'blocked', 'cycle': ready['cycle'],
                            'error': blocked['error'], 'publishable': False}
                finally:
                    permit.active = False
                    permit.stage = None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--once', action='store_true')
    parser.add_argument('--max-areas', type=int, default=1)
    parser.add_argument('--max-ids', type=int, default=1)
    args = parser.parse_args(argv)
    try:
        result = (check(max_areas=args.max_areas, max_ids=args.max_ids)
                  if args.check else run_once(max_areas=args.max_areas,
                                              max_ids=args.max_ids))
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result['phase'] == 'blocked' else 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        # --once can fail after a reservation or after a failed status write.
        # Do not claim zero requests without independently reading the ledger.
        result = {'phase': 'blocked',
                  'error': f'{type(error).__name__}: {error}',
                  'publishable': False}
        if args.check:
            result['requestsSent'] = 0
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
