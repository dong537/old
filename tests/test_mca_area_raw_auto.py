"""断网验证原始地区页调度，不访问官网或改生产目录。"""

from contextlib import nullcontext
from pathlib import Path
import json
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-area-raw-auto.py'
PREFIX = 'rawarea-20261120'


class RawAreaAutoTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.calls = []

    def sealed(self, run_id, lane='first', phase='finished', pages=1,
               requests=2, error=None):
        folder = (self.root / 'national-area-page-observations-v1/runs'
                  / run_id)
        folder.mkdir(parents=True)
        plan = {'schemaVersion': 1, 'runId': run_id, 'lane': lane,
                'maxPages': 10, 'maxRequests': 20,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}
        status = {'schemaVersion': 1, 'runId': run_id, 'phase': phase,
                  'completedPages': [f'{370500000000 + i}:1'
                                     for i in range(pages)],
                  'requestsThisRun': requests,
                  'requestBudgetReached': phase == 'yielded',
                  'error': error, 'nationalComplete': False,
                  'snapshotVerified': False, 'publishable': False}
        receipt = {'schemaVersion': 1, 'runId': run_id,
                   'kind': 'mca-area-pages-run-receipt',
                   'filesSha256': {}, 'nationalComplete': False,
                   'snapshotVerified': False, 'publishable': False}
        for name, value in [('plan.json', plan), ('status.json', status),
                            ('receipt.json', receipt)]:
            (folder / name).write_text(json.dumps(value), encoding='utf-8')
        return status

    def controller(self, batch, capacity=lambda _root: 20, sleeper=lambda _s: None,
                   lane='first', max_batches=2, max_idle_seconds=60):
        return self.module['run_controller'](
            self.root, prefix=PREFIX, lane=lane,
            max_batches=max_batches, max_idle_seconds=max_idle_seconds,
            batch=batch, capacity=capacity,
            locker=lambda _root: nullcontext(), sleeper=sleeper)

    def test_runs_ten_page_batches_serially_without_mirroring(self):
        def batch(root, *, run_id, lane, max_pages, max_requests):
            self.assertEqual(root, self.root)
            self.calls.append((run_id, lane, max_pages, max_requests))
            return self.sealed(run_id, lane, pages=10, requests=11)

        result = self.controller(batch)
        self.assertEqual(result['phase'], 'batch_limit_reached')
        self.assertEqual(result['completedBatches'], 2)
        self.assertEqual(result['newPages'], 20)
        self.assertEqual(result['requestSlots'], 22)
        self.assertEqual(self.calls, [
            (f'{PREFIX}-0001', 'first', 10, 20),
            (f'{PREFIX}-0002', 'first', 10, 20)])

    def test_both_switches_lane_only_after_first_is_idle(self):
        def batch(_root, *, run_id, lane, max_pages, max_requests):
            self.calls.append((run_id, lane))
            if lane == 'first':
                return {'phase': 'idle', 'runId': run_id,
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False}
            return self.sealed(run_id, lane, pages=2, requests=3)

        result = self.controller(batch, lane='both', max_batches=1)
        self.assertEqual(result['phase'], 'batch_limit_reached')
        self.assertEqual(self.calls, [(f'{PREFIX}-0001', 'first'),
                                      (f'{PREFIX}-0001', 'followup')])

    def test_waits_for_two_slots_and_obeys_stop_file(self):
        def sleeper(_seconds):
            stop = (self.root / 'national-area-page-observations-v1/auto'
                    / (PREFIX + '.stop'))
            stop.write_text('stop', encoding='utf-8')

        result = self.controller(
            lambda *_a, **_k: self.fail('network batch was called'),
            capacity=lambda _root: 1, sleeper=sleeper)
        self.assertEqual(result['phase'], 'stopped')
        self.assertEqual(result['completedBatches'], 0)

    def test_blocked_or_rate_limited_batch_never_retries(self):
        def batch(_root, *, run_id, lane, max_pages, max_requests):
            self.calls.append(run_id)
            return {'phase': 'blocked', 'runId': run_id,
                    'error': 'HTTP 429', 'completedPages': [],
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False}

        result = self.controller(batch)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(self.calls, [f'{PREFIX}-0001'])

    def test_resume_rejects_gaps_and_unsealed_status(self):
        self.sealed(f'{PREFIX}-0002')
        with self.assertRaisesRegex(RuntimeError, 'gap'):
            self.module['resume_state'](self.root, PREFIX, 'first', 10)
        folder = (self.root / 'national-area-page-observations-v1/runs'
                  / f'{PREFIX}-0002')
        for file in folder.iterdir():
            file.unlink()
        folder.rmdir()
        self.sealed(f'{PREFIX}-0001', phase='running')
        with self.assertRaisesRegex(RuntimeError, 'unsealed'):
            self.module['resume_state'](self.root, PREFIX, 'first', 10)

    def test_resume_rejects_missing_receipt(self):
        self.sealed(f'{PREFIX}-0001')
        (self.root / 'national-area-page-observations-v1/runs'
         / f'{PREFIX}-0001' / 'receipt.json').unlink()
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            self.module['resume_state'](self.root, PREFIX, 'first', 10)

    def test_resume_continues_at_next_unique_batch_id(self):
        self.sealed(f'{PREFIX}-0001', pages=4, requests=5)

        def batch(_root, *, run_id, lane, max_pages, max_requests):
            self.calls.append(run_id)
            return self.sealed(run_id, lane, pages=3, requests=4)

        result = self.controller(batch, max_batches=2)
        self.assertEqual(self.calls, [f'{PREFIX}-0002'])
        self.assertEqual(result['newPages'], 7)
        self.assertEqual(result['requestSlots'], 9)

    def test_capacity_waits_then_resumes_at_two_slots(self):
        slots = iter([1, 2])
        sleeps = []

        def batch(_root, *, run_id, lane, max_pages, max_requests):
            self.calls.append(run_id)
            return self.sealed(run_id, lane)

        result = self.controller(batch, capacity=lambda _root: next(slots),
                                 sleeper=sleeps.append, max_batches=1)
        self.assertEqual(sleeps, [30])
        self.assertEqual(self.calls, [f'{PREFIX}-0001'])
        self.assertEqual(result['phase'], 'batch_limit_reached')

    def test_zero_progress_yield_blocks_instead_of_spinning(self):
        def batch(_root, *, run_id, lane, max_pages, max_requests):
            return {'phase': 'yielded', 'runId': run_id,
                    'completedPages': [], 'requestsThisRun': 1,
                    'requestBudgetReached': True,
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False}

        with self.assertRaisesRegex(RuntimeError, 'missing'):
            self.controller(batch)


if __name__ == '__main__':
    unittest.main()
