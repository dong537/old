"""Offline tests for the serial first-page controller."""

import json
import contextlib
import io
import hashlib
import runpy
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'run-mca-area-first-pages-auto.py'
PREFIX = 'firstpage-20261119-auto'


class AreaFirstPagesAutoTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.output = self.root / 'national-area-first-pages-20261119'
        (self.output / 'batch-runs').mkdir(parents=True)

    def status(self, number, *, complete=False, error=None, seed='a' * 64):
        run_id = f'{PREFIX}-{number:04d}'
        value = {
            'runId': run_id, 'phase': 'finished',
            'exitCode': 0 if complete else 1,
            'sourceSeedSha256': seed, 'seedCount': 3,
            'pendingAreas': 0 if complete else 1,
            'rateLimited': False, 'error': error,
        }
        (self.output / 'batch-runs' / f'{run_id}.status.json').write_text(
            json.dumps(value), encoding='utf-8')
        return value

    def test_restart_uses_sequential_clean_statuses(self):
        self.status(1)
        self.status(2)
        self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                         (3, False, 'a' * 64))
        self.status(3, complete=True)
        self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                         (4, True, 'a' * 64))

    def test_rejects_failed_or_interrupted_batch(self):
        failed = self.status(1, error='business code 500')
        with self.assertRaisesRegex(RuntimeError, 'failed'):
            self.module['resume_state'](self.output, PREFIX, 200)
        failed['phase'] = 'running'
        (self.output / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
            json.dumps(failed), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'unfinished'):
            self.module['resume_state'](self.output, PREFIX, 200)

    def test_reviewed_0002_failure_requires_frozen_attestation_and_successor_link(self):
        self.status(1)
        failed = self.status(2, error='FetchError: server clock calibration failed: URLError')
        failed.update({'exitCode': 2, 'rateLimited': False})
        (self.output / 'batch-runs' / f'{PREFIX}-0002.status.json').write_text(
            json.dumps(failed), encoding='utf-8')
        globals_ = self.module['resume_state'].__globals__
        with patch.dict(globals_, {'verify_reviewed_recovery': lambda *_args: 'b' * 64}):
            self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                             (3, False, 'a' * 64))
            successor = self.status(3)
            with self.assertRaisesRegex(RuntimeError, 'recovery link'):
                self.module['resume_state'](self.output, PREFIX, 200)
            successor['priorRecoveryAttestationSha256'] = 'b' * 64
            (self.output / 'batch-runs' / f'{PREFIX}-0003.status.json').write_text(
                json.dumps(successor), encoding='utf-8')
            self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                             (4, False, 'a' * 64))

    def test_reviewed_successor_passes_attestation_hash_to_child(self):
        self.status(1)
        failed = self.status(2, error='FetchError: server clock calibration failed: URLError')
        failed['exitCode'] = 2
        (self.output / 'batch-runs' / f'{PREFIX}-0002.status.json').write_text(
            json.dumps(failed), encoding='utf-8')
        seen = []
        def fake_run(command, **_kwargs):
            seen.append(command)
            successor = self.status(3, complete=True)
            successor['priorRecoveryAttestationSha256'] = 'b' * 64
            (self.output / 'batch-runs' / f'{PREFIX}-0003.status.json').write_text(
                json.dumps(successor), encoding='utf-8')
            return SimpleNamespace(returncode=0)
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
                'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
                'OUTPUT_DIR': self.output, 'preflight': lambda: 'a' * 64,
                'wait_for_capacity': lambda *_args: True,
                'verify_reviewed_recovery': lambda *_args: 'b' * 64,
        }), patch('subprocess.run', side_effect=fake_run):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '4']), 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][seen[0].index('--run-id') + 1], f'{PREFIX}-0003')
        self.assertEqual(seen[0][seen[0].index('--prior-recovery-attestation-sha256') + 1],
                         'b' * 64)

    def test_reviewed_successor_requires_stage_running_link(self):
        runs = self.root / 'batch-runs'
        runs.mkdir()
        stage = runs / 'stage-handoff.status.json'
        globals_ = self.module['verify_reviewed_recovery'].__globals__
        with patch.dict(globals_, {'runpy': SimpleNamespace(run_path=lambda *_args, **_kwargs: {
                'verify_attestation': lambda *_args: 'b' * 64})}):
            stage.write_text(json.dumps({'phase': 'blocked'}), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'Stage handoff'):
                self.module['verify_reviewed_recovery'](self.output, f'{PREFIX}-0002')
            stage.write_text(json.dumps({'phase': 'running', 'stage': 'first-page-controller',
                                         'priorRecoveryAttestationSha256': 'b' * 64}),
                             encoding='utf-8')
            self.assertEqual(self.module['verify_reviewed_recovery'](
                self.output, f'{PREFIX}-0002'), 'b' * 64)

    def second_recovery_chain(self):
        self.status(1)
        old_failure = self.status(2, error='FetchError: server clock calibration failed: URLError')
        old_failure['exitCode'] = 2
        (self.output / 'batch-runs' / f'{PREFIX}-0002.status.json').write_text(
            json.dumps(old_failure), encoding='utf-8')
        old_successor = self.status(3)
        old_successor['priorRecoveryAttestationSha256'] = 'b' * 64
        (self.output / 'batch-runs' / f'{PREFIX}-0003.status.json').write_text(
            json.dumps(old_successor), encoding='utf-8')
        self.status(4)
        second_failure = self.status(5, error='FetchError: server clock calibration failed: invalid or slow HTTP Date response')
        second_failure['exitCode'] = 2
        (self.output / 'batch-runs' / f'{PREFIX}-0005.status.json').write_text(
            json.dumps(second_failure), encoding='utf-8')

    def test_second_reviewed_failure_needs_exact_successor_link(self):
        self.second_recovery_chain()
        scope = self.module['resume_state'].__globals__
        with patch.dict(scope, {
                'verify_reviewed_recovery': lambda *_args: 'b' * 64,
                'verify_second_reviewed_recovery': lambda *_args: 'c' * 64}):
            self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                             (6, False, 'a' * 64))
            successor = self.status(6)
            with self.assertRaisesRegex(RuntimeError, 'second reviewed.*link'):
                self.module['resume_state'](self.output, PREFIX, 200)
            successor['priorRecoveryAttestationSha256'] = 'c' * 64
            (self.output / 'batch-runs' / f'{PREFIX}-0006.status.json').write_text(
                json.dumps(successor), encoding='utf-8')
            self.assertEqual(self.module['resume_state'](self.output, PREFIX, 200),
                             (7, False, 'a' * 64))

    def test_second_reviewed_successor_passes_hash_to_child(self):
        self.second_recovery_chain()
        seen = []
        def fake_run(command, **_kwargs):
            seen.append(command)
            successor = self.status(6, complete=True)
            successor['priorRecoveryAttestationSha256'] = 'c' * 64
            (self.output / 'batch-runs' / f'{PREFIX}-0006.status.json').write_text(
                json.dumps(successor), encoding='utf-8')
            return SimpleNamespace(returncode=0)
        scope = self.module['main'].__globals__
        with patch.dict(scope, {
                'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
                'OUTPUT_DIR': self.output, 'preflight': lambda: 'a' * 64,
                'wait_for_capacity': lambda *_args: True,
                'verify_reviewed_recovery': lambda *_args: 'b' * 64,
                'verify_second_reviewed_recovery': lambda *_args: 'c' * 64,
        }), patch('subprocess.run', side_effect=fake_run):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '8']), 0)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][seen[0].index('--run-id') + 1], f'{PREFIX}-0006')
        self.assertEqual(seen[0][seen[0].index('--prior-recovery-attestation-sha256') + 1],
                         'c' * 64)

    def test_one_successful_child_finishes(self):
        calls = []
        def fake_run(command, **_kwargs):
            calls.append(command)
            self.status(1, complete=True)
            return SimpleNamespace(returncode=0)
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: 'a' * 64,
            'wait_for_capacity': lambda *_args: True,
        }), patch('subprocess.run', side_effect=fake_run):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2'])
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 1)
        self.assertIn('--run-id', calls[0])
        self.assertIn(f'{PREFIX}-0001', calls[0])

    def test_429_child_stops_without_second_attempt(self):
        calls = []
        def fake_run(command, **_kwargs):
            calls.append(command)
            status = self.status(1, error='FetchError: HTTP 429')
            status.update({'exitCode': 2, 'rateLimited': True})
            (self.output / 'batch-runs' / f'{PREFIX}-0001.status.json').write_text(
                json.dumps(status), encoding='utf-8')
            return SimpleNamespace(returncode=2)
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: 'a' * 64,
            'wait_for_capacity': lambda *_args: True,
        }), patch('subprocess.run', side_effect=fake_run):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2'])
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)

    def test_stop_file_prevents_launch(self):
        (self.output / 'batch-runs' / f'{PREFIX}.stop').touch()
        globals_ = self.module['main'].__globals__
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'preflight': lambda: 'a' * 64,
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            result = self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2'])
        self.assertEqual(result, 3)

    def test_preflight_blocks_missing_budget_cooldown_and_incomplete_tree(self):
        globals_ = self.module['main'].__globals__
        collector = dict(self.module['COLLECTOR'])
        collector.update({
            'SEED_PATH': self.root / 'seed.json',
            'TREE_DIR': self.root / 'area-tree-20261119',
            'load_verified_seeds': lambda *_args: ({}, 'a' * 64),
        })
        with patch.dict(globals_, {
            'PROJECT': self.root, 'PRIVATE_ROOT': self.root,
            'OUTPUT_DIR': self.output, 'COLLECTOR': collector,
        }), patch('subprocess.run', side_effect=AssertionError('no child')):
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2']), 2)
            (self.root / 'hourly-request-budget.json').write_text(json.dumps({
                'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                'requestStartedAtUtc': [],
            }), encoding='utf-8')
            (self.root / 'rate-limit.json').write_text(json.dumps({
                'cooldownUntilUtc': '2099-01-01T00:00:00+00:00',
            }), encoding='utf-8')
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2']), 2)
            (self.root / 'rate-limit.json').unlink()
            collector['load_verified_seeds'] = lambda *_args: (
                (_ for _ in ()).throw(ValueError('incomplete area tree')))
            self.assertEqual(self.module['main']([
                '--batch-prefix', PREFIX, '--max-batches', '2']), 2)


