"""Bounded private details for IDs found only in sealed new area pages.

No network operation occurs on import. Existing observed-first-page detail runs
remain in their original namespace and validation path.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
CORE = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'))
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'))
FLAGS = {'nationalComplete': False, 'snapshotVerified': False, 'publishable': False}
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}\Z')


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def candidate_queue(preview):
    """Freeze only IDs absent from the unmodified legacy detail queue."""
    require(isinstance(preview, dict)
            and preview.get('schemaVersion') == 1
            and preview.get('scope') == 'private-area-page-detail-candidate-preview-only'
            and all(preview.get(key) is False for key in FLAGS),
            'new-page candidate preview contract differs')
    summary = preview.get('summary')
    legacy = preview.get('legacyQueue')
    candidates = preview.get('newCandidates')
    require(isinstance(summary, dict) and isinstance(legacy, dict)
            and isinstance(candidates, list)
            and summary.get('phase') == 'preview'
            and summary.get('newCandidateIdCount') == len(candidates)
            and summary.get('newCandidateInventorySha256')
                == AREA['inventory_sha'](candidates)
            and summary.get('legacySourceInventorySha256')
                == legacy.get('sourceInventorySha256'),
            'new-page candidate inventory differs')
    legacy_ids = {item['institutionId'] for item in legacy['items']}
    identifiers = [item.get('institutionId') for item in candidates]
    overlaps = preview.get('overlapObservations', [])
    overlap_ids = ([item.get('institutionId') for item in overlaps]
                   if isinstance(overlaps, list) else [])
    require(identifiers == sorted(set(identifiers))
            and not legacy_ids.intersection(identifiers)
            and isinstance(overlaps, list)
            and overlap_ids == sorted(set(overlap_ids))
            and set(overlap_ids) <= legacy_ids
            and not set(overlap_ids).intersection(identifiers)
            and all(isinstance(item.get('observedPages'), list)
                    and item['observedPages'] for item in overlaps)
            and all(CORE['TRANSPORT']['ID']['is_supported_id'](value)
                    for value in identifiers)
            and all(isinstance(item.get('observedPages'), list)
                    and item['observedPages'] for item in candidates),
            'new-page candidate ID or source conflict')
    items = [{'institutionId': item['institutionId'],
              'sourcePages': copy.deepcopy(item['observedPages']),
              'listCoverageVerified': False}
             for item in candidates]
    return {'schemaVersion': 1,
            'scope': 'sealed-new-area-page-observed-ids-only',
            'sourceSeedSha256': legacy['sourceSeedSha256'],
            'sourceFirstPageManifestSha256': legacy['sourceFirstPageManifestSha256'],
            'legacySourceInventorySha256': legacy['sourceInventorySha256'],
            'sourceInventorySha256': summary['newCandidateInventorySha256'],
            'uniqueIdCount': len(items), 'items': items, **FLAGS}


def observed_sources(preview):
    """Include attested overlaps when a once-new ID enters the legacy queue."""
    items = preview['newCandidates'] + preview.get('overlapObservations', [])
    return {'items': [{'institutionId': item['institutionId'],
                       'sourcePages': item['observedPages']} for item in items]}


def require_frozen_sources(selected, current_queue, adopted_runs=None, *,
                           run_id=None):
    """Allow later pages to add observations, never alter frozen provenance."""
    by_id = {item['institutionId']: item for item in current_queue['items']}
    require(len(by_id) == len(current_queue['items']),
            'current candidate source ID conflict')
    for item in selected:
        current = by_id.get(item['institutionId'])
        if (current is None and adopted_runs is not None
                and adopted_runs.get(item['institutionId']) == run_id):
            # An independently verified cross-lane receipt retains the frozen
            # isolated-page original after that page is promoted to legacy.
            continue
        require(current is not None
                and isinstance(item.get('sourcePages'), list)
                and item['sourcePages']
                and all(source in current['sourcePages']
                        for source in item['sourcePages']),
                'frozen candidate source differs')


def guard(root, replacements, *, running=False):
    CORE['safe'](root)
    root = Path(root).resolve()
    if root == ROOT:
        require(all(value is None for value in replacements.values()),
                'production new-page details cannot replace safety dependencies')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents,
                'test new-page source must be temporary')
        if running:
            require(all(value is not None for value in replacements.values()),
                    'temporary run requires fake transport and safety dependencies')
    return root


def paths(root):
    return CORE['safe'](Path(root).parent / 'mca-newpage-detail-collection/runs')


def checked_queue(root, preview_builder=None):
    preview = (preview_builder or AREA['handoff_preview'])(root)
    return candidate_queue(preview)


def checked_legacy(root, legacy_checker=None):
    value = (legacy_checker or CORE['check'])(root)
    require(isinstance(value, dict)
            and value.get('phase') in ('ready', 'waiting_capacity')
            and all(value.get(key) is False for key in FLAGS),
            'legacy detail history or shared budget invalid')
    return value


def _verify_run(root, run_id, current_queue, current_sources=None,
                *, allow_incomplete=False, adopted_runs=None):
    require(type(run_id) is str and RUN_ID.fullmatch(run_id),
            'invalid new-page detail run ID')
    folder = paths(root) / run_id
    _raw, status = CORE['read'](folder / 'status.json')
    committed = status.get('phase') in ('finished', 'waiting_capacity')
    require((committed and status.get('error') is None)
            or (allow_incomplete and status.get('phase') in ('running', 'blocked')),
            'blocked or incomplete new-page detail run')
    require(all(status.get(key) is False for key in FLAGS),
            'new-page detail status publication claim differs')
    if committed:
        _raw, receipt = CORE['read'](folder / 'receipt.json')
        require(receipt.get('kind') == 'mca-newpage-detail-run-receipt'
                and receipt.get('runId') == run_id
                and receipt.get('filesSha256') == CORE['inventory'](folder)
                and all(receipt.get(key) is False for key in FLAGS),
                'new-page detail run receipt differs')
    else:
        require(not (folder / 'receipt.json').exists(),
                'incomplete new-page run has receipt')
    _raw, plan = CORE['read'](folder / 'plan.json')
    selected = plan.get('selectedItems')
    identifiers = status.get('completedIds')
    selected_ids = ([item.get('institutionId') for item in selected]
                    if isinstance(selected, list) else [])
    require(plan.get('schemaVersion') == 1
            and plan.get('kind') == 'mca-newpage-detail-plan'
            and plan.get('runId') == status.get('runId') == run_id
            and type(plan.get('maxIds')) is int and 1 <= plan['maxIds'] <= 20
            and type(plan.get('maxRequests')) is int and 6 <= plan['maxRequests'] <= 60
            and isinstance(selected, list)
            and 0 < len(selected) <= plan['maxIds']
            and all(isinstance(value, str) for value in selected_ids)
            and selected_ids == sorted(set(selected_ids))
            and plan.get('selectedItemsSha256') == AREA['inventory_sha'](selected)
            and isinstance(identifiers, list)
            and identifiers == selected_ids[:len(identifiers)]
            and len(identifiers) <= len(selected)
            and plan.get('sourceSeedSha256') == current_queue['sourceSeedSha256']
            and isinstance(plan.get('sourceFirstPageManifestSha256'), str)
            and isinstance(plan.get('legacySourceInventorySha256'), str)
            and isinstance(plan.get('candidateInventorySha256'), str)
            and all(plan.get(key) is False for key in FLAGS),
            'new-page detail plan or completed prefix differs')
    require_frozen_sources(selected, current_sources or current_queue,
                           adopted_runs, run_id=run_id)
    mini_queue = {'sourceSeedSha256': plan['sourceSeedSha256'],
                  'sourceFirstPageManifestSha256':
                      plan['sourceFirstPageManifestSha256'],
                  'items': selected}
    item_root = folder / 'items'
    names = {path.name for path in item_root.iterdir()}
    allowed = set(identifiers)
    if not committed and len(identifiers) < len(selected):
        allowed.add(selected[len(identifiers)]['institutionId'])
    require(set(identifiers) <= names <= allowed
            and (not committed or names == set(identifiers)),
            'new-page detail item folders differ')
    count = sum(CORE['verify_item'](item_root / identifier, mini_queue,
                                    identifier) for identifier in identifiers)
    require(type(status.get('requestsThisRun')) is int
            and count <= status['requestsThisRun'] <= plan['maxRequests']
            and (not committed or count == status['requestsThisRun']),
            'new-page detail request slots differ')
    return {**status, 'verified': True, 'runCommitted': committed,
            'verifiedRequestSlots': count,
            'legacyManifestOriginalReverified':
                plan['sourceFirstPageManifestSha256']
                == current_queue['sourceFirstPageManifestSha256']}


def inspect(root, queue, sources=None, adopted_runs=None):
    completed = set()
    runs = paths(root)
    if runs.exists():
        for folder in sorted(runs.iterdir()):
            require(folder.is_dir() and not folder.is_symlink()
                    and RUN_ID.fullmatch(folder.name),
                    'unknown new-page detail cache entry')
            checked = _verify_run(root, folder.name, queue, sources,
                                  adopted_runs=adopted_runs)
            additions = set(checked['completedIds'])
            require(not completed.intersection(additions),
                    'duplicate new-page detail ID across runs')
            completed.update(additions)
    return completed


def check(root=ROOT, *, preview_builder=None, legacy_checker=None, clock=None):
    root = guard(root, {'preview_builder': preview_builder,
                        'legacy_checker': legacy_checker, 'clock': clock})
    checked_legacy(root, legacy_checker)
    preview = (preview_builder or AREA['handoff_preview'])(root)
    queue = candidate_queue(preview)
    adopted = CORE['verified_adoptions'](root, preview['legacyQueue'],
                                         with_runs=True)
    completed = inspect(root, queue, observed_sources(preview), adopted)
    current = completed & {item['institutionId'] for item in queue['items']}
    CORE['FETCHER']['enforce_site_cooldown'](root)
    available = CORE['capacity'](root, clock)
    return {'phase': 'ready' if available >= 6 else 'waiting_capacity',
            'observedIds': queue['uniqueIdCount'],
            'completedIds': len(current),
            'pendingIds': queue['uniqueIdCount'] - len(current),
            'historicalCompletedIds': len(completed - current),
            'availableHourlySlots': available,
            'candidateInventorySha256': queue['sourceInventorySha256'],
            **FLAGS}


def verify_run(root, run_id, *, preview_builder=None):
    root = guard(root, {'preview_builder': preview_builder})
    preview = (preview_builder or AREA['handoff_preview'])(root)
    queue = candidate_queue(preview)
    adopted = CORE['verified_adoptions'](root, preview['legacyQueue'],
                                         with_runs=True)
    return _verify_run(root, run_id, queue, observed_sources(preview),
                       allow_incomplete=True, adopted_runs=adopted)


def run_batch(root=ROOT, *, run_id, max_ids=1, max_requests=6,
              preview_builder=None, legacy_checker=None, transport=None,
              limiter_factory=None, lockers=None, clock=None,
              runtime_observer=None):
    replacements = {'preview_builder': preview_builder,
                    'legacy_checker': legacy_checker, 'transport': transport,
                    'limiter_factory': limiter_factory, 'lockers': lockers,
                    'clock': clock, 'runtime_observer': runtime_observer}
    root = guard(root, replacements, running=True)
    require(type(run_id) is str and RUN_ID.fullmatch(run_id)
            and type(max_ids) is int and 1 <= max_ids <= 20
            and type(max_requests) is int and 6 <= max_requests <= 60,
            'invalid new-page detail batch limits')
    CORE['quiet_runtime'](runtime_observer)
    stage, tree, site = lockers or (
        CORE['FETCHER']['exclusive_run_lock'], CORE['INC']['CONTROLLER_LOCK'],
        CORE['FETCHER']['exclusive_run_lock'])
    with stage(root / 'batch-runs/stage-handoff-lock'):
      with tree(root / 'batch-runs'):
       with site(root):
        CORE['quiet_runtime'](runtime_observer)
        checked_legacy(root, legacy_checker)
        preview = (preview_builder or AREA['handoff_preview'])(root)
        queue = candidate_queue(preview)
        adopted = CORE['verified_adoptions'](root, preview['legacyQueue'],
                                             with_runs=True)
        completed = inspect(root, queue, observed_sources(preview), adopted)
        CORE['FETCHER']['enforce_site_cooldown'](root)
        CORE['capacity'](root, clock)
        selected = [item for item in queue['items']
                    if item['institutionId'] not in completed][:max_ids]
        if not selected:
            return {**check(root, preview_builder=preview_builder,
                            legacy_checker=legacy_checker, clock=clock),
                    'phase': 'idle', 'runId': run_id}
        folder = paths(root) / run_id
        folder.parent.mkdir(parents=True, exist_ok=True)
        folder.mkdir(exist_ok=False)
        (folder / 'items').mkdir()
        plan = {'schemaVersion': 1, 'kind': 'mca-newpage-detail-plan',
                'runId': run_id, 'maxIds': max_ids,
                'maxRequests': max_requests,
                'sourceSeedSha256': queue['sourceSeedSha256'],
                'sourceFirstPageManifestSha256':
                    queue['sourceFirstPageManifestSha256'],
                'legacySourceInventorySha256':
                    queue['legacySourceInventorySha256'],
                'candidateInventorySha256': queue['sourceInventorySha256'],
                'selectedItems': selected,
                'selectedItemsSha256': AREA['inventory_sha'](selected), **FLAGS}
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
                  'startedAtUtc': CORE['now'](clock).isoformat(),
                  'endedAtUtc': None, 'completedIds': [],
                  'requestsThisRun': 0, 'error': None, **FLAGS}
        try:
            CORE['write'](folder / 'plan.json', plan)
            CORE['write'](folder / 'status.json', status)
        except Exception as error:
            return CORE['persist_blocked'](root, folder, status, error,
                                           clock=clock)
        limiter = None
        target = None
        try:
            collect = transport or CORE['TRANSPORT']['bind_fetcher'](CORE['FETCHER'])
            for item in selected:
                if (max_requests - status['requestsThisRun'] < 6
                        or CORE['capacity'](root, clock) < 6):
                    status['phase'] = 'waiting_capacity'
                    break
                require(checked_queue(root, preview_builder) == queue,
                        'new-page candidate source drift before request')
                checked_legacy(root, legacy_checker)
                CORE['FETCHER']['enforce_site_cooldown'](root)
                CORE['quiet_runtime'](runtime_observer)
                identifier = item['institutionId']
                target = folder / 'items' / identifier
                target.mkdir(exist_ok=False)
                start = CORE['now'](clock).isoformat()
                source = item['sourcePages'][0]
                CORE['write'](target / 'source.json', {
                    'schemaVersion': 1, 'institutionId': identifier,
                    'sourceSeedSha256': queue['sourceSeedSha256'],
                    'candidateInventorySha256': queue['sourceInventorySha256'],
                    **source, 'attestedAtUtc': start})
                before_raw, _before = CORE['read'](root / 'hourly-request-budget.json')
                CORE['write_raw'](target / 'ledger-before.json', before_raw)
                limiter = (limiter_factory or CORE['FETCHER']['RateLimiter'])(
                    60, 10, 6, root / 'hourly-request-budget.json')
                collect(identifier, target, limiter, 30, 1, preserve_raw=True)
                require(checked_queue(root, preview_builder) == queue,
                        'new-page candidate source drift after request')
                checked_legacy(root, legacy_checker)
                after_raw, _after = CORE['read'](root / 'hourly-request-budget.json')
                CORE['write_raw'](target / 'ledger-after.json', after_raw)
                item_receipt = {'schemaVersion': 1,
                    'kind': 'mca-detail-item-receipt',
                    'institutionId': identifier, 'startedAtUtc': start,
                    'endedAtUtc': CORE['now'](clock).isoformat(),
                    'requestSlots': limiter.requests_started,
                    'filesSha256': CORE['inventory'](target), **FLAGS}
                used = CORE['verify_item'](target, queue, identifier,
                                           item_receipt)
                CORE['write'](target / 'receipt.json', item_receipt)
                require(CORE['verify_item'](target, queue, identifier) == used,
                        'new-page detail item read-back differs')
                status['requestsThisRun'] += used
                limiter = None
                status['completedIds'].append(identifier)
                CORE['FETCHER']['save_json'](folder / 'status.json', status)
            else:
                status['phase'] = 'finished'
        except Exception as error:
            return CORE['persist_blocked'](root, folder, status, error,
                                           limiter=limiter,
                                           target=target if limiter is not None else None,
                                           clock=clock)
        status['endedAtUtc'] = CORE['now'](clock).isoformat()
        CORE['FETCHER']['save_json'](folder / 'status.json', status)
        CORE['write'](folder / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-newpage-detail-run-receipt',
            'runId': run_id, 'filesSha256': CORE['inventory'](folder),
            **FLAGS})
        return _verify_run(root, run_id, queue, observed_sources(preview),
                           adopted_runs=adopted)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    action.add_argument('--verify-run', metavar='ID')
    parser.add_argument('--run-id')
    parser.add_argument('--max-ids', type=int, default=1)
    parser.add_argument('--max-requests', type=int, default=6)
    args = parser.parse_args(argv)
    try:
        if args.run:
            require(args.run_id is not None, '--run requires run ID')
            result = run_batch(run_id=args.run_id,
                               max_ids=args.max_ids,
                               max_requests=args.max_requests)
        elif args.verify_run:
            require(args.run_id is None, 'run ID requires --run')
            result = verify_run(ROOT, args.verify_run)
        else:
            require(args.run_id is None, 'run ID requires --run')
            result = check()
        visible = {key: value for key, value in result.items()
                   if key not in ('completedIds', 'error')}
        visible['completedCount'] = len(result['completedIds']) if isinstance(
            result.get('completedIds'), list) else result.get('completedIds')
        print(json.dumps(visible, ensure_ascii=False, sort_keys=True), flush=True)
        return 2 if result.get('phase') == 'blocked' else 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'errorType': type(error).__name__, **FLAGS},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
