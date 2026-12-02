"""Internal final-page collector; caller must hold the shared MCA site lock.

This is a narrow copy of the frozen first-page loop without its own site-lock
acquisition. The independent terminal controller holds controller then site
lock from preflight through all requests and the post-run source check.
There is deliberately no command-line entry point.
"""

from __future__ import annotations

from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_locked_final_firstpage_base')
FETCHER = FIRST['FETCHER']
ROOT = FIRST['PRIVATE_ROOT'].resolve()


def run_batch_locked(root: Path, run_id: str, *, expected_seed_sha: str,
                     expected_completed: int, max_areas: int,
                     max_requests: int = 60, interval: int = 60,
                     jitter: int = 10, timeout: int = 30,
                     seed_loader=None, cache_scanner=None, cached_page=None,
                     transport=None) -> dict:
    """Collect the exact remaining prefix; never acquire or release site lock."""
    root = Path(root).resolve()
    if ((root != ROOT and any(value is None for value in
                              (seed_loader, cache_scanner, cached_page, transport)))
            or not FIRST['RUN_ID'].fullmatch(run_id)
            or not FIRST['SHA'].fullmatch(expected_seed_sha)
            or type(expected_completed) is not int
            or not 3269 <= expected_completed < 3289
            or type(max_areas) is not int or max_areas != 3289 - expected_completed
            or type(max_requests) is not int or max_requests != 60
            or interval != 60 or jitter != 10 or timeout != 30):
        raise ValueError('invalid locked final first-page execution contract')
    seed_path = root / 'national-area-tree-seeds-20261119.json'
    tree_dir = root / 'area-tree-20261119'
    output_dir = root / 'national-area-first-pages-20261119'
    transport = transport or FETCHER
    status_path = output_dir / 'batch-runs' / (run_id + '.status.json')
    transport['enforce_site_cooldown'](root)
    FIRST['require_hourly_ledger'](root)
    document, seed_sha = (seed_loader or FIRST['load_verified_seeds'])(seed_path, tree_dir)
    seeds = document['seeds']
    observations = (cache_scanner or FIRST['scan_cache'])(output_dir, seeds, seed_sha)
    if (seed_sha != expected_seed_sha or len(seeds) != 3289
            or len(observations) != expected_completed):
        raise RuntimeError('final first-page source changed under site lock')
    status = {
        'schemaVersion': 1, 'runId': run_id, 'phase': 'running',
        'startedAtUtc': FIRST['now_utc'](), 'endedAtUtc': None,
        'sourceSeedPath': str(seed_path), 'sourceSeedSha256': seed_sha,
        'seedCount': len(seeds), 'reusedCache': len(observations),
        'attemptedAreas': 0, 'newlySaved': 0,
        'pendingAreas': len(seeds) - len(observations),
        'requestsThisRun': 0, 'requestBudgetReached': False,
        'rateLimited': False, 'lastAreaCode': None,
        'exitCode': None, 'error': None, 'publishable': False,
    }
    FIRST['write_status'](status_path, status, exclusive=True)
    limiter = None
    failure = None
    clean_budget_stop = False
    try:
        limiter = transport['RateLimiter'](
            interval, jitter, max_requests, root / 'hourly-request-budget.json')
        for seed in seeds:
            code = seed['sbcode']
            if code in observations:
                continue
            if status['attemptedAreas'] >= max_areas or limiter.exhausted.is_set():
                break
            status['lastAreaCode'] = code
            status['attemptedAreas'] += 1
            FIRST['write_status'](status_path, status)
            folder = output_dir / f'area-{code}'
            try:
                transport['fetch_page'](1, code, folder, limiter, timeout, 1,
                                      check_sort=True, preserve_raw=True)
            except transport['BudgetExhausted']:
                clean_budget_stop = True
                break
            page_path = folder / 'pages/00001.json'
            observation = (cached_page or FIRST['checked_cached_page'])(page_path, code)
            observation['sourceNodeId'] = seed['sourceNodeId']
            observations[code] = observation
            status['newlySaved'] += 1
            transport['save_json'](
                output_dir / 'manifest.json',
                FIRST['progress_document'](seed_path, seed_sha, seeds, observations))
            status['requestsThisRun'] = limiter.requests_started
            status['pendingAreas'] = len(seeds) - len(observations)
            FIRST['write_status'](status_path, status)
    except Exception as error:
        # Persist an explicit failed child; the controller will block, not retry.
        failure = f'{type(error).__name__}: {error}'
    finally:
        if limiter is not None and limiter.blocked.is_set():
            transport['save_json'](root / 'rate-limit.json', {
                'reason': limiter.block_reason,
                'detectedAtUtc': FIRST['now_utc'](),
                'cooldownUntilUtc': limiter.cooldown_until_utc,
            })
        status.update({
            'phase': 'finished', 'endedAtUtc': FIRST['now_utc'](),
            'pendingAreas': len(seeds) - len(observations),
            'requestsThisRun': limiter.requests_started if limiter else 0,
            'requestBudgetReached':
                (limiter.exhausted.is_set() if limiter else False) or clean_budget_stop,
            'rateLimited': limiter.blocked.is_set() if limiter else False,
            'exitCode': 2 if failure else 0 if len(observations) == len(seeds) else 1,
            'error': failure,
        })
        FIRST['write_status'](status_path, status)
    return status
