"""Bounded private detail collection from already verified MCA first pages.

--check and --verify-run read only. --run is the sole network entry, serial,
under the existing stage/tree/site locks. No scheduler or public data is edited.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
QUEUE = runpy.run_path(str(PROJECT / 'scripts/build-mca-partial-queue-v6.py'))
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'))
TRANSPORT = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-detail-expiry-v6.py'))
ATTEST = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v5-cycle3-short-id-v6.py'))
FETCHER = INC['FETCHER']
API_BASE = FETCHER['API_BASE']
ENDPOINTS = ('orgBaseDetail', 'yangLaoOrgDetail')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}\Z')
V7 = PROJECT / 'data/private/mca-v7-v6-js-mirror-salvage-20261120'
V6 = PROJECT / 'data/private/mca-v6-short-id-recovery-20261120'
V7_RECEIPT_SHA = 'a42e68f6388591f090faa7b54f181a9f7b811d914dc6868a2b2729a11ccb8065'
OLD = 'national-incremental-details-20261119'
ROLLOVER_RUN_ID = 'detail-20261120-1322'
ROLLOVER_INVENTORY_SHA = '4a5656922ede20ea01fad8289a833c6383e7e82a4487e145bcbe63678b09315a'
CROSS_LANE_ID = '2f2bbd6ad4d7d7f70a3370b15889cf7c'
CROSS_LANE_RUN = 'newpage-20261120-151243'
CROSS_LANE_SHA = {
    'newpageRunReceiptSha256': 'ed1c6cbdaf6b95f80c3b3936432356f8d8a721e69359e5c2b2e4ce3f92a2e80f',
    'newpageItemReceiptSha256': 'bc17485af6e0bea20fb00b4a3c0e8cc5cdac2fbfd621d27ebe0a01b003135ee8',
    'newpageDetailSha256': '78fd64430a9341c4fd1802925d2aea98f62450309a45335a80f8f8d93b0f3c93',
    'newpageSourcePageSha256': '30ad296e59c398c919507ae1d0449b8052211df1647d033a5f3b7ac3e5ee1e9c',
    'newpageSourceResponseSha256': 'be2f6437cd57b041b6093a2b073feb47cd2f9be7199ca1d0512381b3b18880c4',
    'historicalLegacyInventorySha256': 'b53fa527ae22c708a2e4b1a438f64a420079110c08517cad491ac4a96fddc0f6',
    'historicalLegacyManifestSha256': '577655f0385ad6580fb20906dcfbe2984e91f77628093ec0886d974e40ac26d6',
}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def safe(path):
    path = Path(path)
    require(not any(p.is_symlink() for p in (path, *path.parents)),
            'evidence symlink rejected')
    return path


def read(path, expected=None):
    raw = safe(path).read_bytes()
    require(expected is None or sha(raw) == expected, 'evidence SHA differs')
    value = json.loads(raw)
    require(isinstance(value, dict), 'evidence JSON object required')
    return raw, value


def write_raw(path, raw):
    path = safe(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    require(path.read_bytes() == raw, 'exclusive write read-back differs')
    return sha(raw)


def write(path, value):
    return write_raw(path, canonical(value))


def moment(value):
    require(type(value) is str, 'UTC timestamp missing')
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, 'timestamp timezone missing')
    return result.astimezone(timezone.utc)


def now(clock=None):
    result = clock() if clock else datetime.now(timezone.utc)
    require(isinstance(result, datetime) and result.tzinfo is not None, 'UTC clock invalid')
    return result.astimezone(timezone.utc)


def paths(root):
    return safe(Path(root).parent / 'mca-detail-collection/runs')


def adoption_paths(root):
    return safe(Path(root).parent / 'mca-detail-cross-lane-adoptions')


def guard(root, replacements, *, running=False):
    safe(root)
    root = Path(root).resolve()
    if root == ROOT:
        require(not any(value is not None for value in replacements.values()),
                'production entry cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents,
                'non-production entry requires a temporary root')
        if running:
            require(all(replacements.get(key) is not None for key in
                        ('transport', 'limiter_factory', 'lockers', 'clock',
                         'queue_builder', 'history_loader', 'runtime_observer')),
                    'temporary run requires explicit fake transport and safety dependencies')
    return root


def build_queue(root):
    return QUEUE['build_partial_queue'](
        root / 'national-area-tree-seeds-20261119.json',
        root / 'area-tree-20261119', root / 'national-area-first-pages-20261119')


def checked_queue(root, builder=None):
    queue = (builder or build_queue)(root)
    require(queue.get('scope') == 'partial-first-page-observed-ids-only'
            and all(queue.get(key) is False for key in FLAGS)
            and isinstance(queue.get('items'), list), 'partial queue contract differs')
    identifiers = [item['institutionId'] for item in queue['items']]
    require(len(identifiers) == len(set(identifiers)) == queue.get('uniqueIdCount')
            and all(TRANSPORT['ID']['is_supported_id'](value) for value in identifiers),
            'queue ID conflict or unsupported ID')
    return queue


def body(wrapper):
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    require(sha(raw) == wrapper.get('responseSha256'), 'raw body SHA differs')
    return raw


def endpoint(name, identifier, wrapper):
    require(wrapper.get('httpStatus') == 200
            and wrapper.get('request') == {'url': API_BASE + name, 'method': 'POST',
                                          'params': {'axbe0001': identifier}},
            'detail request provenance differs')
    response = json.loads(body(wrapper))
    require(response == wrapper.get('response') and type(response.get('code')) is int
            and response['code'] == 0 and isinstance(response.get('data'), dict),
            'unsuccessful or inconsistent detail response')
    data = response['data']
    require(('axbe0001' not in data and name == 'yangLaoOrgDetail')
            or (type(data.get('axbe0001')) is str and data['axbe0001'] == identifier),
            'detail response identity differs')
    return moment(wrapper['requestedAtUtc']), moment(wrapper['fetchedAtUtc'])


def source_matches(binding, queue, identifier):
    item = next((item for item in queue['items'] if item['institutionId'] == identifier), None)
    require(item is not None and binding.get('institutionId') == identifier
            and binding.get('sourceSeedSha256') == queue['sourceSeedSha256']
            and any(all(binding.get(key) == value for key, value in source.items())
                    for source in item['sourcePages']), 'source binding differs from verified queue')


def historical_completed(root, queue):
    """Bind historical 61 files, without freezing mutable cooldown metadata."""
    _raw, receipt = read(V7 / 'receipt.json', V7_RECEIPT_SHA)
    _raw, attestation = read(V7 / 'attestation.json', receipt['attestationSha256'])
    require(receipt.get('privateDetailComplete') is True
            and attestation.get('institutionId') == '7451'
            and all(receipt.get(key) is False and attestation.get(key) is False for key in FLAGS),
            'sealed V7 baseline claims differ')
    mirror = PROJECT / 'data/private/mca-v6-short-id-recovery-mirror-20261120/source'
    _raw, snapshot = read(mirror / 'snapshots' /
                          (receipt['sourceMirrorSnapshotSha256'] + '.json'),
                          receipt['sourceMirrorSnapshotSha256'])
    rows = [row for row in snapshot['files']
            if row['sourceRelativePath'].startswith(OLD + '/')]
    require(rows, 'historical sixty-detail snapshot absent')
    for row in rows:
        relative = Path(row['sourceRelativePath'])
        require(not relative.is_absolute() and '..' not in relative.parts,
                'historical source path unsafe')
        read(root / relative, row['sha256'])
    completed, _attested = INC['scan_incremental_cache'](root / OLD, queue)
    _raw, manifest = read(root / OLD / 'manifest.json')
    require(len(completed) == manifest.get('completedDetailCount') == 60,
            'historical complete cache count differs')
    _raw, combined = read(V6 / 'details/7451.json', attestation['rawDetailSha256'])
    _raw, binding = read(V6 / 'sources/7451.json', attestation['sourceBindingSha256'])
    source_matches(binding, queue, '7451')
    for name in ENDPOINTS:
        _raw, wrapper = read(V6 / f'detail-checkpoints/7451/{name}.json',
                             attestation['endpointSha256'][name])
        endpoint(name, '7451', wrapper)
        require(combined['endpoints'][name] == wrapper, 'historical combined detail differs')
    require('7451' not in completed, 'historical detail ID conflict')
    return completed | {'7451'}


def slots(value):
    require(value.get('schemaVersion') == 1 and value.get('windowSeconds') == 3600
            and value.get('limit') == 60 and isinstance(value.get('requestStartedAtUtc'), list),
            'shared ledger contract differs')
    result = [moment(value) for value in value['requestStartedAtUtc']]
    require(result == sorted(set(result)) and len(result) <= 60, 'shared ledger slots invalid')
    return result


def capacity(root, clock=None):
    _raw, ledger = read(root / 'hourly-request-budget.json')
    starts, current = slots(ledger), now(clock)
    require(all(start <= current for start in starts), 'shared ledger has future slots')
    return 60 - sum(start > current - timedelta(hours=1) for start in starts)


def quiet_runtime(observer=None):
    observed = (observer or ATTEST['observe_runtime'])()
    expected = set(ATTEST['V5']['PROBE']['TASK_NAMES']) | {ATTEST['TASK_NAME']}
    require(isinstance(observed, dict)
            and observed.get('processes') == []
            and isinstance(observed.get('tasks'), dict)
            and set(observed['tasks']) == expected
            and all(state == 'Disabled' for state in observed['tasks'].values()),
            'MCA runtime has an enabled task, collector process, or unavailable observation')


def inventory(folder, exclude='receipt.json'):
    result = {}
    safe(folder)
    for path in folder.rglob('*'):
        safe(path)
        if path.is_file():
            relative = path.relative_to(folder).as_posix()
            if relative != exclude:
                require(path.suffix == '.json', 'unexpected private evidence file')
                result[relative] = sha(path.read_bytes())
    return dict(sorted(result.items()))


def verify_item(folder, queue, identifier, receipt=None):
    if receipt is None:
        _raw, receipt = read(folder / 'receipt.json')
    require(receipt.get('kind') == 'mca-detail-item-receipt'
            and receipt.get('institutionId') == identifier
            and all(receipt.get(key) is False for key in FLAGS)
            and inventory(folder) == receipt.get('filesSha256'), 'item receipt SHA inventory differs')
    start, end = moment(receipt['startedAtUtc']), moment(receipt['endedAtUtc'])
    _raw, binding = read(folder / 'source.json')
    source_matches(binding, queue, identifier)
    _raw, combined = read(folder / f'details/{identifier}.json')
    require(combined.get('schemaVersion') == 1 and combined.get('institutionId') == identifier
            and set(combined.get('endpoints', {})) == set(ENDPOINTS),
            'combined private detail incomplete')
    events = []
    required = {'source.json', 'ledger-before.json', 'ledger-after.json',
                f'details/{identifier}.json'}
    for name in ENDPOINTS:
        relative = f'detail-checkpoints/{identifier}/{name}.json'
        required.add(relative)
        _raw, wrapper = read(folder / relative)
        events.append(endpoint(name, identifier, wrapper))
        require(combined['endpoints'][name] == wrapper, 'combined detail differs from checkpoint')
    errors = 0
    for relative in receipt['filesSha256']:
        if relative in required:
            continue
        require(re.fullmatch(r'(?:clock-events|errors)/[^/]+\.json', relative) is not None,
                'unexpected item evidence path')
        _raw, event = read(folder / relative)
        raw_body = body(event)
        require(event.get('httpStatus') == 200, 'unsuccessful request cannot complete an item')
        if relative.startswith('clock-events/'):
            require(event.get('kind') == 'clock-head' and event.get('category') == 'calibrated',
                    'clock calibration evidence invalid')
        else:
            response = json.loads(raw_body)
            errors += 1
            require(event.get('kind') == 'detail-post-error'
                    and event.get('category') == 'business_error'
                    and event.get('endpoint') in ENDPOINTS
                    and event.get('params') == {'axbe0001': identifier}
                    and type(response.get('code')) is int and response['code'] == 1
                    and response.get('msg') == '请求已过期', 'unapproved detail retry evidence')
        events.append((moment(event['requestedAtUtc']), moment(event['endedAtUtc'])))
    require(errors <= 1 and all(start <= requested <= fetched <= end
                               for requested, fetched in events), 'item event window differs')
    _raw, before = read(folder / 'ledger-before.json')
    _raw, after = read(folder / 'ledger-after.json')
    previous, current = slots(before), slots(after)
    count = receipt.get('requestSlots')
    require(type(count) is int and 3 <= count <= 6 and len(events) == count
            and len(current) >= count, 'item request count differs')
    new = current[-count:]
    chronological = previous[-1:] + new
    # Replay the same rolling-window transition as RateLimiter: a prior slot
    # may expire between HEAD and the final POST, not just before the first.
    replayed = previous[:]
    for slot in new:
        replayed = [prior for prior in replayed
                    if prior > slot - timedelta(hours=1)]
        replayed.append(slot)
    require(current == replayed
            and all((right - left).total_seconds() >= 60
                    for left, right in zip(chronological, chronological[1:]))
            and all(start <= slot <= requested for slot, (requested, _end)
                    in zip(new, sorted(events))), 'item ledger transition differs')
    return count


def _verify_run(root, run_id, queue, *, allow_incomplete=False):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'invalid run ID')
    folder = paths(root) / run_id
    _raw, status = read(folder / 'status.json')
    committed = status.get('phase') in ('finished', 'waiting_capacity')
    require((committed and status.get('error') is None) or
            (allow_incomplete and status.get('phase') in ('running', 'blocked')),
            'blocked or incomplete prior run')
    require(all(status.get(key) is False for key in FLAGS),
            'run status publication claims differ')
    if committed:
        _raw, receipt = read(folder / 'receipt.json')
        require(receipt.get('kind') == 'mca-detail-run-receipt'
                and receipt.get('filesSha256') == inventory(folder)
                and all(receipt.get(key) is False for key in FLAGS),
                'run receipt SHA inventory differs')
    else:
        require(not (folder / 'receipt.json').exists(),
                'incomplete run must not have a run receipt')
    _raw, plan = read(folder / 'plan.json')
    identifiers = status.get('completedIds')
    require(type(plan.get('maxIds')) is int and 1 <= plan['maxIds'] <= 20
            and type(plan.get('maxRequests')) is int and 1 <= plan['maxRequests'] <= 60
            and plan.get('runId') == status.get('runId') == run_id
            and isinstance(identifiers, list) and len(set(identifiers)) == len(identifiers)
            and identifiers == plan['selectedIds'][:len(identifiers)]
            and len(identifiers) <= plan['maxIds'], 'run plan or completed IDs differ')
    item_root = folder / 'items'
    item_names = {path.name for path in item_root.iterdir()}
    allowed = set(identifiers)
    if not committed and len(identifiers) < len(plan['selectedIds']):
        allowed.add(plan['selectedIds'][len(identifiers)])
    require(set(identifiers) <= item_names <= allowed
            and (not committed or item_names == set(identifiers)),
            'incomplete or unknown item folder')
    count = sum(verify_item(item_root / identifier, queue, identifier) for identifier in identifiers)
    require(type(status.get('requestsThisRun')) is int
            and count <= status['requestsThisRun'] <= plan['maxRequests']
            and (not committed or count == status['requestsThisRun']),
            'run request total differs')
    return {**status, 'verified': True, 'runCommitted': committed,
            'verifiedRequestSlots': count}


def salvage_path(root, run_id):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'invalid salvage run ID')
    return safe(paths(root).parent / 'salvages' / f'{run_id}.json')


def verify_salvage(root, run_id, queue):
    """Recheck a separately sealed blocked run without changing its originals."""
    folder = paths(root) / run_id
    if Path(root).resolve() == ROOT:
        require(run_id == ROLLOVER_RUN_ID
                and sha(canonical(inventory(folder))) == ROLLOVER_INVENTORY_SHA,
                'production salvage incident or original inventory differs')
    proof_raw, proof = read(salvage_path(root, run_id))
    required = {'schemaVersion', 'kind', 'runId', 'blockedStatusSha256',
                'planSha256', 'runFilesSha256', 'queueSourceInventorySha256',
                'verifiedIds', 'verifiedRequestSlots', 'candidateReceipt', *FLAGS}
    require(set(proof) == required and proof.get('schemaVersion') == 1
            and proof.get('kind') == 'mca-detail-blocked-run-salvage'
            and proof.get('runId') == run_id
            and all(proof.get(key) is False for key in FLAGS),
            'blocked-run salvage schema or publication claim differs')
    status_raw, status = read(folder / 'status.json')
    plan_raw, plan = read(folder / 'plan.json')
    require(status.get('phase') == 'blocked'
            and status.get('error') == 'RuntimeError: item ledger transition differs'
            and status.get('endedAtUtc') is not None
            and proof['blockedStatusSha256'] == sha(status_raw)
            and proof['planSha256'] == sha(plan_raw)
            and proof['runFilesSha256'] == inventory(folder)
            and proof['queueSourceInventorySha256']
                == plan.get('sourceInventorySha256'),
            'blocked-run originals or source queue differ from salvage')
    prefix = _verify_run(root, run_id, queue, allow_incomplete=True)
    identifiers = prefix['completedIds']
    require(prefix['phase'] == 'blocked'
            and len(identifiers) < len(plan['selectedIds']),
            'blocked run has no salvageable next item')
    identifier = plan['selectedIds'][len(identifiers)]
    item = folder / 'items' / identifier
    require(item.is_dir() and not (item / 'receipt.json').exists(),
            'salvaged item must remain uncommitted in blocked run')
    candidate = proof['candidateReceipt']
    require(isinstance(candidate, dict)
            and candidate.get('institutionId') == identifier
            and candidate.get('endedAtUtc') == status['endedAtUtc']
            and type(candidate.get('requestSlots')) is int,
            'salvage candidate receipt identity or window differs')
    _raw, after = read(item / 'ledger-after.json')
    starts = after.get('requestStartedAtUtc')
    require(isinstance(starts, list)
            and len(starts) >= candidate['requestSlots']
            and candidate.get('startedAtUtc')
                == starts[-candidate['requestSlots']],
            'salvage request window differs from frozen ledger')
    used = verify_item(item, queue, identifier, candidate)
    verified_ids = identifiers + [identifier]
    require(proof['verifiedIds'] == verified_ids
            and proof['verifiedRequestSlots']
                == status['requestsThisRun']
                == prefix['verifiedRequestSlots'] + used,
            'salvage ID prefix or request slots differ')
    return {'phase': 'salvaged', 'runId': run_id,
            'verifiedIds': verified_ids,
            'verifiedRequestSlots': status['requestsThisRun'],
            'attestationSha256': sha(proof_raw), **FLAGS}


def adoption_evidence(root, queue, run_id, identifier, legacy_source=None):
    """Revalidate one frozen new-page detail and its original list page offline."""
    root = Path(root).resolve()
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(identifier) is str and TRANSPORT['ID']['is_supported_id'](identifier),
            'cross-lane adoption identity invalid')
    if root == ROOT:
        require((run_id, identifier) == (CROSS_LANE_RUN, CROSS_LANE_ID),
                'unapproved production cross-lane adoption')
    item = next((entry for entry in queue['items']
                 if entry['institutionId'] == identifier), None)
    require(item is not None and isinstance(item.get('sourcePages'), list)
            and item['sourcePages'], 'adoption ID absent from legacy queue')
    legacy_source = legacy_source or item['sourcePages'][0]
    require(legacy_source in item['sourcePages'], 'adoption legacy source drift')
    folder = safe(root.parent / 'mca-newpage-detail-collection/runs' / run_id)
    plan_raw, plan = read(folder / 'plan.json')
    run_receipt_raw, _run_receipt = read(folder / 'receipt.json')
    selected = plan.get('selectedItems')
    require(isinstance(selected, list) and len(selected) == 1
            and selected[0].get('institutionId') == identifier,
            'adoption frozen run selection differs')
    frozen_queue = {
        'sourceSeedSha256': plan.get('sourceSeedSha256'),
        'sourceFirstPageManifestSha256': plan.get('sourceFirstPageManifestSha256'),
        'legacySourceInventorySha256': plan.get('legacySourceInventorySha256'),
        'items': selected}
    newpage = runpy.run_path(str(PROJECT / 'scripts/run-mca-newpage-detail-collection.py'),
                            run_name='adoption_readonly')
    checked = newpage['_verify_run'](
        root, run_id, frozen_queue, {'items': selected})
    require(checked['runCommitted'] and checked['completedIds'] == [identifier],
            'adoption new-page run incomplete')
    item_folder = folder / 'items' / identifier
    item_receipt_raw, _item_receipt = read(item_folder / 'receipt.json')
    detail_raw, _detail = read(item_folder / f'details/{identifier}.json')
    _source_raw, source = read(item_folder / 'source.json')
    code, page, area_run = (source.get('areaCode'), source.get('pageNumber'),
                            source.get('runId'))
    require(type(code) is str and type(page) is int and page >= 1
            and type(area_run) is str and RUN_ID.fullmatch(area_run),
            'adoption list source identity invalid')
    original = safe(root / 'national-area-page-observations-v1/runs'
                    / area_run / 'pages' / f'area-{code}' / f'{page:05d}.json')
    require(source.get('pagePath') == str(original)
            and source.get('candidateInventorySha256')
                == plan.get('candidateInventorySha256')
            and source.get('sourceSeedSha256') == plan.get('sourceSeedSha256'),
            'adoption frozen page binding differs')
    observed = newpage['AREA']['source_page'](original, page, code)
    require(observed['fileSha256'] == source.get('storedFileSha256')
            and observed['responseSha256'] == source.get('sourceResponseSha256')
            and observed['fetchedAtUtc'] == source.get('fetchedAtUtc')
            and identifier in {row['axbe0001'] for row in observed['data']['records']},
            'adoption original list page differs')
    evidence = {'schemaVersion': 1, 'kind': 'mca-detail-cross-lane-adoption',
                'institutionId': identifier, 'newpageRunId': run_id,
                'newpagePlanSha256': sha(plan_raw),
                'newpageRunReceiptSha256': sha(run_receipt_raw),
                'newpageItemReceiptSha256': sha(item_receipt_raw),
                'newpageDetailSha256': sha(detail_raw),
                'newpageSourcePageSha256': observed['fileSha256'],
                'newpageSourceResponseSha256': observed['responseSha256'],
                'historicalLegacyInventorySha256': plan['legacySourceInventorySha256'],
                'historicalLegacyManifestSha256': plan['sourceFirstPageManifestSha256'],
                'historicalLegacyManifestOriginalRehashed': False,
                'legacySourcePage': legacy_source,
                **FLAGS}
    if root == ROOT:
        require(all(evidence[key] == value for key, value in CROSS_LANE_SHA.items()),
                'production cross-lane frozen evidence differs')
    return evidence


def verified_adoptions(root, queue, *, with_runs=False):
    directory = adoption_paths(root)
    if not directory.exists():
        return {} if with_runs else set()
    require(directory.is_dir(), 'adoption evidence directory invalid')
    files = list(directory.iterdir())
    require(len(files) <= 1 and all(path.is_file() and not path.is_symlink()
                                    and path.suffix == '.json' for path in files),
            'unknown cross-lane adoption evidence')
    adopted = {}
    for path in files:
        _raw, receipt = read(path)
        identifier, run_id = (receipt.get('institutionId'),
                              receipt.get('newpageRunId'))
        require(type(identifier) is str and path.name == f'{identifier}.json'
                and type(run_id) is str
                and receipt.get('historicalLegacyManifestOriginalRehashed') is False,
                'cross-lane adoption receipt invalid')
        moment(receipt.get('adoptedAtUtc'))
        expected = adoption_evidence(root, queue, run_id, identifier,
                                     receipt.get('legacySourcePage'))
        require({key: value for key, value in receipt.items()
                 if key != 'adoptedAtUtc'} == expected,
                'cross-lane adoption receipt drift')
        adopted[identifier] = run_id
    return adopted if with_runs else set(adopted)


def inspect(root, queue, history_loader=None, *, return_adopted=False):
    completed = (history_loader or historical_completed)(root, queue)
    require(isinstance(completed, set)
            and completed <= {item['institutionId'] for item in queue['items']},
            'historical complete IDs differ from queue')
    runs = paths(root)
    if runs.exists():
        for folder in sorted(runs.iterdir()):
            require(folder.is_dir(), 'unknown collection cache entry')
            if salvage_path(root, folder.name).exists():
                additions = set(verify_salvage(root, folder.name, queue)['verifiedIds'])
            else:
                additions = set(_verify_run(root, folder.name, queue)['completedIds'])
            require(not completed & additions, 'duplicate completed ID across runs')
            completed |= additions
    adopted = verified_adoptions(root, queue)
    require(not completed & adopted, 'duplicate completed ID across cross-lane adoption')
    completed |= adopted
    return (completed, adopted) if return_adopted else completed


def check(root=ROOT, *, queue_builder=None, history_loader=None, clock=None):
    root = guard(root, locals() | {'root': None})
    queue = checked_queue(root, queue_builder)
    completed, adopted = inspect(root, queue, history_loader,
                                 return_adopted=True)
    FETCHER['enforce_site_cooldown'](root)
    available = capacity(root, clock)
    return {'phase': 'ready' if available >= 6 else 'waiting_capacity',
            'observedIds': queue['uniqueIdCount'], 'completedIds': len(completed),
            'pendingIds': queue['uniqueIdCount'] - len(completed),
            'crossLaneAdoptedIds': len(adopted),
            'availableHourlySlots': available, **FLAGS}


def adopt_newpage(root=ROOT, run_id=None, identifier=None, *,
                  queue_builder=None, history_loader=None, lockers=None,
                  runtime_observer=None, clock=None):
    """One offline, exclusive handoff; never copy or request detail data."""
    root = guard(root, {'queue_builder': queue_builder,
                        'history_loader': history_loader, 'lockers': lockers,
                        'runtime_observer': runtime_observer, 'clock': clock})
    if root != ROOT:
        require(all(value is not None for value in
                    (queue_builder, history_loader, lockers,
                     runtime_observer, clock)),
                'temporary adoption requires explicit safety dependencies')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(identifier) is str and TRANSPORT['ID']['is_supported_id'](identifier),
            'cross-lane adoption identity invalid')
    quiet_runtime(runtime_observer)
    stage, tree, site = lockers or (
        FETCHER['exclusive_run_lock'], INC['CONTROLLER_LOCK'],
        FETCHER['exclusive_run_lock'])
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        quiet_runtime(runtime_observer)
        queue = checked_queue(root, queue_builder)
        completed = inspect(root, queue, history_loader)
        require(identifier not in completed,
                'duplicate completed ID across cross-lane adoption')
        evidence = adoption_evidence(root, queue, run_id, identifier)
        path = adoption_paths(root) / f'{identifier}.json'
        require(not path.exists(), 'cross-lane adoption already exists')
        path.parent.mkdir(parents=True, exist_ok=True)
        write(path, {**evidence, 'adoptedAtUtc': now(clock).isoformat()})
        require(verified_adoptions(root, queue) == {identifier},
                'cross-lane adoption read-back differs')
        return {'phase': 'adopted', 'institutionId': identifier,
                'newpageRunId': run_id,
                'historicalLegacyManifestOriginalRehashed': False,
                **FLAGS}


def verify_run(root, run_id, *, queue_builder=None, history_loader=None, clock=None):
    guard(root, {'queue_builder': queue_builder, 'history_loader': history_loader, 'clock': clock})
    return _verify_run(Path(root).resolve(), run_id,
                       checked_queue(Path(root), queue_builder), allow_incomplete=True)


def persist_blocked(root, folder, status, primary, *, limiter=None, target=None, clock=None):
    status.update(phase='blocked', error=f'{type(primary).__name__}: {primary}',
                  endedAtUtc=now(clock).isoformat())
    if limiter is not None:
        status['requestsThisRun'] += limiter.requests_started
    try:
        FETCHER['save_json'](folder / 'status.json', status)
    except Exception as write_error:
        raise RuntimeError(f'{status["error"]}; blocked status persistence failed: '
                           f'{type(write_error).__name__}: {write_error}') from write_error
    if limiter is None or target is None:
        return status
    auxiliary_errors = []
    if limiter.requests_started:
        try:
            ledger_raw, ledger = read(root / 'hourly-request-budget.json')
            slots(ledger)
            frozen = target / 'ledger-after.json'
            if frozen.exists():
                require(safe(frozen).read_bytes() == ledger_raw,
                        'ledger-after.json differs from live failure ledger')
            else:
                write_raw(frozen, ledger_raw)
        except Exception as auxiliary:
            auxiliary_errors.append(f'ledger-after freeze: {type(auxiliary).__name__}: {auxiliary}')
    try:
        forbidden = []
        for category in ('clock-events', 'errors'):
            for path in target.joinpath(category).glob('*.json'):
                _raw, diagnostic = read(path)
                if diagnostic.get('httpStatus') in (403, 429):
                    forbidden.append(diagnostic['httpStatus'])
        if forbidden and not limiter.blocked.is_set():
            limiter.trip(f'HTTP {forbidden[0]}; bounded collection stopped')
        if limiter.blocked.is_set():
            FETCHER['save_json'](root / 'rate-limit.json', {
                'reason': limiter.block_reason, 'detectedAtUtc': now(clock).isoformat(),
                'cooldownUntilUtc': limiter.cooldown_until_utc})
    except Exception as auxiliary:
        auxiliary_errors.append(f'cooldown/diagnostic: {type(auxiliary).__name__}: {auxiliary}')
    if auxiliary_errors:
        status['auxiliaryError'] = 'auxiliary recovery failure: ' + '; '.join(auxiliary_errors)
        try:
            FETCHER['save_json'](folder / 'status.json', status)
        except Exception as write_error:
            raise RuntimeError(f'{status["error"]}; {status["auxiliaryError"]}; '
                               f'status persistence failed: {write_error}') from write_error
    return status


def run_batch(root=ROOT, *, run_id, max_ids, max_requests, queue_builder=None,
              history_loader=None, transport=None, limiter_factory=None,
              lockers=None, clock=None, runtime_observer=None):
    root = guard(root, {key: value for key, value in locals().items()
                       if key in ('queue_builder', 'history_loader', 'transport',
                                  'limiter_factory', 'lockers', 'clock',
                                  'runtime_observer')}, running=True)
    require(type(run_id) is str and RUN_ID.fullmatch(run_id), 'invalid bounded run ID')
    require(type(max_ids) is int and 1 <= max_ids <= 20
            and type(max_requests) is int and 1 <= max_requests <= 60,
            'bounded batch limits invalid')
    quiet_runtime(runtime_observer)
    active_locks = lockers or (FETCHER['exclusive_run_lock'], INC['CONTROLLER_LOCK'],
                              FETCHER['exclusive_run_lock'])
    stage, tree, site = active_locks
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        quiet_runtime(runtime_observer)
        queue = checked_queue(root, queue_builder)
        completed = inspect(root, queue, history_loader)
        FETCHER['enforce_site_cooldown'](root)
        capacity(root, clock)
        candidates = sorted((item for item in queue['items']
                             if item['institutionId'] not in completed),
                            key=lambda item: (not bool(re.fullmatch(r'[0-9]{5}', item['institutionId'])),
                                              item['institutionId']))[:max_ids]
        folder = paths(root) / run_id
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': now(clock).isoformat(), 'endedAtUtc': None,
                  'completedIds': [], 'requestsThisRun': 0, 'error': None, **FLAGS}
        created = False
        try:
            folder.parent.mkdir(parents=True, exist_ok=True)
            folder.mkdir(exist_ok=False)
            created = True
            (folder / 'items').mkdir()
            write(folder / 'plan.json', {'schemaVersion': 1, 'runId': run_id,
                  'maxIds': max_ids, 'maxRequests': max_requests,
                  'selectedIds': [item['institutionId'] for item in candidates],
                  'sourceInventorySha256': queue['sourceInventorySha256'],
                  'sourceFirstPageManifestSha256': queue['sourceFirstPageManifestSha256'], **FLAGS})
            write(folder / 'status.json', status)
        except Exception as error:
            if not created:
                raise
            return persist_blocked(root, folder, status, error, clock=clock)
        limiter = None
        try:
            collect = transport or TRANSPORT['bind_fetcher'](FETCHER)
            for item in candidates:
                if max_requests - status['requestsThisRun'] < 6 or capacity(root, clock) < 6:
                    status['phase'] = 'waiting_capacity'
                    break
                require(checked_queue(root, queue_builder) == queue, 'source queue drift before request')
                FETCHER['enforce_site_cooldown'](root)
                quiet_runtime(runtime_observer)
                identifier = item['institutionId']
                target = folder / 'items' / identifier
                target.mkdir(exist_ok=False)
                start = now(clock).isoformat()
                write(target / 'source.json', {**INC['_source_binding'](queue, item),
                      'sourceInventorySha256': queue['sourceInventorySha256']})
                before_raw, _before = read(root / 'hourly-request-budget.json')
                write_raw(target / 'ledger-before.json', before_raw)
                limiter = (limiter_factory or FETCHER['RateLimiter'])(
                    60, 10, 6, root / 'hourly-request-budget.json')
                collect(identifier, target, limiter, 30, 1, preserve_raw=True)
                require(checked_queue(root, queue_builder) == queue, 'source queue drift after request')
                after_raw, _after = read(root / 'hourly-request-budget.json')
                write_raw(target / 'ledger-after.json', after_raw)
                item_receipt = {'schemaVersion': 1,
                      'kind': 'mca-detail-item-receipt', 'institutionId': identifier,
                      'startedAtUtc': start, 'endedAtUtc': now(clock).isoformat(),
                      'requestSlots': limiter.requests_started,
                      'filesSha256': inventory(target), **FLAGS}
                used = verify_item(target, queue, identifier, item_receipt)
                write(target / 'receipt.json', item_receipt)
                require(verify_item(target, queue, identifier) == used,
                        'item receipt read-back differs')
                status['requestsThisRun'] += used
                limiter = None
                status['completedIds'].append(identifier)
                FETCHER['save_json'](folder / 'status.json', status)
            else:
                status['phase'] = 'finished'
        except Exception as error:
            return persist_blocked(root, folder, status, error, limiter=limiter,
                                   target=target if limiter is not None else None,
                                   clock=clock)
        status['endedAtUtc'] = now(clock).isoformat()
        FETCHER['save_json'](folder / 'status.json', status)
        if status['phase'] != 'blocked':
            write(folder / 'receipt.json', {'schemaVersion': 1,
                  'kind': 'mca-detail-run-receipt', 'filesSha256': inventory(folder), **FLAGS})
            return _verify_run(root, run_id, queue)
        return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run', metavar='ID')
    action.add_argument('--adopt-newpage', action='store_true')
    parser.add_argument('--run-id')
    parser.add_argument('--institution-id')
    parser.add_argument('--max-ids', type=int)
    parser.add_argument('--max-requests', type=int)
    args = parser.parse_args(argv)
    try:
        if args.adopt_newpage:
            require(args.run_id is not None and args.institution_id is not None,
                    '--adopt-newpage requires run ID and institution ID')
            result = adopt_newpage(ROOT, args.run_id, args.institution_id)
        elif args.run:
            result = run_batch(run_id=args.run_id, max_ids=args.max_ids, max_requests=args.max_requests)
        else:
            require(args.run_id is None and args.max_ids is None and args.max_requests is None,
                    'run settings require --run')
            result = verify_run(ROOT, args.verify_run) if args.verify_run else check()
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2 if result['phase'] == 'blocked' else 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked', 'error': f'{type(error).__name__}: {error}', **FLAGS}), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
