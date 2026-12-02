"""Offline behavior tests for the fixed observed-detail batch controller."""

import importlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'run-mca-observed-details-auto.py'
BASELINE_SCRIPT = (Path(__file__).resolve().parents[1] / 'scripts' /
                   'build-mca-detail-promotion-baseline.py')
PREFIX = 'detail-20261119-auto'
SHA = 'a' * 64


class ObservedDetailsAutoTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.output = self.root / 'national-observed-details-20261119'
        (self.output / 'batch-runs').mkdir(parents=True)

    def status(self, number, completed, *, total=2, exit_code=1, error=None,
               limited=False, source_sha=SHA):
        run_id = f'{PREFIX}-{number:04d}'
        value = {
            'schemaVersion': 1, 'runId': run_id, 'phase': 'finished',
            'endedAtUtc': '2026-11-19T00:00:00+00:00',
            'sourceInventorySha256': source_sha, 'uniqueIdCount': total,
            'completedDetailCount': completed,
            'detailsCompleteForObservedIds': completed == total,
            'newlySavedDetails': 1, 'requestsThisRun': 2,
            'requestBudgetReached': False, 'rateLimited': limited,
            'nationalComplete': False, 'publishable': False,
            'exitCode': exit_code, 'error': error,
        }
        (self.output / 'batch-runs' / f'{run_id}.status.json').write_text(
            json.dumps(value), encoding='utf-8')
        return value

    def promoted_fixture(self, *, complete=False, partial_endpoint=False):
        fixture_class = importlib.import_module(
            'tests.test_mca_incremental_details').IncrementalDetailsTests
        fixture = fixture_class('test_partial_manifest_yields_real_observed_ids_only')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture._run('incremental-001', max_ids=2 if complete else 1)
        if partial_endpoint:
            queue = fixture.module['build_partial_queue'](
                fixture.seed, fixture.tree, fixture.first)
            fixture.module['FETCHER']['save_json'](
                fixture.output / 'sources' / 'ID000002.json',
                fixture.module['_source_binding'](queue, queue['items'][1]))
            fixture.module['FETCHER']['save_json'](
                fixture.output / 'detail-checkpoints' / 'ID000002' /
                'orgBaseDetail.json',
                fixture._detail_wrapper('orgBaseDetail', 'ID000002'))
        fixture._page('440100000000', [])
        fixture._manifest()
        final = fixture.root / 'national-observed-details-20261119'
        baseline_module = runpy.run_path(str(BASELINE_SCRIPT))
        baseline = baseline_module['apply_baseline'](
            fixture.seed, fixture.tree, fixture.first,
            fixture.root / 'national-area-followup-pages-20261119',
            fixture.output, final)
        collector = dict(self.module['COLLECTOR'])
        collector.update({
            'SEED_PATH': fixture.seed, 'TREE_DIR': fixture.tree,
            'FIRST_DIR': fixture.first,
            'FOLLOWUP_DIR': fixture.root / 'national-area-followup-pages-20261119',
            'LARGE_DIR': fixture.root / 'national-area-large-pages-20261119',
        })
        return fixture, final, collector, baseline

    def test_promoted_baseline_seeds_first_batch_and_checks_its_delta(self):
        _fixture, final, _collector, baseline = self.promoted_fixture()
        self.assertEqual(self.module['resume_state'](
            final, PREFIX, 10, baseline=baseline), (1, False,
                                                    baseline['sourceInventorySha256'],
                                                    2, 1))
        (final / 'batch-runs').mkdir(exist_ok=True)
        self.output = final
        status = self.status(1, 2, exit_code=0,
                             source_sha=baseline['sourceInventorySha256'])
        self.assertEqual(self.module['resume_state'](
            final, PREFIX, 10, baseline=baseline), (2, True,
                                                    baseline['sourceInventorySha256'],
                                                    2, 2))
        status['newlySavedDetails'] = 0
        (final / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
            json.dumps(status), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'saved detail count'):
            self.module['resume_state'](final, PREFIX, 10, baseline=baseline)

    def test_fully_promoted_queue_finishes_without_synthetic_network_batch(self):
        fixture, final, collector, baseline = self.promoted_fixture(complete=True)
        self.assertEqual(baseline['completedDetailCount'], 2)
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': fixture.root, 'PRIVATE_ROOT': fixture.root,
            'OUTPUT_DIR': final, 'COLLECTOR': collector,
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3']), 0)
        self.assertEqual(list((final / 'batch-runs').glob('*.status.json')), [])

    def test_tampered_promotion_baseline_blocks_before_network_child(self):
        fixture, final, collector, _baseline = self.promoted_fixture()
        path = final / 'promotion-baseline.v1.json'
        document = json.loads(path.read_text(encoding='utf-8'))
        document['completedDetailCount'] = 2
        path.write_text(json.dumps(document), encoding='utf-8')
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': fixture.root, 'PRIVATE_ROOT': fixture.root,
            'OUTPUT_DIR': final, 'COLLECTOR': collector,
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3']), 2)
        self.assertEqual(list((final / 'batch-runs').glob('*.status.json')), [])

    def test_first_real_batch_collects_only_the_unfinished_promoted_id(self):
        fixture, final, collector, baseline = self.promoted_fixture()
        calls_before = list(fixture.calls)
        self.assertEqual([item[0] for item in calls_before], ['ID000001'])

        def run_real_child(command, **_kwargs):
            run_id = command[command.index('--run-id') + 1]
            status = collector['run_batch'](
                fixture.seed, fixture.tree, fixture.first,
                fixture.root / 'national-area-followup-pages-20261119',
                final, run_id, max_ids=12, max_requests=30, interval=60,
                jitter=10, timeout=1,
                expected_source_sha=baseline['sourceInventorySha256'],
                large_dir=fixture.root / 'national-area-large-pages-20261119')
            return SimpleNamespace(returncode=status['exitCode'])

        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': fixture.root, 'PRIVATE_ROOT': fixture.root,
            'OUTPUT_DIR': final, 'COLLECTOR': collector,
            'wait_for_capacity': lambda *_args: True,
        }), patch.dict(collector['FETCHER'], {
            'collect_detail': fixture._fake_detail,
        }), patch('subprocess.run', side_effect=run_real_child):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3']), 0)
        self.assertEqual([item[0] for item in fixture.calls],
                         ['ID000001', 'ID000002'])
        status = json.loads((final / 'batch-runs' /
                             f'{PREFIX}-0001.status.json').read_text(encoding='utf-8'))
        self.assertEqual(status['newlySavedDetails'], 1)
        self.assertEqual(status['completedDetailCount'], 2)

    def test_promoted_cache_without_baseline_or_status_blocks(self):
        fixture, final, collector, _baseline = self.promoted_fixture()
        (final / 'promotion-baseline.v1.json').unlink()
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': fixture.root, 'PRIVATE_ROOT': fixture.root,
            'OUTPUT_DIR': final, 'COLLECTOR': collector,
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3']), 2)

    def test_first_real_batch_reuses_promoted_single_endpoint(self):
        fixture, final, collector, baseline = self.promoted_fixture(
            partial_endpoint=True)
        self.assertEqual(baseline['completedDetailCount'], 1)
        checkpoint = final / 'detail-checkpoints' / 'ID000002' / 'orgBaseDetail.json'
        before = checkpoint.read_bytes()
        requested = []

        def offline_request(name, params, *_args, **_kwargs):
            requested.append((name, params['axbe0001']))
            return fixture._detail_wrapper(name, params['axbe0001'])

        def run_real_child(command, **_kwargs):
            run_id = command[command.index('--run-id') + 1]
            status = collector['run_batch'](
                fixture.seed, fixture.tree, fixture.first,
                fixture.root / 'national-area-followup-pages-20261119',
                final, run_id, max_ids=12, max_requests=30, interval=60,
                jitter=10, timeout=1,
                expected_source_sha=baseline['sourceInventorySha256'],
                large_dir=fixture.root / 'national-area-large-pages-20261119')
            return SimpleNamespace(returncode=status['exitCode'])

        globals_ = self.module['main'].__globals__
        fetch_globals = collector['FETCHER']['collect_detail'].__globals__
        with patch.dict(globals_, {
            'PROJECT': fixture.root, 'PRIVATE_ROOT': fixture.root,
            'OUTPUT_DIR': final, 'COLLECTOR': collector,
            'wait_for_capacity': lambda *_args: True,
        }), patch.dict(fetch_globals, {
            'request_json': offline_request,
        }), patch('subprocess.run', side_effect=run_real_child):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3']), 0)
        self.assertEqual(requested, [('yangLaoOrgDetail', 'ID000002')])
        self.assertEqual(checkpoint.read_bytes(), before)

    def test_resume_only_consecutive_clean_chain_with_fixed_queue(self):
        self.status(1, 1)
        self.assertEqual(self.module['resume_state'](self.output, PREFIX, 10),
                         (2, False, SHA, 2, 1))
        self.status(2, 2, exit_code=0)
        self.assertEqual(self.module['resume_state'](self.output, PREFIX, 10),
                         (3, True, SHA, 2, 2))

    def test_resume_rejects_gap_failure_and_source_expansion(self):
        self.status(2, 1)
        with self.assertRaisesRegex(RuntimeError, 'gap'):
            self.module['resume_state'](self.output, PREFIX, 10)
        (self.output / 'batch-runs' / f'{PREFIX}-0002.status.json').unlink()
        self.status(1, 1, error='HTTP 429', exit_code=2, limited=True)
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            self.module['resume_state'](self.output, PREFIX, 10)
        self.status(1, 1)
        self.status(2, 2, exit_code=0, source_sha='b' * 64)
        with self.assertRaisesRegex(RuntimeError, 'source'):
            self.module['resume_state'](self.output, PREFIX, 10)

    def test_resume_rejects_clean_looking_batch_without_progress_or_budget_pause(self):
        value = self.status(1, 0)
        value['newlySavedDetails'] = 0
        value['requestsThisRun'] = 0
        (self.output / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
            json.dumps(value), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            self.module['resume_state'](self.output, PREFIX, 10)

    def test_serial_children_use_fixed_limits_and_stop_at_observed_completion(self):
        calls = []

        def preflight():
            statuses = list((self.output / 'batch-runs').glob('*.status.json'))
            return SHA, 2, len(statuses)

        def fake_run(command, **_kwargs):
            calls.append(command)
            number = len(calls)
            self.status(number, number, exit_code=0 if number == 2 else 1)
            return SimpleNamespace(returncode=0 if number == 2 else 1)

        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': preflight,
            'wait_for_capacity': lambda *_args: True,
        }), patch('subprocess.run', side_effect=fake_run):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3'])
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 2)
        self.assertIn(f'{PREFIX}-0001', calls[0])
        self.assertIn(f'{PREFIX}-0002', calls[1])
        for command in calls:
            self.assertEqual(command[command.index('--max-ids') + 1], '12')
            self.assertEqual(command[command.index('--max-requests') + 1], '30')
            self.assertEqual(command[command.index('--interval') + 1], '60')
            self.assertEqual(command[command.index('--expected-source-sha256') + 1], SHA)

    def test_429_child_stops_without_next_batch(self):
        calls = []

        def fake_run(command, **_kwargs):
            calls.append(command)
            status = self.status(1, 0, exit_code=2, error='HTTP 429', limited=True)
            status['newlySavedDetails'] = 0
            (self.output / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
                json.dumps(status), encoding='utf-8')
            return SimpleNamespace(returncode=2)

        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: (SHA, 2, 0),
            'wait_for_capacity': lambda *_args: True,
        }), patch('subprocess.run', side_effect=fake_run):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3'])
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)

    def test_twelve_ids_per_batch_fit_large_observed_queue(self):
        first = self.status(1, 12, total=24)
        first.update({'newlySavedDetails': 12, 'requestsThisRun': 24})
        (self.output / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
            json.dumps(first), encoding='utf-8')
        second = self.status(2, 24, total=24, exit_code=0)
        second.update({'newlySavedDetails': 12, 'requestsThisRun': 24})
        (self.output / 'batch-runs' / f'{PREFIX}-0002.status.json').write_text(
            json.dumps(second), encoding='utf-8')
        self.assertEqual(self.module['resume_state'](self.output, PREFIX, 5000),
                         (3, True, SHA, 24, 24))

    def test_stop_file_prevents_child_launch(self):
        (self.output / 'batch-runs' / f'{PREFIX}.stop').touch()
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: (SHA, 2, 0),
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3'])
        self.assertEqual(result, 3)

    def test_stop_file_after_first_child_prevents_second_batch(self):
        calls = []

        def fake_run(command, **_kwargs):
            calls.append(command)
            self.status(1, 1)
            (self.output / 'batch-runs' / f'{PREFIX}.stop').touch()
            return SimpleNamespace(returncode=1)

        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: (SHA, 2, len(calls)),
            'wait_for_capacity': lambda *_args: True,
        }), patch('subprocess.run', side_effect=fake_run):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '3'])
        self.assertEqual(result, 3)
        self.assertEqual(len(calls), 1)

    def test_preflight_checks_shared_ledger_and_site_cooldown(self):
        globals_ = self.module['preflight'].__globals__
        collector = dict(self.module['COLLECTOR'])
        collector.update({
            'SEED_PATH': self.root / 'seed.json',
            'TREE_DIR': self.root / 'tree',
            'FIRST_DIR': self.root / 'first',
            'FOLLOWUP_DIR': self.root / 'followup',
            'build_queue': lambda *_args, **_kwargs: {
                'sourceInventorySha256': SHA, 'uniqueIdCount': 2, 'items': []},
            'scan_detail_cache': lambda *_args: set(),
        })
        with patch.dict(globals_, {
            'PRIVATE_ROOT': self.root, 'OUTPUT_DIR': self.output,
            'COLLECTOR': collector,
        }):
            with self.assertRaisesRegex(ValueError, 'hourly request budget missing'):
                self.module['preflight']()
            (self.root / 'hourly-request-budget.json').write_text(json.dumps({
                'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                'requestStartedAtUtc': [],
            }), encoding='utf-8')
            (self.root / 'rate-limit.json').write_text(json.dumps({
                'cooldownUntilUtc': '2099-01-01T00:00:00+00:00',
            }), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'cooldown active'):
                self.module['preflight']()
            (self.root / 'rate-limit.json').unlink()
            self.assertEqual(self.module['preflight'](), (SHA, 2, 0))


if __name__ == '__main__':
    unittest.main()