class FirstPageCompleteCacheTests(unittest.TestCase):
    def setUp(self):
        fixture = runpy.run_path(str(SCRIPT.parents[1] / 'tests/test_mca_area_first_pages.py'))
        self.fixture = fixture['AreaFirstPageTests']()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        with contextlib.redirect_stdout(io.StringIO()):
            result = self.fixture.run_batch(f'{PREFIX}-0001', max_areas=3)
        self.assertEqual(result['exitCode'], 0)
        self.module = runpy.run_path(str(SCRIPT))

    def run_completed(self):
        f = self.fixture
        collector = dict(self.module['COLLECTOR'])
        collector.update(SEED_PATH=f.seed_path, TREE_DIR=f.tree)
        with patch.dict(self.module['main'].__globals__, {
                'PRIVATE_ROOT': f.root, 'OUTPUT_DIR': f.output, 'COLLECTOR': collector}), \
                patch('subprocess.run', side_effect=AssertionError('must not launch')), \
                contextlib.redirect_stdout(io.StringIO()):
            return self.module['main'](['--batch-prefix', PREFIX, '--max-batches', '2'])

    def test_completed_chain_reaudits_raw_bytes_before_success(self):
        self.assertEqual(self.run_completed(), 0)
        path = self.fixture.output / 'area-440000000000/pages/00001.json'
        wrapper = json.loads(path.read_text(encoding='utf-8'))
        del wrapper['rawBodyBase64']
        path.write_text(json.dumps(wrapper), encoding='utf-8')
        self.assertEqual(self.run_completed(), 2)

    def test_completed_chain_rejects_manifest_observation_drift(self):
        path = self.fixture.output / 'manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        manifest['observations']['440000000000']['reportedTotal'] = 999
        path.write_text(json.dumps(manifest), encoding='utf-8')
        self.assertEqual(self.run_completed(), 2)

    def test_completed_chain_requires_manifest_and_all_seed_pages(self):
        manifest = self.fixture.output / 'manifest.json'
        original = manifest.read_bytes()
        manifest.unlink()
        self.assertEqual(self.run_completed(), 2)
        manifest.write_bytes(original)
        (self.fixture.output / 'area-440000000000/pages/00001.json').unlink()
        self.assertEqual(self.run_completed(), 2)


