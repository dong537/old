"""Observe official area list pages in isolated, bounded private runs.

--check and --handoff-preview are read-only. --run is the only network action.
No action promotes an observed page to a national snapshot.
"""

from __future__ import annotations

import argparse
import base64
import copy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_area_pages_first_source')
FETCHER = FIRST['FETCHER']
CORE = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'),
                      run_name='mca_area_pages_safety_primitives')
RUNS_REL = Path('national-area-page-observations-v1/runs')
FIRST_REL = Path('national-area-first-pages-20261119')
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}')
MAX_AREA_PAGES = 5000
CODE = re.compile(r'[0-9]{12}\Z')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
# One-off, byte-pinned reconciliation of five live2 recaptures. Never infer
# that a new legacy/isolated duplicate is safe from this precedent alone.
OVERLAP_ATTESTATION = {
    '370500000000': {
        'isolatedRunId': 'area-20261120-143101',
        'legacyFileSha256': '707bb46991bf9844c9af871a5eb0724f53b8b952fa30c55cf37022f3a4c2f293',
        'isolatedFileSha256': 'ea770582624eadecd6a223bc33a6f4ca8e9e4162e2bc632c3f75c10900beabb1',
        'legacyResponseSha256': 'f4d36d3792ce19e5da82ee473c3662bcfda83a791427f13204d9888cd358aa7f',
        'isolatedResponseSha256': '8a12cd99ecb8b8aa012e9a4ff61114a244f11e4535dc4be54781f8e59efd3599',
        'rowOrderDrift': True,
    },
    '370600000000': {
        'isolatedRunId': 'area-20261120-143505',
        'legacyFileSha256': '999f6d791b714b303501af83a188e657f9831d234fd02423632fe01ad0d4f262',
        'isolatedFileSha256': 'eccaf50ef020f9bbefc879f2bf11b859d73409567f257ea4e24529827de8ad8b',
        'legacyResponseSha256': '89653b137daf05733600ada5b2d2ec41ef6a0e840715f20d03d99552a4ebab32',
        'isolatedResponseSha256': '89653b137daf05733600ada5b2d2ec41ef6a0e840715f20d03d99552a4ebab32',
        'rowOrderDrift': False,
    },
    '370700000000': {
        'isolatedRunId': 'area-20261120-143505',
        'legacyFileSha256': '6778a7feeb31bc7f6d95aa80ee1dac58cd30dcf44eaf60834a4c17753c1f9efb',
        'isolatedFileSha256': 'cee544d19554aa51de9c99b59d95f34656aae3ab463a72cdd60a5d599114afdb',
        'legacyResponseSha256': '830460e66a86309718e2c1b1cffba5a7e31b2eba2f600a5d4c5511e0c716bab8',
        'isolatedResponseSha256': '830460e66a86309718e2c1b1cffba5a7e31b2eba2f600a5d4c5511e0c716bab8',
        'rowOrderDrift': False,
    },
    '370800000000': {
        'isolatedRunId': 'area-20261120-143505',
        'legacyFileSha256': '599b0173a141b28d6b9b9b329a444ceb9eee5face351f7b09ec14c4764b10ec0',
        'isolatedFileSha256': 'ce2f38f57a92b9b565fee6e117de7214e092a9be8dec2b0e5aaf7ecf0022a913',
        'legacyResponseSha256': 'ffe4f512d7b9e9348c09582675a21c0f8ea30d8115ce871035533a6be3c2be5e',
        'isolatedResponseSha256': 'ffe4f512d7b9e9348c09582675a21c0f8ea30d8115ce871035533a6be3c2be5e',
        'rowOrderDrift': False,
    },
    '370900000000': {
        'isolatedRunId': 'area-20261120-143505',
        'legacyFileSha256': '7969c66ede512fd93e05d4ce8bbc06cc05e6ff4bda2ccf173c2344dbc26b1f4d',
        'isolatedFileSha256': '30ad296e59c398c919507ae1d0449b8052211df1647d033a5f3b7ac3e5ee1e9c',
        'legacyResponseSha256': 'be2f6437cd57b041b6093a2b073feb47cd2f9be7199ca1d0512381b3b18880c4',
        'isolatedResponseSha256': 'be2f6437cd57b041b6093a2b073feb47cd2f9be7199ca1d0512381b3b18880c4',
        'rowOrderDrift': False,
    },
}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def inventory_sha(items):
    return sha(json.dumps(items, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')).encode('utf-8'))


def guard(root, *, seed_loader=None):
    root = Path(root).resolve()
    if root == ROOT:
        require(seed_loader is None, 'production source cannot be replaced')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents,
                'test source must be under temporary root')
    return root


def run_folder(root, run_id):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid isolated run ID')
    return CORE['safe'](Path(root) / RUNS_REL / run_id)


def page_key(code, page):
    return f'{code}:{page}'


def page_path(folder, code, page):
    return folder / 'pages' / f'area-{code}' / f'{page:05d}.json'


def verify_wrapper(wrapper, page, code):
    require(type(wrapper) is dict
            and wrapper.get('request') == {
                'url': FETCHER['API_BASE'] + FETCHER['LIST_PATH'],
                'method': 'POST',
                'params': FETCHER['page_params'](page, code, True)},
            'list request provenance differs')
    raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
    require(sha(raw) == wrapper.get('responseSha256')
            and json.loads(raw) == wrapper.get('response'),
            'list original response bytes differ')
    requested = CORE['moment'](wrapper['requestedAtUtc'])
    fetched = CORE['moment'](wrapper['fetchedAtUtc'])
    require(requested <= fetched, 'list request time window differs')
    data = FETCHER['checked_page'](wrapper, page, code, True)
    require(type(data['total']) is int and data['total'] >= 0
            and type(data['size']) is int and data['size'] > 0,
            'list total or size invalid')
    if page == 1:
        require(len(data['records']) == min(data['total'], data['size']),
                'first-page row count differs from reported total')
    return data


def source_page(path, page, code):
    _raw, wrapper = CORE['read'](path)
    data = verify_wrapper(wrapper, page, code)
    return {'path': path, 'fileSha256': sha(path.read_bytes()),
            'responseSha256': wrapper['responseSha256'],
            'fetchedAtUtc': wrapper['fetchedAtUtc'], 'data': data}


def load_sources(root, seed_loader=None):
    root = guard(root, seed_loader=seed_loader)
    seed_path = root / 'national-area-tree-seeds-20261119.json'
    tree_dir = root / 'area-tree-20261119'
    first_dir = root / FIRST_REL
    document, seed_sha = (seed_loader or FIRST['load_verified_seeds'])(
        seed_path, tree_dir)
    seeds = document.get('seeds')
    require(isinstance(seeds, list) and document.get('seedCount') == len(seeds)
            and len({item['sbcode'] for item in seeds}) == len(seeds)
            and all(type(item.get('sbcode')) is str
                    and CODE.fullmatch(item['sbcode']) for item in seeds),
            'official area seed inventory differs')
    legacy = FIRST['scan_cache'](first_dir, seeds, seed_sha)
    manifest_path = first_dir / 'manifest.json'
    if manifest_path.exists():
        actual = FIRST['read_json'](manifest_path)
        expected = FIRST['progress_document'](seed_path, seed_sha,
                                              seeds, legacy)
        actual.pop('auditedAtUtc', None)
        expected.pop('auditedAtUtc', None)
        require(actual == expected, 'legacy first-page manifest differs')
    else:
        require(not legacy, 'legacy first pages lack manifest')
    return root, seeds, seed_sha, legacy


def verify_attested_overlap(root, code, run_id, old, observed, attestation):
    """Allow only the byte-pinned recapture with identical ID-to-field rows."""
    expected = attestation.get(code)
    require(type(expected) is dict and set(expected) == {
        'isolatedRunId', 'legacyFileSha256', 'isolatedFileSha256',
        'legacyResponseSha256', 'isolatedResponseSha256', 'rowOrderDrift'},
        'duplicate isolated page observation')
    require(old['source'] == 'legacy'
            and expected['isolatedRunId'] == run_id
            and old['fileSha256'] == expected['legacyFileSha256']
            and observed['fileSha256'] == expected['isolatedFileSha256']
            and old['responseSha256'] == expected['legacyResponseSha256']
            and observed['responseSha256'] == expected['isolatedResponseSha256'],
            'overlap attestation source or SHA differs')
    before, after = old['data'], observed['data']
    require(before['total'] == after['total']
            and before['size'] == after['size']
            and len(before['records']) == len(after['records']),
            'overlap total or page length differs')

    def keyed(records):
        result = {row['axbe0001']: row for row in records}
        require(len(result) == len(records), 'overlap duplicate institution ID')
        return result

    require(keyed(before['records']) == keyed(after['records']),
            'overlap ID-to-field mapping differs')
    drift = before['records'] != after['records']
    require(drift is expected['rowOrderDrift'],
            'overlap attestation row order differs')
    return {'areaCode': code, 'pageNumber': 1, 'isolatedRunId': run_id,
            'legacyPagePath': old['path'].relative_to(root).as_posix(),
            'isolatedPagePath': observed['path'].relative_to(root).as_posix(),
            'legacyFileSha256': old['fileSha256'],
            'isolatedFileSha256': observed['fileSha256'],
            'legacyResponseSha256': old['responseSha256'],
            'isolatedResponseSha256': observed['responseSha256'],
            'rowOrderDrift': drift}


def scan_runs(root, seeds, seed_sha, legacy, *, overlap_attestation=None,
              attested_overlaps=None):
    """Accept only sealed, byte-checked prior runs; never skip a blocked run."""
    attestation = (OVERLAP_ATTESTATION if overlap_attestation is None
                   else overlap_attestation)
    known_codes = {item['sbcode'] for item in seeds}
    pages = {}
    for code, observation in legacy.items():
        path = root / FIRST_REL / f'area-{code}' / 'pages/00001.json'
        _raw, wrapper = CORE['read'](path, observation['storedFileSha256'])
        pages[(code, 1)] = {
            'path': path, 'fileSha256': observation['storedFileSha256'],
            'responseSha256': observation['sourceResponseSha256'],
            'fetchedAtUtc': wrapper['fetchedAtUtc'],
            'data': wrapper['response']['data'], 'source': 'legacy'}
    runs = root / RUNS_REL
    if not runs.exists():
        return pages
    require(runs.is_dir() and not runs.is_symlink(),
            'isolated run root invalid')
    anchors = []
    for folder in sorted(runs.iterdir()):
        require(folder.is_dir() and not folder.is_symlink()
                and RUN_ID.fullmatch(folder.name),
                'unknown isolated run entry')
        _raw, plan = CORE['read'](folder / 'plan.json')
        _raw, status = CORE['read'](folder / 'status.json')
        _raw, receipt = CORE['read'](folder / 'receipt.json')
        selected = plan.get('selectedPages')
        completed = status.get('completedPages')
        require(plan.get('schemaVersion') == status.get('schemaVersion') == 1
                and plan.get('runId') == status.get('runId') == folder.name
                and plan.get('sourceSeedSha256') == seed_sha
                and plan.get('lane') in ('first', 'followup')
                and type(plan.get('maxPages')) is int
                and 1 <= plan['maxPages'] <= 10
                and type(plan.get('maxRequests')) is int
                and 2 <= plan['maxRequests'] <= 60
                and type(selected) is list and 1 <= len(selected) <= plan['maxPages']
                and type(completed) is list
                and status.get('phase') in ('finished', 'yielded')
                and status.get('error') is None
                and type(status.get('requestsThisRun')) is int
                and 0 <= status['requestsThisRun'] <= plan['maxRequests']
                and all(status.get(key) is False
                        and plan.get(key) is False for key in FLAGS),
                'isolated run plan or status differs')
        tasks = []
        for task in selected:
            require(type(task) is dict and set(task) == {
                'areaCode', 'pageNumber', 'firstPageSha256'},
                    'isolated page task schema differs')
            code, page = task['areaCode'], task['pageNumber']
            require(type(code) is str and code in known_codes
                    and type(page) is int and 1 <= page <= MAX_AREA_PAGES
                    and ((plan['lane'] == 'first' and page == 1
                          and task['firstPageSha256'] is None)
                         or (plan['lane'] == 'followup' and page > 1
                             and type(task['firstPageSha256']) is str)),
                    'isolated page task invalid')
            tasks.append(page_key(code, page))
        require(len(set(tasks)) == len(tasks)
                and completed == tasks[:len(completed)]
                and (status['phase'] != 'finished'
                     or len(completed) == len(tasks)),
                'isolated completed page prefix differs')
        expected_files = {'plan.json', 'status.json'}
        run_overlaps = []
        for task in selected[:len(completed)]:
            code, page = task['areaCode'], task['pageNumber']
            relative = f'pages/area-{code}/{page:05d}.json'
            expected_files.add(relative)
            observed = {**source_page(folder / relative, page, code),
                        'source': folder.name}
            if (code, page) in pages:
                require(page == 1 and pages[(code, page)]['source'] == 'legacy',
                        'duplicate isolated page observation')
                run_overlaps.append(verify_attested_overlap(
                    root, code, folder.name, pages[(code, page)],
                    observed, attestation))
            else:
                pages[(code, page)] = observed
            if page > 1:
                anchors.append((code, task['firstPageSha256']))
        inventory = CORE['inventory'](folder)
        require(set(inventory) == expected_files
                and receipt.get('kind') == 'mca-area-pages-run-receipt'
                and receipt.get('runId') == folder.name
                and receipt.get('filesSha256') == inventory
                and all(receipt.get(key) is False for key in FLAGS),
                'isolated run receipt or file inventory differs')
        if attested_overlaps is not None:
            attested_overlaps.extend(run_overlaps)
    for code, expected_sha in anchors:
        require((code, 1) in pages
                and pages[(code, 1)]['fileSha256'] == expected_sha,
                'followup first-page source changed')
    return pages


def progress(seeds, seed_sha, pages, *, attested_overlaps=()):
    first_count = sum((seed['sbcode'], 1) in pages for seed in seeds)
    followup_count = sum(page > 1 for _code, page in pages)
    pending_followup = 0
    total_drift = 0
    duplicate_areas = 0
    page_length_areas = 0
    oversized = []
    for seed in seeds:
        code = seed['sbcode']
        first = pages.get((code, 1))
        if first is None:
            continue
        baseline = first['data']
        observed = [(page, item['data']) for (area, page), item in pages.items()
                    if area == code]
        target = max(1, *(math.ceil(data['total'] / data['size'])
                          for _page, data in observed))
        pending_followup += sum((code, page) not in pages
                                for page in range(2, min(target, MAX_AREA_PAGES) + 1))
        if target > MAX_AREA_PAGES:
            oversized.append(code)
        seen = set()
        duplicates = False
        lengths = False
        for page, data in sorted(observed):
            if len(data['records']) != min(baseline['size'], max(
                    0, baseline['total'] - (page - 1) * baseline['size'])):
                lengths = True
            for row in data['records']:
                identifier = row['axbe0001']
                if identifier in seen:
                    duplicates = True
                seen.add(identifier)
        total_drift += any(data['total'] != baseline['total']
                           or data['size'] != baseline['size']
                           for _page, data in observed)
        duplicate_areas += duplicates
        page_length_areas += lengths
    return {'phase': 'ready', 'sourceSeedSha256': seed_sha,
            'seedCount': len(seeds), 'observedFirstPages': first_count,
            'pendingFirstPages': len(seeds) - first_count,
            'observedFollowupPages': followup_count,
            'pendingFollowupPages': pending_followup,
            'totalOrSizeDriftAreas': total_drift,
            'duplicateIdAreas': duplicate_areas,
            'pageLengthIssueAreas': page_length_areas,
            'overLimitAreaCodes': oversized,
            'attestedOverlaps': list(attested_overlaps), **FLAGS}


def choose_pages(lane, seeds, pages, max_pages):
    tasks = []
    for seed in seeds:
        code = seed['sbcode']
        first = pages.get((code, 1))
        if lane == 'first':
            if first is None:
                tasks.append({'areaCode': code, 'pageNumber': 1,
                              'firstPageSha256': None})
        elif first is not None:
            observed = [item['data'] for (area, _page), item in pages.items()
                        if area == code]
            target = max(1, *(math.ceil(item['total'] / item['size'])
                               for item in observed))
            if target <= MAX_AREA_PAGES:
                for page in range(2, target + 1):
                    if (code, page) not in pages:
                        tasks.append({'areaCode': code, 'pageNumber': page,
                                      'firstPageSha256': first['fileSha256']})
                        if len(tasks) == max_pages:
                            return tasks
        if len(tasks) == max_pages:
            break
    return tasks


def check(root=ROOT, *, seed_loader=None, overlap_attestation=None):
    root = guard(root, seed_loader=seed_loader)
    require(root != ROOT or overlap_attestation is None,
            'production overlap attestation cannot be replaced')
    root, seeds, seed_sha, legacy = load_sources(root, seed_loader)
    overlaps = []
    pages = scan_runs(root, seeds, seed_sha, legacy,
                      overlap_attestation=overlap_attestation,
                      attested_overlaps=overlaps)
    return progress(seeds, seed_sha, pages, attested_overlaps=overlaps)


def handoff_preview(root=ROOT, *, seed_loader=None, legacy_queue_builder=None):
    """Build an in-memory candidate delta without changing the V6 detail queue."""
    root = guard(root, seed_loader=seed_loader)
    if root == ROOT:
        require(legacy_queue_builder is None,
                'production queue source cannot be replaced')
    else:
        require(seed_loader is not None and legacy_queue_builder is not None,
                'temporary preview requires explicit source dependencies')
    root, seeds, seed_sha, legacy = load_sources(root, seed_loader)
    old_queue = CORE['checked_queue'](root, legacy_queue_builder)
    manifest_path = root / FIRST_REL / 'manifest.json'
    require(old_queue.get('sourceSeedSha256') == seed_sha
            and old_queue.get('completedAreaCount') == len(legacy)
            and old_queue.get('sourceFirstPageManifestSha256')
                == sha(manifest_path.read_bytes()),
            'legacy queue seed or manifest SHA differs')
    require(old_queue.get('sourceInventorySha256')
            == inventory_sha(old_queue['items']),
            'legacy queue item inventory SHA differs')
    for item in old_queue['items']:
        for source in item['sourcePages']:
            code = source['areaCode']
            observation = legacy.get(code)
            require(observation is not None and source == {
                'areaCode': code, 'pageNumber': 1,
                'pagePath': str(root / FIRST_REL / f'area-{code}'
                                / 'pages/00001.json'),
                'storedFileSha256': observation['storedFileSha256'],
                'sourceResponseSha256': observation['sourceResponseSha256'],
                'fetchedAtUtc': observation['fetchedAtUtc']},
                'legacy queue source page differs')
    pages = scan_runs(root, seeds, seed_sha, legacy)
    old_ids = {item['institutionId'] for item in old_queue['items']}
    observations = {}
    new_pages = 0
    new_rows = 0
    for (code, page), observed in sorted(pages.items()):
        if observed['source'] == 'legacy':
            continue
        new_pages += 1
        source = {'runId': observed['source'],
                  'areaCode': code, 'pageNumber': page,
                  'pagePath': str(observed['path']),
                  'storedFileSha256': observed['fileSha256'],
                  'sourceResponseSha256': observed['responseSha256'],
                  'fetchedAtUtc': observed['fetchedAtUtc']}
        for row in observed['data']['records']:
            new_rows += 1
            identifier = row['axbe0001']
            candidate = observations.setdefault(identifier, {
                'institutionId': identifier, 'observedPages': []})
            if source not in candidate['observedPages']:
                candidate['observedPages'].append(source.copy())
    new_candidates = [observations[key] for key in sorted(observations)
                      if key not in old_ids]
    overlaps = [observations[key] for key in sorted(observations)
                if key in old_ids]
    _root, current_seeds, current_sha, current_legacy = load_sources(
        root, seed_loader)
    current_pages = scan_runs(root, current_seeds, current_sha, current_legacy)
    require(current_sha == seed_sha and current_seeds == seeds
            and current_legacy == legacy
            and old_queue['sourceFirstPageManifestSha256']
                == sha(manifest_path.read_bytes())
            and {(code, page): item['fileSha256']
                 for (code, page), item in current_pages.items()}
                == {(code, page): item['fileSha256']
                    for (code, page), item in pages.items()},
            'handoff preview source changed during scan')
    summary = {
        'phase': 'preview', 'sourceSeedSha256': seed_sha,
        'legacyFirstPageManifestSha256': old_queue['sourceFirstPageManifestSha256'],
        'legacySourceInventorySha256': old_queue['sourceInventorySha256'],
        'legacyUniqueIdCount': old_queue['uniqueIdCount'],
        'newObservedPageCount': new_pages, 'newObservationRows': new_rows,
        'newCandidateIdCount': len(new_candidates),
        'overlapIdCount': len(overlaps),
        'newCandidateInventorySha256': inventory_sha(new_candidates),
        'overlapObservationInventorySha256': inventory_sha(overlaps),
        **FLAGS}
    return {'schemaVersion': 1,
            'scope': 'private-area-page-detail-candidate-preview-only',
            'legacyQueue': old_queue, 'newCandidates': new_candidates,
            'overlapObservations': overlaps, 'summary': summary, **FLAGS}


def run_batch(root=ROOT, *, run_id, lane, max_pages=5, max_requests=12,
              seed_loader=None, transport=None, limiter_factory=None,
              lockers=None, runtime_observer=None):
    """Serially collect one immutable, bounded list-page observation batch."""
    root = guard(root, seed_loader=seed_loader)
    replacements = (seed_loader, transport, limiter_factory, lockers,
                    runtime_observer)
    if root == ROOT:
        require(all(item is None for item in replacements),
                'production run cannot replace safety dependencies')
    else:
        require(all(item is not None for item in replacements),
                'temporary run requires fake transport and safety dependencies')
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and lane in ('first', 'followup')
            and type(max_pages) is int and 1 <= max_pages <= 10
            and type(max_requests) is int and 2 <= max_requests <= 60,
            'invalid bounded area-page run settings')
    CORE['quiet_runtime'](runtime_observer)
    active_locks = lockers or (FETCHER['exclusive_run_lock'],
                               CORE['INC']['CONTROLLER_LOCK'],
                               FETCHER['exclusive_run_lock'])
    stage, tree, site = active_locks
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        CORE['quiet_runtime'](runtime_observer)
        root, seeds, seed_sha, legacy = load_sources(root, seed_loader)
        pages = scan_runs(root, seeds, seed_sha, legacy)
        FETCHER['enforce_site_cooldown'](root)
        FIRST['require_hourly_ledger'](root)
        selected = choose_pages(lane, seeds, pages, max_pages)
        if not selected:
            return {**progress(seeds, seed_sha, pages), 'phase': 'idle',
                    'runId': run_id, 'lane': lane}
        available = CORE['capacity'](root)
        if available < 2:
            return {'phase': 'waiting_capacity', 'runId': run_id,
                    'availableHourlySlots': available, **FLAGS}
        folder = run_folder(root, run_id)
        folder.mkdir(parents=True, exist_ok=False)
        plan = {'schemaVersion': 1, 'runId': run_id, 'lane': lane,
                'sourceSeedSha256': seed_sha, 'selectedPages': selected,
                'maxPages': max_pages, 'maxRequests': max_requests, **FLAGS}
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': datetime.now(timezone.utc).isoformat(),
                  'endedAtUtc': None, 'completedPages': [],
                  'requestsThisRun': 0, 'requestBudgetReached': False,
                  'error': None, **FLAGS}
        CORE['write'](folder / 'plan.json', plan)
        CORE['write'](folder / 'status.json', status)
        limiter = None
        try:
            limiter = (limiter_factory or FETCHER['RateLimiter'])(
                60, 10, max_requests, root / 'hourly-request-budget.json')
            for task in selected:
                if (max_requests - limiter.requests_started < 2
                        or CORE['capacity'](root) < 2):
                    status['phase'] = 'yielded'
                    status['requestBudgetReached'] = True
                    break
                CORE['quiet_runtime'](runtime_observer)
                FETCHER['enforce_site_cooldown'](root)
                _root, current_seeds, current_sha, current_legacy = load_sources(
                    root, seed_loader)
                require(current_sha == seed_sha and current_seeds == seeds
                        and current_legacy == legacy,
                        'official page source changed before request')
                code, page = task['areaCode'], task['pageNumber']
                if page > 1:
                    anchor = pages[(code, 1)]['path']
                    require(sha(anchor.read_bytes()) == task['firstPageSha256'],
                            'followup first-page source changed before request')
                if transport is None:
                    wrapper = FETCHER['request_json'](
                        FETCHER['LIST_PATH'],
                        FETCHER['page_params'](page, code, True),
                        limiter, 30, 1, preserve_raw=True)
                else:
                    wrapper = transport(page, code, limiter)
                saved = page_path(folder, code, page)
                CORE['write'](saved, wrapper)
                verify_wrapper(wrapper, page, code)
                _root, current_seeds, current_sha, current_legacy = load_sources(
                    root, seed_loader)
                require(current_sha == seed_sha and current_seeds == seeds
                        and current_legacy == legacy,
                        'official page source changed after request')
                status['completedPages'].append(page_key(code, page))
                status['requestsThisRun'] = limiter.requests_started
                FETCHER['save_json'](folder / 'status.json', status)
            if status['phase'] == 'running':
                status['phase'] = 'finished'
        except FETCHER['BudgetExhausted']:
            status['phase'] = 'yielded'
            status['requestBudgetReached'] = True
        except Exception as error:
            status['phase'] = 'blocked'
            status['error'] = f'{type(error).__name__}: {error}'
        status['endedAtUtc'] = datetime.now(timezone.utc).isoformat()
        status['requestsThisRun'] = limiter.requests_started if limiter else 0
        status['requestBudgetReached'] = (
            status['requestBudgetReached']
            or (limiter.exhausted.is_set() if limiter else False))
        if limiter is not None and limiter.blocked.is_set():
            FETCHER['save_json'](root / 'rate-limit.json', {
                'reason': limiter.block_reason,
                'detectedAtUtc': datetime.now(timezone.utc).isoformat(),
                'cooldownUntilUtc': limiter.cooldown_until_utc})
        FETCHER['save_json'](folder / 'status.json', status)
        if status['phase'] != 'blocked':
            CORE['write'](folder / 'receipt.json', {
                'schemaVersion': 1, 'kind': 'mca-area-pages-run-receipt',
                'runId': run_id,
                'filesSha256': CORE['inventory'](folder), **FLAGS})
            scan_runs(root, seeds, seed_sha, legacy)
        return status


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--check', action='store_true')
    actions.add_argument('--run', action='store_true')
    actions.add_argument('--handoff-preview', action='store_true')
    parser.add_argument('--run-id')
    parser.add_argument('--lane', choices=('first', 'followup'))
    parser.add_argument('--max-pages', type=int, default=5)
    parser.add_argument('--max-requests', type=int, default=12)
    args = parser.parse_args(argv)
    try:
        if args.run:
            require(args.run_id is not None and args.lane is not None,
                    '--run requires --run-id and --lane')
            result = run_batch(run_id=args.run_id, lane=args.lane,
                               max_pages=args.max_pages,
                               max_requests=args.max_requests)
        else:
            require(args.run_id is None and args.lane is None
                    and args.max_pages == 5 and args.max_requests == 12,
                    'run settings require --run')
            result = handoff_preview() if args.handoff_preview else check()
        visible = result['summary'] if args.handoff_preview else result
        print(json.dumps(visible, ensure_ascii=False), flush=True)
        if visible['phase'] in ('ready', 'preview', 'finished', 'idle'):
            return 0
        if visible['phase'] in ('waiting_capacity', 'yielded'):
            return 3
        return 2
    except Exception as error:
        result = {'phase': 'blocked', **FLAGS}
        if args.handoff_preview:
            result['errorType'] = type(error).__name__
        else:
            result['error'] = f'{type(error).__name__}: {error}'
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
