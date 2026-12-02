"""Offline tests for the site-lock-owned final first-page collector loop."""

import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(PROJECT / 'scripts/collect-mca-final-firstpage-locked-v1.py'),
                   run_name='mca_locked_final_test')
SEED_SHA = 'a' * 64


class Signal:
    def __init__(self):
        self.active = False

    def is_set(self):
        return self.active

    def set(self):
        self.active = True


class BudgetExhausted(RuntimeError):
    pass


class FetchError(RuntimeError):
    pass


class Limiter:
    last = None

    def __init__(self, interval, jitter, max_requests, ledger):
        self.interval = interval
        self.jitter = jitter
        self.max_requests = max_requests
        self.ledger = ledger
        self.requests_started = 0
        self.exhausted = Signal()
        self.blocked = Signal()
        self.block_reason = None
        self.cooldown_until_utc = None
        Limiter.last = self


class LockedFinalCollectorTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.ledger = self.root / 'hourly-request-budget.json'
        self.save(self.ledger, {'schemaVersion': 1, 'windowSeconds': 3600,
                                'limit': 60, 'requestStartedAtUtc': []})
        self.codes = [f'{number:012d}' for number in range(3289)]
        self.seeds = [{'sbcode': code, 'sourceNodeId': code}
                      for code in self.codes]
        self.prior = {code: {'storedFileSha256': 'p' * 64}
                      for code in self.codes[:-2]}
        self.fetch_calls = []
        self.mode = 'success'
        self.transport = {
            'enforce_site_cooldown': lambda _root: None,
            'RateLimiter': Limiter,
            'BudgetExhausted': BudgetExhausted,
            'fetch_page': self.fetch_page,
            'save_json': self.save,
        }

    def save(self, path, value):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False) + '\n',
                        encoding='utf-8')

    def fetch_page(self, page, code, folder, limiter, timeout, attempts,
                   *, check_sort, preserve_raw):
        self.fetch_calls.append((page, code, timeout, attempts,
                                 check_sort, preserve_raw))
        if self.mode == 'budget_second' and len(self.fetch_calls) == 2:
            limiter.exhausted.set()
            raise BudgetExhausted('local batch cap')
        limiter.requests_started += 2
        if self.mode == 'rate_limit_second' and len(self.fetch_calls) == 2:
            limiter.blocked.set()
            limiter.block_reason = 'HTTP 429'
            limiter.cooldown_until_utc = '2026-11-20T08:00:00+00:00'
            raise FetchError('HTTP 429')
        self.save(Path(folder) / 'pages/00001.json', {'source': code})

    def collect(self):
        return M['run_batch_locked'](
            self.root, 'firstpage-20261119-auto-0180',
            expected_seed_sha=SEED_SHA, expected_completed=3287,
            max_areas=2, max_requests=60, interval=60, jitter=10,
            seed_loader=lambda _seed, _tree: ({'seeds': self.seeds}, SEED_SHA),
            cache_scanner=lambda _out, _seeds, _sha: dict(self.prior),
            cached_page=lambda _path, code: {'storedFileSha256': 'q' * 64,
                                             'areaCode': code},
            transport=self.transport)

    def test_collects_exact_last_two_pages_with_raw_request_contract(self):
        status = self.collect()
        self.assertEqual(status['exitCode'], 0)
        self.assertEqual(status['pendingAreas'], 0)
        self.assertEqual(status['newlySaved'], 2)
        self.assertEqual(status['requestsThisRun'], 4)
        self.assertEqual(self.fetch_calls,
                         [(1, self.codes[-2], 30, 1, True, True),
                          (1, self.codes[-1], 30, 1, True, True)])
        manifest = json.loads((self.root / 'national-area-first-pages-20261119/'
                               'manifest.json').read_text(encoding='utf-8'))
        self.assertTrue(manifest['allFirstPagesCached'])
        self.assertEqual(manifest['completedAreaCount'], 3289)
        self.assertFalse(manifest['publishable'])

    def test_clean_capacity_yield_preserves_prior_manifest_and_status(self):
        self.mode = 'budget_second'
        status = self.collect()
        self.assertEqual(status['exitCode'], 1)
        self.assertEqual(status['pendingAreas'], 1)
        self.assertTrue(status['requestBudgetReached'])
        self.assertEqual(len(self.fetch_calls), 2)
        self.assertTrue((self.root / 'national-area-first-pages-20261119/'
                         f'area-{self.codes[-2]}/pages/00001.json').exists())
        self.assertFalse((self.root / 'national-area-first-pages-20261119/'
                          f'area-{self.codes[-1]}/pages/00001.json').exists())
        manifest = json.loads((self.root / 'national-area-first-pages-20261119/'
                               'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['completedAreaCount'], 3288)

    def test_429_records_cooldown_and_failed_child(self):
        self.mode = 'rate_limit_second'
        status = self.collect()
        self.assertEqual(status['exitCode'], 2)
        self.assertTrue(status['rateLimited'])
        self.assertEqual(len(self.fetch_calls), 2)
        self.assertEqual(status['newlySaved'], 1)
        self.assertTrue((self.root / 'national-area-first-pages-20261119/'
                         f'area-{self.codes[-2]}/pages/00001.json').exists())
        cooldown = json.loads((self.root / 'rate-limit.json').read_text(encoding='utf-8'))
        self.assertEqual(cooldown['reason'], 'HTTP 429')

    def test_alternate_root_requires_explicit_test_adapters(self):
        with self.assertRaisesRegex(ValueError, 'contract'):
            M['run_batch_locked'](
                self.root, 'firstpage-20261119-auto-0180',
                expected_seed_sha=SEED_SHA, expected_completed=3287,
                max_areas=2)


if __name__ == '__main__':
    unittest.main()