class FirstPageCleanYieldTests(unittest.TestCase):
    def setUp(self):
        fixture = runpy.run_path(str(SCRIPT.parents[1] / 'tests/test_mca_area_first_pages.py'))
        self.fixture = fixture['AreaFirstPageTests']()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.module = runpy.run_path(str(SCRIPT))
        self.prefix = 'firstpage-20261120-auto'

    def run_auto(self, arguments, *, mutate=None):
        f = self.fixture
        collector = dict(self.module['COLLECTOR'])
        collector.update(SEED_PATH=f.seed_path, TREE_DIR=f.tree)
        commands = []
        def child(command, **_kwargs):
            commands.append(command)
            run_id = command[command.index('--run-id') + 1]
            areas = int(command[command.index('--max-areas') + 1])
            result = f.run_batch(run_id, max_areas=areas)
            if mutate:
                mutate(result)
            return SimpleNamespace(returncode=result['exitCode'])
        stdout = io.StringIO()
        with patch.dict(self.module['main'].__globals__, {
                'PRIVATE_ROOT': f.root, 'OUTPUT_DIR': f.output,
                'COLLECTOR': collector,
                'wait_for_capacity': lambda *_args: True}), \
                patch('subprocess.run', side_effect=child), \
                contextlib.redirect_stdout(stdout):
            code = self.module['main']([
                '--batch-prefix', self.prefix, '--max-batches', '4', *arguments])
        messages = [json.loads(line) for line in stdout.getvalue().splitlines()]
        return code, commands, messages[-1]

    def test_explicit_yield_releases_after_one_verified_partial_child(self):
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1',
            '--batch-max-requests', '2'])
        self.assertEqual(code, 5)
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][commands[0].index('--max-requests') + 1], '2')
        self.assertEqual(message['lastRunId'], f'{self.prefix}-0001')
        self.assertEqual(message['pendingAreas'], 2)
        self.assertEqual(message['manifestSha256'], hashlib.sha256(
            (self.fixture.output / 'manifest.json').read_bytes()).hexdigest())
        self.assertEqual(message['lastStatusSha256'], hashlib.sha256(
            (self.fixture.output / 'batch-runs' / f'{self.prefix}-0001.status.json')
            .read_bytes()).hexdigest())
        self.assertEqual(message['sourceSeedSha256'], hashlib.sha256(
            self.fixture.seed_path.read_bytes()).hexdigest())

    def test_yield_count_is_per_invocation_and_default_keeps_continuing(self):
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '2', '--batch-max-areas', '1'])
        self.assertEqual(code, 5)
        self.assertEqual(len(commands), 2)
        self.assertEqual(message['lastRunId'], f'{self.prefix}-0002')
        code, commands, _message = self.run_auto(['--batch-max-areas', '1'])
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 1)

    def test_completion_precedes_requested_yield(self):
        code, commands, _message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '3'])
        self.assertEqual(code, 0)
        self.assertEqual(len(commands), 1)

    def test_completed_child_reaudits_manifest_before_success(self):
        def mutate(_result):
            path = self.fixture.output / 'manifest.json'
            manifest = json.loads(path.read_text(encoding='utf-8'))
            manifest['observations']['440000000000']['reportedTotal'] = 999
            path.write_text(json.dumps(manifest), encoding='utf-8')
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '3'],
            mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)
        self.assertIn('manifest', message['reason'])

    def test_yield_rejects_shared_manifest_drift(self):
        def mutate(_result):
            path = self.fixture.output / 'manifest.json'
            manifest = json.loads(path.read_text(encoding='utf-8'))
            manifest['observations']['440000000000']['reportedTotal'] = 999
            path.write_text(json.dumps(manifest), encoding='utf-8')
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'], mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)
        self.assertIn('manifest', message['reason'])

    def test_yield_rejects_status_to_new_page_count_mismatch(self):
        def mutate(result):
            result['newlySaved'] = 2
            path = self.fixture.output / 'batch-runs' / f'{self.prefix}-0001.status.json'
            path.write_text(json.dumps(result), encoding='utf-8')
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'], mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)
        self.assertIn('mapping', message['reason'])

    def test_yield_reaudits_original_http_bytes(self):
        def mutate(_result):
            path = self.fixture.output / 'area-440000000000/pages/00001.json'
            wrapper = json.loads(path.read_text(encoding='utf-8'))
            del wrapper['rawBodyBase64']
            path.write_text(json.dumps(wrapper), encoding='utf-8')
        code, commands, _message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'], mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)

    def test_budget_stop_without_a_new_page_has_a_verified_yield(self):
        def budget_stop(*_args, **_kwargs):
            raise self.fixture.module['FETCHER']['BudgetExhausted']('hourly budget')
        self.fixture.fake_fetch = budget_stop
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'])
        self.assertEqual(code, 5)
        self.assertEqual(len(commands), 1)
        self.assertEqual(message['pendingAreas'], 3)
        manifest = json.loads((self.fixture.output / 'manifest.json').read_bytes())
        self.assertEqual(manifest['completedAreaCount'], 0)

    def test_hourly_budget_race_before_first_request_yields_cleanly(self):
        def budget_race(_page, _code, _folder, limiter, *_args, **_kwargs):
            # Another site requester takes the last slot after controller preflight.
            ledger = self.fixture.root / 'hourly-request-budget.json'
            state = json.loads(ledger.read_text(encoding='utf-8'))
            state['requestStartedAtUtc'] = [datetime.now(timezone.utc).isoformat()] * 60
            ledger.write_text(json.dumps(state), encoding='utf-8')
            limiter.next_at = 0
            limiter.wait()
            self.fail('a full shared budget must not allow the request')
        self.fixture.fake_fetch = budget_race
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'])
        self.assertEqual(code, 5)
        self.assertEqual(len(commands), 1)
        self.assertEqual(message['pendingAreas'], 3)
        status = json.loads((self.fixture.output / 'batch-runs' /
                             f'{self.prefix}-0001.status.json').read_text(encoding='utf-8'))
        self.assertEqual(status['attemptedAreas'], 1)
        self.assertEqual(status['newlySaved'], 0)
        self.assertEqual(status['requestsThisRun'], 0)
        self.assertTrue(status['requestBudgetReached'])
        self.assertFalse(status['rateLimited'])

    def test_unattested_zero_attempt_partial_status_is_rejected(self):
        def budget_stop(*_args, **_kwargs):
            raise self.fixture.module['FETCHER']['BudgetExhausted']('hourly budget')
        def mutate(result):
            result['attemptedAreas'] = 0
            result['lastAreaCode'] = None
            path = self.fixture.output / 'batch-runs' / f'{self.prefix}-0001.status.json'
            path.write_text(json.dumps(result), encoding='utf-8')
        self.fixture.fake_fetch = budget_stop
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'], mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)
        self.assertIn('mapping', message['reason'])

    def test_yield_rejects_last_attempted_area_mismatch(self):
        def mutate(result):
            result['lastAreaCode'] = '440113000000'
            path = self.fixture.output / 'batch-runs' / f'{self.prefix}-0001.status.json'
            path.write_text(json.dumps(result), encoding='utf-8')
        code, commands, message = self.run_auto([
            '--yield-after-clean-batches', '1', '--batch-max-areas', '1'], mutate=mutate)
        self.assertEqual(code, 2)
        self.assertEqual(len(commands), 1)
        self.assertIn('mapping', message['reason'])

    def test_yield_cli_limits_reject_before_any_child(self):
        for arguments in ([ '--yield-after-clean-batches', '-1'],
                          [ '--yield-after-clean-batches', '10000'],
                          [ '--batch-max-areas', '0'],
                          [ '--batch-max-requests', '21']):
            with self.subTest(arguments=arguments), \
                    contextlib.redirect_stderr(io.StringIO()), \
                    patch('subprocess.run', side_effect=AssertionError('no child')), \
                    self.assertRaises(SystemExit) as caught:
                self.module['main'](['--batch-prefix', self.prefix, *arguments])
            self.assertEqual(caught.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
