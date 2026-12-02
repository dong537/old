"""One ID of V6 private detail collection under a controller-owned permit.

The controller owns stage, tree and site locks. This adapter neither acquires
duplicate locks nor edits the frozen V4/V5 collector or its 60 saved details.
It uses the verified V6 partial queue, the established cache audit and shared
site ledger, then writes only V6 private raw details/status/manifest.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import runpy


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
OUTPUT = PROJECT / 'data/private/mca-v6-short-id-recovery-20261120'
QUEUE = runpy.run_path(str(PROJECT / 'scripts/build-mca-partial-queue-v6.py'),
                       run_name='mca_v6_adapter_verified_queue')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                     run_name='mca_v6_adapter_original_cache_audit')
TRANSPORT = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-detail-expiry-v6.py'),
                           run_name='mca_v6_adapter_bounded_transport')
ATTEST = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v5-cycle3-short-id-v6.py'),
                        run_name='mca_v6_adapter_short_id_inventory')
FETCHER = INC['FETCHER']
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,40}')
OLD_DETAIL_NAME = 'national-incremental-details-20261119'
QINGDAO = '370200000000'
_PERMIT_TOKEN = object()


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def require_permit(root, permit, institution_id):
    """Require a controller permit bound to this private root and exact ID."""
    if (Path(root).resolve() != ROOT
            or getattr(permit, 'root', None) != ROOT
            or getattr(permit, 'active', None) is not True
            or getattr(permit, 'stage', None) != 'v6-short-id-detail'
            or getattr(permit, 'institution_id', None) != institution_id
            or getattr(permit, '_v6_token', None) is not _PERMIT_TOKEN):
        raise RuntimeError('V6 controller capability or locked permit missing')
    if (not TRANSPORT['ID']['is_supported_id'](institution_id)
            or institution_id not in ATTEST['SHORT_IDS']):
        raise ValueError('V6 request ID is not in the attested short-ID inventory')


def validate_prior_manifest(prior, queue, completed_count):
    """Allow first-page growth from 206 to 216 without changing old bytes."""
    if (not isinstance(prior, dict)
            or prior.get('schemaVersion') != 1
            or prior.get('scope') != queue['scope']
            or prior.get('sourceSeedSha256') != queue['sourceSeedSha256']
            or any(prior.get(flag) is not False for flag in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))
            or type(prior.get('completedAreaCount')) is not int
            or not 0 <= prior['completedAreaCount'] <= queue['completedAreaCount']
            or type(prior.get('pendingAreaCount')) is not int
            or prior['pendingAreaCount'] !=
               queue['seedCount'] - prior['completedAreaCount']
            or type(prior.get('uniqueIdCount')) is not int
            or not 0 <= prior['uniqueIdCount'] <= queue['uniqueIdCount']
            or type(prior.get('completedDetailCount')) is not int
            or not 0 <= prior['completedDetailCount'] <= completed_count
            or prior.get('detailsCompleteForCurrentPartialObservation')
               is not (prior['completedDetailCount'] == prior['uniqueIdCount'])
            or not re.fullmatch(r'[0-9a-f]{64}',
                                str(prior.get('sourceInventorySha256', '')))
            or not re.fullmatch(r'[0-9a-f]{64}',
                                str(prior.get('sourceFirstPageManifestSha256', '')))
            or (prior['completedAreaCount'] == queue['completedAreaCount']
                and prior['sourceInventorySha256']
                != queue['sourceInventorySha256'])):
        raise ValueError('old incremental manifest/cache differs from verified V6 queue')


def available_hourly_slots(root):
    """Check the shared sixty-per-hour ledger before opening any request."""
    state = INC['read_json'](Path(root) / 'hourly-request-budget.json')
    now = datetime.now(timezone.utc)
    starts = [datetime.fromisoformat(value).astimezone(timezone.utc)
              for value in state['requestStartedAtUtc']]
    return 60 - sum(started > now - timedelta(hours=1) for started in starts)


def _status(run_id, institution_id):
    return {
        'schemaVersion': 1, 'kind': 'mca-v6-short-id-detail-batch',
        'runId': run_id, 'institutionId': institution_id,
        'phase': 'running', 'startedAtUtc': now_utc(), 'endedAtUtc': None,
        'sourceInventorySha256': None, 'completedDetailCount': 0,
        'newlySavedDetails': 0, 'requestsThisRun': 0,
        'rateLimited': False, 'error': None,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
    }


def detail(root, run_id, institution_id, *, permit, max_requests=6):
    """Collect at most one attested Qingdao short ID, never a list page."""
    require_permit(root, permit, institution_id)
    if (type(run_id) is not str or RUN_ID.fullmatch(run_id) is None
            or type(max_requests) is not int or max_requests != 6):
        raise ValueError('invalid bounded V6 one-ID plan')
    root = Path(root).resolve()
    output = Path(OUTPUT)
    status_path = output / 'batch-runs' / f'{run_id}.status.json'
    status = _status(run_id, institution_id)
    INC['DETAIL']['write_status'](status_path, status, exclusive=True)
    limiter = None
    queue = None
    try:
        FETCHER['enforce_site_cooldown'](root)
        QUEUE['FIRST']['require_hourly_ledger'](root)
        if available_hourly_slots(root) < max_requests:
            raise RuntimeError('fewer than six shared hourly request slots available')
        queue = QUEUE['build_partial_queue'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119')
        if (queue.get('scope') != 'partial-first-page-observed-ids-only'
                or queue.get('completedAreaCount') != 216
                or queue.get('sourceFirstPageManifestSha256')
                != ATTEST['CASE_SHA256']['currentFirstManifest']
                or any(queue.get(flag) is not False for flag in
                       ('nationalComplete', 'snapshotVerified', 'publishable'))):
            raise ValueError('V6 queue no longer matches attested 216-page boundary')
        items = {item['institutionId']: item for item in queue['items']}
        item = items.get(institution_id)
        if (item is None or item.get('listCoverageVerified') is not False
                or not any(source.get('areaCode') == QINGDAO
                           and source.get('pageNumber') == 1
                           for source in item['sourcePages'])):
            raise ValueError('requested short ID lacks verified Qingdao list source')
        status['sourceInventorySha256'] = queue['sourceInventorySha256']
        old_output = root / OLD_DETAIL_NAME
        old_completed, _ = INC['scan_incremental_cache'](old_output, queue)
        validate_prior_manifest(INC['read_json'](old_output / 'manifest.json'),
                                queue, len(old_completed))
        if institution_id in old_completed:
            raise ValueError('requested ID already has a complete old detail')
        v6_completed, attested = INC['scan_incremental_cache'](output, queue)
        status['completedDetailCount'] = len(v6_completed)
        manifest_path = output / 'detail-manifest.json'
        if manifest_path.exists():
            prior = INC['read_json'](manifest_path)
            if (prior.get('schemaVersion') != 1
                    or prior.get('kind') != 'mca-v6-short-id-detail-cache'
                    or prior.get('sourceInventorySha256')
                    != queue['sourceInventorySha256']
                    or prior.get('completedDetailCount') != len(v6_completed)
                    or prior.get('completedIds') != sorted(v6_completed)
                    or any(prior.get(flag) is not False for flag in
                           ('nationalComplete', 'snapshotVerified', 'publishable'))):
                raise ValueError('V6 detail manifest differs from private cache')
        if institution_id in v6_completed:
            raise ValueError('requested ID already complete in V6 private cache')
        if institution_id not in attested:
            FETCHER['save_json'](
                output / 'sources' / f'{institution_id}.json',
                INC['_source_binding'](queue, item))
        limiter = FETCHER['RateLimiter'](
            60, 10, max_requests, root / 'hourly-request-budget.json')
        collect = TRANSPORT['bind_fetcher'](FETCHER)
        collect(institution_id, output, limiter, 30, 1, preserve_raw=True)
        finished, _ = INC['scan_incremental_cache'](output, queue)
        if finished != v6_completed | {institution_id}:
            raise ValueError('V6 endpoint cache did not form one complete detail')
        FETCHER['save_json'](manifest_path, {
            'schemaVersion': 1, 'kind': 'mca-v6-short-id-detail-cache',
            'sourceInventorySha256': queue['sourceInventorySha256'],
            'completedDetailCount': len(finished),
            'completedIds': sorted(finished),
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False, 'auditedAtUtc': now_utc(),
        })
        status.update(phase='finished', completedDetailCount=len(finished),
                      newlySavedDetails=1)
    except Exception as error:
        status.update(phase='blocked',
                      error=f'{type(error).__name__}: {error}')
    finally:
        status['endedAtUtc'] = now_utc()
        if limiter is not None:
            status['requestsThisRun'] = limiter.requests_started
            status['rateLimited'] = limiter.blocked.is_set()
            if limiter.blocked.is_set():
                FETCHER['save_json'](root / 'rate-limit.json', {
                    'reason': limiter.block_reason, 'detectedAtUtc': now_utc(),
                    'cooldownUntilUtc': limiter.cooldown_until_utc,
                })
        INC['DETAIL']['write_status'](status_path, status)
    return status
