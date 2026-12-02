"""Read-only, repeatable post-check for every completed MCA V4 continuation cycle.

Replays the grey handoff and each immutable checkpoint, child status, original
source delta, rolling ledger and content-addressed mirror snapshot. Only a
fully verified waiting/first-pages-complete state exits 0. No MCA requests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

PROJECT = Path(__file__).resolve().parents[1]
ONE = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v4-continuation.py'),
                     run_name='mca_v4_history_readonly_primitives')
ROOT, MIRROR = ONE['ROOT'], ONE['MIRROR']
HANDOFF, FIRST, INC, SYNC = (ONE[name] for name in
                             ('HANDOFF', 'FIRST', 'INC', 'SYNC'))
FIRST_REL, DETAIL_REL = ONE['FIRST_REL'], ONE['DETAIL_REL']
STATUS_REL, SUFFIXES = ONE['STATUS_REL'], ONE['SUFFIXES']
SHA = re.compile(r'[0-9a-f]{64}\Z')
MUTABLE = {'hourly-request-budget.json', STATUS_REL.as_posix(),
           (FIRST_REL / 'manifest.json').as_posix(),
           (DETAIL_REL / 'manifest.json').as_posix()}
sha, canonical, read, require = (ONE[name] for name in
                                 ('sha', 'canonical', 'read', 'require'))
ledger_delta, raw_source, moment = (ONE[name] for name in
                                    ('ledger_delta', '_raw_source', 'moment'))


def paths(number: int) -> dict[str, Path]:
    require(type(number) is int and 1 <= number < 9990,
            'continuation cycle number invalid')
    base = Path(f'batch-runs/interleave-v4-continuation-checkpoints/'
                f'cycle-{number:04d}')
    return {'checkpoint': Path(str(base) + '.json'),
            'waiting': Path(str(base) + '.waiting-status.json'),
            'receipt': Path(str(base) + '.mirror-receipt.json'),
            **{key: Path(str(base) + '.' + suffix)
               for key, suffix in SUFFIXES.items()}}


def run_ids(number: int) -> tuple[str, str]:
    return (f'firstpage-20261119-auto-{number + 14:04d}',
            f'inc-20261119-{number + 8:04d}')


def _false_flags(value: dict) -> bool:
    return (value.get('nationalComplete') is False
            and value.get('snapshotVerified') is False
            and value.get('publishable') is False)


def _raw_inventory(inventory: dict[str, str]) -> dict[str, str]:
    return {name: digest for name, digest in inventory.items()
            if raw_source(name)}


def verify_history_bundle(e: dict) -> dict:
    """Verify a fully read history; accepts in-memory synthetic fixtures."""
    handoff, proof = e['handoff'], e['handoff']['proof']
    cycles, codes = e['cycles'], e['seedCodes']
    count = e.get('cycleCount', len(cycles) if isinstance(cycles, list) else None)
    require(len(codes) == 3289 and len(set(codes)) == 3289
            and type(count) is int and 1 <= count < 9990
            and proof.get('savedPageCount') == 159
            and proof.get('completedDetailCount') == 41
            and proof.get('nextFirstRunId') == run_ids(1)[0]
            and proof.get('nextDetailRunId') == run_ids(1)[1]
            and proof.get('publishable') is False
            and SHA.fullmatch(str(handoff.get('proofSha256', ''))),
            'grey handoff or cycle sequence invalid')
    grey = e['greyInventory']
    first_old = e['greyFirstManifest']
    require(first_old.get('completedAreaCount') == 159
            and first_old.get('completedAreaCodes') == codes[:159]
            and set(first_old.get('observations', {})) == set(codes[:159])
            and grey.get((FIRST_REL / 'manifest.json').as_posix())
            == proof['firstManifestSha256']
            and grey.get((DETAIL_REL / 'manifest.json').as_posix())
            == proof['detailManifestSha256']
            and grey.get('hourly-request-budget.json') == proof['ledgerSha256'],
            'grey historical manifest or ledger baseline invalid')
    prior_inventory, prior_first = grey, first_old
    prior_cp_sha = proof['greyCheckpointSha256']
    prior_ledger_sha = proof['ledgerSha256']
    prior_pages, prior_details = 159, 41
    implementation = None
    total_slots = 0
    prior_receipt = None
    last = None
    for number, cycle in enumerate(cycles, 1):
        require(number <= count, 'continuation has more cycles than state')
        cp, cp_raw = cycle['checkpoint'], cycle['checkpointRaw']
        frozen = cycle['frozen']
        first, detail = cycle['first'], cycle['detail']
        state, state_raw = cycle['state'], cycle['stateRaw']
        receipt, receipt_raw = cycle['receipt'], cycle['receiptRaw']
        first_manifest, detail_manifest = (cycle['firstManifest'],
                                            cycle['detailManifest'])
        inventory = cycle['snapshotInventory']
        loc = paths(number)
        first_id, detail_id = run_ids(number)
        require(cp_raw == canonical(cp) and state_raw == canonical(state)
                and receipt_raw == canonical(receipt)
                and state_raw == cycle['waitingRaw'],
                f'cycle {number} checkpoint, waiting state or receipt not canonical')
        require(cp.get('schemaVersion') == 1
                and cp.get('kind') == 'mca-v4-continuation-cycle'
                and cp.get('cycleNumber') == number
                and cp.get('priorCheckpointSha256') == prior_cp_sha
                and cp.get('handoffProofSha256') == handoff['proofSha256']
                and cp.get('firstRunId') == first_id
                and cp.get('detailRunId') == detail_id
                and isinstance(cp.get('implementationSha256'), dict)
                and bool(cp['implementationSha256'])
                and all(SHA.fullmatch(str(value)) for value in
                        cp['implementationSha256'].values())
                and (implementation is None or
                     cp['implementationSha256'] == implementation)
                and type(cp.get('savedPageCount')) is int
                and prior_pages < cp['savedPageCount'] <= 3289
                and type(cp.get('completedDetailCount')) is int
                and prior_details <= cp['completedDetailCount']
                and cp.get('newListPages') == cp['savedPageCount'] - prior_pages
                and cp.get('newCompleteDetails') ==
                    cp['completedDetailCount'] - prior_details
                and _false_flags(cp),
                f'cycle {number} checkpoint count, implementation or chain invalid')
        implementation = cp['implementationSha256']
        new_pages = cp['newListPages']
        new_details = cp['newCompleteDetails']
        hashes = cp.get('fileSha256')
        require(isinstance(hashes, dict)
                and set(hashes) == {'firstStatus', 'detailStatus',
                                    'firstManifest', 'detailManifest',
                                    'ledgerBefore', 'ledgerFirst', 'ledgerFinal'}
                and set(frozen) == set(hashes)
                and all(hashes[key] == sha(frozen[key]) for key in hashes)
                and json.loads(frozen['firstStatus']) == first
                and json.loads(frozen['detailStatus']) == detail
                and json.loads(frozen['firstManifest']) == first_manifest
                and json.loads(frozen['detailManifest']) == detail_manifest,
                f'cycle {number} frozen child, manifest or ledger changed')
        attempted = first.get('attemptedAreas')
        require(first.get('runId') == first_id
                and first.get('phase') == 'finished'
                and first.get('error') is None
                and first.get('rateLimited') is False
                and first.get('sourceSeedSha256') ==
                    first_manifest.get('sourceSeedSha256')
                and first.get('seedCount') == 3289
                and first.get('reusedCache') == prior_pages
                and first.get('newlySaved') == new_pages
                and first.get('pendingAreas') == 3289 - cp['savedPageCount']
                and type(attempted) is int
                and attempted in (new_pages, new_pages + 1)
                and attempted <= cp.get('firstRequestCap', 0) <= 20
                and prior_pages + attempted <= len(codes)
                and (attempted == new_pages or
                     first.get('requestBudgetReached') is True)
                and first.get('lastAreaCode') == codes[prior_pages + attempted - 1]
                and (first.get('exitCode') == 0) ==
                    (cp['savedPageCount'] == 3289)
                and first.get('exitCode') in (0, 1)
                and detail.get('runId') == detail_id
                and detail.get('phase') == 'finished'
                and detail.get('error') is None
                and detail.get('rateLimited') is False
                and detail.get('newlySavedDetails') == new_details
                and detail.get('completedDetailCount') ==
                    cp['completedDetailCount']
                and detail.get('sourceInventorySha256') ==
                    detail_manifest.get('sourceInventorySha256')
                and detail.get('uniqueIdCount') ==
                    detail_manifest.get('uniqueIdCount')
                and detail.get('exitCode') in (0, 1)
                and type(cp.get('detailRequestCap')) is int
                and 1 <= cp['detailRequestCap'] <= 30,
                f'cycle {number} child status differs from source progress')
        first_slots = ledger_delta(frozen['ledgerBefore'], frozen['ledgerFirst'],
                                   first, cp['firstRequestCap'])
        detail_slots = ledger_delta(frozen['ledgerFirst'], frozen['ledgerFinal'],
                                    detail, cp['detailRequestCap'])
        require(first_slots >= new_pages and detail_slots >= new_details
                and moment(state['startedAtUtc']) <=
                    moment(first['startedAtUtc'])
                and moment(first['startedAtUtc']) <=
                    moment(first['endedAtUtc'])
                and moment(first['endedAtUtc']) <=
                    moment(detail['startedAtUtc'])
                and moment(detail['startedAtUtc']) <=
                    moment(detail['endedAtUtc'])
                and moment(detail['endedAtUtc']) <=
                    moment(state['endedAtUtc'])
                and sha(frozen['ledgerBefore']) == prior_ledger_sha
                and state.get('ledgerBeforeSha256') == prior_ledger_sha
                and state.get('ledgerAfterFirstSha256') ==
                    hashes['ledgerFirst']
                and state.get('ledgerFinalSha256') == hashes['ledgerFinal'],
                f'cycle {number} cross-cycle rolling ledger invalid')
        total_slots += first_slots + detail_slots
        require(first_manifest.get('seedCount') == 3289
                and first_manifest.get('completedAreaCount') ==
                    cp['savedPageCount']
                and first_manifest.get('completedAreaCodes') ==
                    codes[:cp['savedPageCount']]
                and first_manifest.get('pendingAreaCount') ==
                    3289 - cp['savedPageCount']
                and set(first_manifest.get('observations', {})) ==
                    set(codes[:cp['savedPageCount']])
                and all(first_manifest['observations'][code]
                        == prior_first['observations'][code]
                        for code in codes[:prior_pages])
                and cycle['newPageObservations'] ==
                    {code: first_manifest['observations'][code]
                     for code in codes[prior_pages:cp['savedPageCount']]}
                and first_manifest.get('sourceSeedSha256') ==
                    first_old.get('sourceSeedSha256')
                and _false_flags(first_manifest),
                f'cycle {number} first-page observations or seed prefix invalid')
        queue = cycle['queueSummary']
        require(detail_manifest.get('sourceSeedSha256') ==
                    first_manifest['sourceSeedSha256']
                and detail_manifest.get('sourceFirstPageManifestSha256') ==
                    hashes['firstManifest']
                and detail_manifest.get('sourceInventorySha256') ==
                    queue['sourceInventorySha256']
                and detail_manifest.get('uniqueIdCount') ==
                    queue['uniqueIdCount']
                and detail_manifest.get('completedAreaCount') ==
                    cp['savedPageCount']
                and detail_manifest.get('pendingAreaCount') ==
                    3289 - cp['savedPageCount']
                and detail_manifest.get('completedDetailCount') ==
                    cp['completedDetailCount']
                and queue['uniqueIdCount'] >= cp['completedDetailCount']
                and detail_manifest.get('detailsCompleteForCurrentPartialObservation',
                                         False) ==
                    (cp['completedDetailCount'] == queue['uniqueIdCount'])
                and _false_flags(detail_manifest),
                f'cycle {number} detail queue or dual-endpoint count invalid')
        if not new_details:
            require(detail.get('requestsThisRun') == 0
                    and detail.get('exitCode') == 0
                    and cp['completedDetailCount'] == queue['uniqueIdCount'],
                    f'cycle {number} empty detail stage lacks complete queue')
        else:
            require(detail.get('exitCode') ==
                    (0 if cp['completedDetailCount'] == queue['uniqueIdCount']
                     else 1),
                    f'cycle {number} detail exit code mismatches queue')
        terminal = cp['savedPageCount'] == 3289
        require(cp.get('firstOutcome') == ('complete' if terminal else 'partial')
                and state.get('phase') ==
                    ('first_pages_complete' if terminal else 'waiting')
                and (not terminal or number == count)
                and state.get('schemaVersion') == 1
                and state.get('kind') == 'mca-v4-continuation'
                and state.get('completedCycles') == number
                and state.get('checkpointName') == loc['checkpoint'].name
                and state.get('checkpointSha256') == sha(cp_raw)
                and state.get('mirrorReceiptName') == loc['receipt'].name
                and state.get('handoffProofSha256') == handoff['proofSha256']
                and state.get('implementationSha256') == implementation
                and state.get('activeFirstPageRunId') == first_id
                and state.get('activeDetailRunId') == detail_id
                and state.get('savedPageCount') == cp['savedPageCount']
                and state.get('completedDetailCount') ==
                    cp['completedDetailCount']
                and state.get('newListPages') == new_pages
                and state.get('newCompleteDetails') == new_details
                and state.get('firstStatusSha256') == hashes['firstStatus']
                and state.get('firstManifestSha256') == hashes['firstManifest']
                and _false_flags(state),
                f'cycle {number} waiting/terminal state not bound to checkpoint')
        require(receipt.get('schemaVersion') == 1
                and receipt.get('kind') ==
                    'mca-v4-continuation-mirror-receipt'
                and receipt.get('cycleNumber') == number
                and receipt.get('checkpointSha256') == sha(cp_raw)
                and receipt.get('waitingStatusSha256') == sha(state_raw)
                and receipt.get('mirrorSnapshotSha256') == cycle['snapshotSha']
                and receipt.get('publishable') is False,
                f'cycle {number} mirror receipt invalid')
        require(all(inventory.get(name) == digest
                    for name, digest in prior_inventory.items()
                    if name not in MUTABLE)
                and not set(prior_inventory) - set(inventory),
                f'cycle {number} historical immutable source or partial changed')
        if prior_receipt is not None:
            previous_name, previous_raw = prior_receipt
            require(inventory.get(previous_name) == sha(previous_raw),
                    f'cycle {number} prior mirror receipt missing or changed')
        added = cp.get('addedSourceSha256')
        old_raw, new_raw = (_raw_inventory(prior_inventory),
                            _raw_inventory(inventory))
        require(isinstance(added, dict) and bool(added)
                and not set(added) & set(old_raw)
                and all(raw_source(name) and SHA.fullmatch(str(digest))
                        for name, digest in added.items())
                and new_raw == {**old_raw, **added},
                f'cycle {number} raw source delta, binding or partial invalid')
        page_names = {name for name in added
                      if name.startswith(FIRST_REL.as_posix() + '/')}
        expected_pages = {
            (FIRST_REL / f'area-{code}' / 'pages/00001.json').as_posix()
            for code in codes[prior_pages:cp['savedPageCount']]}
        pair_names = {name for name in added
                      if name.startswith((DETAIL_REL / 'details').as_posix() + '/')
                      and name.endswith('.json')}
        require(page_names == expected_pages
                and len(pair_names) == new_details,
                f'cycle {number} list page or complete detail originals missing')
        required = {STATUS_REL.as_posix(): sha(state_raw),
                    loc['checkpoint'].as_posix(): sha(cp_raw),
                    loc['waiting'].as_posix(): sha(cycle['waitingRaw']),
                    (FIRST_REL / 'manifest.json').as_posix():
                        hashes['firstManifest'],
                    (DETAIL_REL / 'manifest.json').as_posix():
                        hashes['detailManifest'],
                    'hourly-request-budget.json': hashes['ledgerFinal'],
                    (FIRST_REL / 'batch-runs' /
                     (first_id + '.status.json')).as_posix():
                        hashes['firstStatus'],
                    (DETAIL_REL / 'batch-runs' /
                     (detail_id + '.status.json')).as_posix():
                        hashes['detailStatus'],
                    **{loc[key].as_posix(): hashes[key] for key in SUFFIXES},
                    **added}
        require(all(inventory.get(name) == digest
                    for name, digest in required.items()),
                f'cycle {number} mirror snapshot missing frozen proof or source')
        prior_inventory, prior_first = inventory, first_manifest
        prior_cp_sha, prior_ledger_sha = sha(cp_raw), hashes['ledgerFinal']
        prior_pages, prior_details = (cp['savedPageCount'],
                                      cp['completedDetailCount'])
        prior_receipt = (loc['receipt'].as_posix(), receipt_raw)
        last = cycle
    require(last is not None and number == count
            and e['finalStateRaw'] == last['stateRaw']
            and e['finalFirstManifestRaw'] == last['frozen']['firstManifest']
            and e['finalDetailManifestRaw'] == last['frozen']['detailManifest']
            and e['finalLedgerRaw'] == last['frozen']['ledgerFinal']
            and e['latestSnapshotSha'] == last['snapshotSha'],
            'final live status, manifests, ledger or mirror pointer drifted')
    expected_final = {**last['snapshotInventory'],
                      prior_receipt[0]: sha(prior_receipt[1])}
    require(e['finalSourceInventory'] == expected_final
            and e['finalRawSourceInventory'] ==
                _raw_inventory(last['snapshotInventory'])
            and e['finalObservedCodes'] == codes[:prior_pages]
            and len(e['finalCompletedDetailIds']) == prior_details
            and e['finalQueueSummary'] == last['queueSummary'],
            'final local originals or latest private mirror differ')
    return {'phase': 'first_pages_complete' if prior_pages == 3289
            else 'verified_waiting',
            'completedCycles': count, 'savedPageCount': prior_pages,
            'completedDetailCount': prior_details, 'requestSlots': total_slots,
            'checkpointSha256': prior_cp_sha,
            'mirrorSnapshotSha256': last['snapshotSha'],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}


def snapshot_inventory(mirror: Path, root: Path, snapshot_sha: str,
                       object_cache: dict[str, int]) -> dict[str, str]:
    """Verify a historical snapshot and each unique content object once."""
    require(isinstance(snapshot_sha, str) and SHA.fullmatch(snapshot_sha),
            'private mirror snapshot digest invalid')
    raw, snapshot = read(mirror / 'snapshots' / (snapshot_sha + '.json'))
    entries = snapshot.get('files')
    require(sha(raw) == snapshot_sha
            and snapshot.get('schemaVersion') == 1
            and snapshot.get('sourceRoot') == str(root)
            and snapshot.get('sourceInventoryStable') is True
            and snapshot.get('rawBodyCounts', {}).get('rawBodiesInvalid') == 0
            and snapshot.get('nationalComplete') is False
            and snapshot.get('publishable') is False
            and isinstance(entries, list)
            and snapshot.get('fileCount') == len(entries),
            'private mirror snapshot metadata or digest invalid')
    index = {}
    for item in entries:
        name, digest, object_name = (item.get(key) for key in
                                     ('sourceRelativePath', 'sha256',
                                      'objectRelativePath'))
        require(isinstance(name, str) and isinstance(digest, str)
                and SHA.fullmatch(digest) and isinstance(object_name, str),
                'private mirror inventory row invalid')
        relative = Path(name)
        require(not relative.is_absolute() and '..' not in relative.parts
                and name == relative.as_posix() and name not in index
                and object_name ==
                    f'objects/{digest[:2]}/{digest}{relative.suffix.lower()}',
                'private mirror object path or duplicate source invalid')
        if object_name not in object_cache:
            object_raw = (mirror / object_name).read_bytes()
            require(sha(object_raw) == digest
                    and len(object_raw) == item.get('bytes'),
                    'private mirror content-addressed object changed')
            object_cache[object_name] = len(object_raw)
        else:
            require(object_cache[object_name] == item.get('bytes'),
                    'private mirror object size differs across snapshots')
        index[name] = digest
    return index


def _append_page(root: Path, code: str, observation: dict, items: dict,
                 identifier_pattern) -> None:
    path = root / FIRST_REL / f'area-{code}' / 'pages/00001.json'
    checked = FIRST['checked_cached_page'](path, code)
    checked['sourceNodeId'] = observation['sourceNodeId']
    require(checked == observation, f'{code}: frozen page observation changed')
    _, wrapper = read(path)
    source = {'areaCode': code, 'pageNumber': 1, 'pagePath': str(path),
              'storedFileSha256': observation['storedFileSha256'],
              'sourceResponseSha256': observation['sourceResponseSha256'],
              'fetchedAtUtc': observation['fetchedAtUtc']}
    for row in wrapper['response']['data']['records']:
        identifier = row['axbe0001']
        require(isinstance(identifier, str)
                and identifier_pattern.fullmatch(identifier) is not None,
                f'{code}: institution ID invalid')
        item = items.setdefault(identifier, {
            'institutionId': identifier, 'sourcePages': [],
            'listCoverageVerified': False})
        item['sourcePages'].append(source)


def _queue_summary(items: dict) -> dict:
    ordered = [items[key] for key in sorted(items)]
    encoded = json.dumps(ordered, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return {'sourceInventorySha256': sha(encoded),
            'uniqueIdCount': len(ordered)}


def verify(root: Path = ROOT, *, mirror: Path = MIRROR) -> dict:
    root, mirror = Path(root).resolve(), Path(mirror).resolve()
    require(root == ROOT and mirror == MIRROR,
            'post-check source or mirror root differs from reviewed cache')
    handoff = HANDOFF['check'](root, mirror=mirror)
    status_path = root / STATUS_REL
    if not status_path.exists():
        require(not paths(1)['checkpoint'].exists(),
                'continuation checkpoint exists without controller status')
        return {'phase': 'not_started', 'requestsSent': 0,
                'publishable': False}
    status_raw, status = read(status_path)
    phase = status.get('phase')
    if phase in ('running_first', 'running_detail', 'verifying'):
        return {'phase': 'running', 'requestsSent': 0,
                'publishable': False}
    require(phase in ('waiting', 'first_pages_complete')
            and type(status.get('completedCycles')) is int
            and 1 <= status['completedCycles'] < 9990,
            'continuation state blocked or invalid')
    seed_path = root / 'national-area-tree-seeds-20261119.json'
    seeds, seed_sha = FIRST['load_verified_seeds'](
        seed_path, root / 'area-tree-20261119')
    codes = [item['sbcode'] for item in seeds['seeds']]
    require(seed_sha == 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
            'official area seed changed')
    grey_raw, grey_first = read(
        root / 'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json')
    require(sha(grey_raw) == handoff['proof']['firstManifestSha256'],
            'grey frozen first manifest changed')
    object_cache: dict[str, int] = {}
    grey_inventory = snapshot_inventory(
        mirror, root, handoff['proof']['mirrorSnapshotSha256'], object_cache)
    items = {}
    identifier_pattern = INC['DETAIL']['IDENTIFIER']
    for code in codes[:159]:
        _append_page(root, code, grey_first['observations'][code],
                     items, identifier_pattern)
    def cycle_evidence():
        previous_count = 159
        for number in range(1, status['completedCycles'] + 1):
            loc = paths(number)
            cp_raw, cp = read(root / loc['checkpoint'])
            first_id, detail_id = run_ids(number)
            first_raw, first = read(root / FIRST_REL / 'batch-runs' /
                                    (first_id + '.status.json'))
            detail_raw, detail = read(root / DETAIL_REL / 'batch-runs' /
                                      (detail_id + '.status.json'))
            frozen = {'firstStatus': first_raw, 'detailStatus': detail_raw}
            for key in SUFFIXES:
                frozen[key] = (root / loc[key]).read_bytes()
            first_manifest = json.loads(frozen['firstManifest'])
            detail_manifest = json.loads(frozen['detailManifest'])
            require(isinstance(first_manifest, dict)
                    and isinstance(detail_manifest, dict),
                    f'cycle {number} frozen manifest is not an object')
            require(type(cp.get('savedPageCount')) is int
                    and previous_count < cp['savedPageCount'] <= len(codes),
                    f'cycle {number} saved-page count invalid')
            added_codes = codes[previous_count:cp['savedPageCount']]
            new_observations = {}
            for code in added_codes:
                observation = first_manifest['observations'][code]
                _append_page(root, code, observation, items, identifier_pattern)
                new_observations[code] = observation
            waiting_raw, waiting = read(root / loc['waiting'])
            receipt_raw, receipt = read(root / loc['receipt'])
            snapshot_sha = receipt.get('mirrorSnapshotSha256')
            inventory = snapshot_inventory(mirror, root, snapshot_sha,
                                           object_cache)
            yield {'checkpoint': cp, 'checkpointRaw': cp_raw,
                   'first': first, 'detail': detail, 'frozen': frozen,
                   'firstManifest': first_manifest,
                   'detailManifest': detail_manifest,
                   'newPageObservations': new_observations,
                   'queueSummary': _queue_summary(items),
                   'state': waiting, 'stateRaw': waiting_raw,
                   'waitingRaw': waiting_raw, 'receipt': receipt,
                   'receiptRaw': receipt_raw,
                   'snapshotSha': snapshot_sha,
                   'snapshotInventory': inventory}
            previous_count = cp['savedPageCount']
    latest_raw, latest = read(mirror / 'latest.json')
    final_inventory_paths = SYNC['inventory'](root)
    final_inventory = {path.as_posix(): sha((root / path).read_bytes())
                       for path in final_inventory_paths}
    first_live_raw, first_live = read(root / FIRST_REL / 'manifest.json')
    detail_live_raw, detail_live = read(root / DETAIL_REL / 'manifest.json')
    ledger_live_raw = (root / 'hourly-request-budget.json').read_bytes()
    observations = FIRST['scan_cache'](root / FIRST_REL, seeds['seeds'], seed_sha)
    expected_first = FIRST['progress_document'](
        seed_path, seed_sha, seeds['seeds'], observations)
    expected_first.pop('auditedAtUtc')
    first_live.pop('auditedAtUtc', None)
    require(first_live == expected_first,
            'final first-page cache differs from live manifest')
    queue = INC['build_partial_queue'](seed_path, root / 'area-tree-20261119',
                                       root / FIRST_REL)
    completed, _bindings = INC['scan_incremental_cache'](root / DETAIL_REL, queue)
    expected_detail = {'schemaVersion': 1, 'scope': queue['scope'],
                       'sourceSeedSha256': queue['sourceSeedSha256'],
                       'sourceInventorySha256': queue['sourceInventorySha256'],
                       'sourceFirstPageManifestSha256':
                           queue['sourceFirstPageManifestSha256'],
                       'completedAreaCount': queue['completedAreaCount'],
                       'pendingAreaCount': queue['pendingAreaCount'],
                       'uniqueIdCount': queue['uniqueIdCount'],
                       'completedDetailCount': len(completed),
                       'detailsCompleteForCurrentPartialObservation':
                           len(completed) == queue['uniqueIdCount'],
                       'nationalComplete': False, 'snapshotVerified': False,
                       'publishable': False}
    detail_live.pop('auditedAtUtc', None)
    require(detail_live == expected_detail,
            'final detail cache differs from live manifest')
    result = verify_history_bundle({
        'handoff': handoff, 'greyFirstManifest': grey_first,
        'greyInventory': grey_inventory, 'seedCodes': codes,
        'cycles': cycle_evidence(), 'cycleCount': status['completedCycles'],
        'finalStateRaw': status_raw,
        'finalFirstManifestRaw': first_live_raw,
        'finalDetailManifestRaw': detail_live_raw,
        'finalLedgerRaw': ledger_live_raw,
        'finalSourceInventory': final_inventory,
        'finalRawSourceInventory': _raw_inventory(final_inventory),
        'finalObservedCodes': [code for code in codes if code in observations],
        'finalCompletedDetailIds': completed,
        'finalQueueSummary': {'sourceInventorySha256':
                              queue['sourceInventorySha256'],
                              'uniqueIdCount': queue['uniqueIdCount']},
        'latestSnapshotSha': latest.get('snapshotSha256'),
    })
    require((mirror / 'latest.json').read_bytes() == latest_raw
            and (root / STATUS_REL).read_bytes() == status_raw
            and (root / FIRST_REL / 'manifest.json').read_bytes() == first_live_raw
            and (root / DETAIL_REL / 'manifest.json').read_bytes() == detail_live_raw
            and (root / 'hourly-request-budget.json').read_bytes() ==
                ledger_live_raw
            and {path.as_posix(): sha((root / path).read_bytes())
                 for path in SYNC['inventory'](root)} == final_inventory,
            'continuation source changed during read-only post-check')
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', required=True, action='store_true')
    parser.parse_args(argv)
    try:
        result = verify()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0 if result['phase'] in ('verified_waiting',
                                        'first_pages_complete') else 1
    except (OSError, ValueError, TypeError, KeyError, RuntimeError,
            json.JSONDecodeError, AttributeError) as error:
        print(json.dumps({'phase': 'blocked', 'requestsSent': 0,
                          'error': f'{type(error).__name__}: {error}',
                          'nationalComplete': False, 'publishable': False},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
