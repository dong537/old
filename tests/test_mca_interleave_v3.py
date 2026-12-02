"""V3 controller must resume the failed detail cycle without refetching its list."""

import contextlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/run-mca-interleave-v3.py'
M = runpy.run_path(str(SCRIPT), run_name='mca_v3_test')
RECOVERY = 'a' * 64
V2_CHECKPOINT = 'b' * 64
V2_STATUS = 'c' * 64
SEED = 'd' * 64


class V3ControllerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.scope = M['run_once'].__globals__
        self.first = {}
        self.proof = {
            'frozenV2StatusSha256': V2_STATUS,
            'v2Cycle1CheckpointSha256': V2_CHECKPOINT,
            'seedSha256': SEED, 'savedPageCount': 139,
            'incrementalCompletedDetailCount': 27,
            'allowedDetailSuccessorRunId': 'inc-20261119-0006',
            'allowedFirstPageSuccessorRunId': 'firstpage-20261119-auto-0012',
        }
        self.modules = {
            'fetcher': {'exclusive_run_lock': lambda _path: contextlib.nullcontext()},
            'first_auto': {'audit_yield_cache': lambda *_a: ('prior',),
                           'verify_yield_checkpoint': lambda *_a, **_k: {}},
            'incremental': {
                'build_partial_queue': lambda *_a: {'uniqueIdCount': 100},
                'scan_incremental_cache': lambda *_a: ({str(i) for i in range(27)}, set()),
            },
        }
        self.initial = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v3',
            'phase': 'waiting', 'stage': 'incremental-detail-controller',
            'recoveryAttestationSha256': RECOVERY,
            'frozenV2StatusSha256': V2_STATUS,
            'v2Cycle1CheckpointSha256': V2_CHECKPOINT,
            'implementationSha256': {'code': 'e' * 64},
            'completedCycles': 0, 'checkpointName': None,
            'checkpointSha256': None, 'nationalComplete': False,
            'publishable': False,
        }

    def write(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + '\n', encoding='utf-8')
        return path

    def patched(self):
        return patch.dict(self.scope, {
            'modules': lambda: self.modules,
            'verify_migration': lambda *_a: (self.proof, RECOVERY),
            'implementation': lambda: self.initial['implementationSha256'],
            'verify_history': lambda *_a: V2_CHECKPOINT,
            '_preflight': lambda *_a, **_k: M['datetime'].now(M['timezone'].utc),
            'audit_existing_details': lambda *_a, **_k: 27,
            'audit_failed_first_page': lambda *_a, **_k: self.first,
            'audit_detail_batch': lambda *_a, **_k: self.detail,
        })

    def test_arm_creates_only_new_waiting_state_and_refuses_overwrite(self):
        with self.patched():
            state = M['arm'](self.root)
            self.assertEqual(state['stage'], 'incremental-detail-controller')
            self.assertEqual(state['completedCycles'], 0)
            self.assertFalse(state['publishable'])
            self.assertTrue((self.root / M['STATUS_REL']).exists())
            with self.assertRaisesRegex(RuntimeError, 'already exists'):
                M['arm'](self.root)
        self.assertFalse((self.root / 'batch-runs/interleave-v2.status.json').exists())

    def test_first_cycle_uses_saved_first_page_then_one_detail_child(self):
        self.write(M['STATUS_REL'], self.initial)
        self.first = {
            'runId': 'firstpage-20261119-auto-0011', 'phase': 'finished',
            'exitCode': 1, 'error': None, 'rateLimited': False,
            'pendingAreas': 3150, 'newlySaved': 19, 'sourceSeedSha256': SEED,
        }
        self.detail = {
            'runId': 'inc-20261119-0006', 'phase': 'finished',
            'exitCode': 1, 'error': None, 'rateLimited': False,
            'completedDetailCount': 28, 'newlySavedDetails': 1,
        }
        self.write(M['FIRST_REL'] / 'batch-runs/firstpage-20261119-auto-0011.status.json', self.first)
        self.write(M['FIRST_REL'] / 'manifest.json', {
            'pendingAreaCount': 3150, 'sourceSeedSha256': SEED, 'publishable': False})
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            if len(calls) == 1:
                self.write(M['DETAIL_REL'] / 'batch-runs/inc-20261119-0006.status.json', self.detail)
                first_raw = (self.root / M['FIRST_REL'] / 'manifest.json').read_bytes()
                self.write(M['DETAIL_REL'] / 'manifest.json', {
                    'completedDetailCount': 28,
                    'sourceFirstPageManifestSha256': M['sha'](first_raw),
                    'publishable': False})
                return SimpleNamespace(returncode=1)
            return SimpleNamespace(returncode=0)
        with self.patched():
            result = M['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'waiting')
        self.assertEqual(result['newListPages'], 0)
        self.assertEqual(result['newCompleteDetails'], 1)
        self.assertEqual(len(calls), 2)
        self.assertIn('collect-mca-incremental-details-v3.py', calls[0][1])
        self.assertEqual(calls[0][calls[0].index('--run-id') + 1], 'inc-20261119-0006')
        self.assertEqual(calls[0][calls[0].index('--max-ids') + 1], '1')
        self.assertEqual(calls[0][calls[0].index('--max-requests') + 1], '6')
        state = json.loads((self.root / M['STATUS_REL']).read_text(encoding='utf-8'))
        self.assertEqual(state['completedCycles'], 1)
        self.assertEqual(state['checkpointName'], 'cycle-0001.json')
        self.assertEqual(M['verify_history'](self.root, state, self.proof),
                         state['checkpointSha256'])
        path = self.root / M['FIRST_REL'] / 'batch-runs/firstpage-20261119-auto-0011.status.json'
        path.write_bytes(path.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'checkpoint'):
            M['verify_history'](self.root, state, self.proof)

    def test_failed_detail_child_blocks_without_retry_or_checkpoint(self):
        self.write(M['STATUS_REL'], self.initial)
        self.first = {
            'runId': 'firstpage-20261119-auto-0011', 'phase': 'finished',
            'exitCode': 1, 'error': None, 'rateLimited': False,
            'pendingAreas': 3150, 'newlySaved': 19, 'sourceSeedSha256': SEED,
        }
        self.write(M['FIRST_REL'] / 'batch-runs/firstpage-20261119-auto-0011.status.json', self.first)
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            self.write(M['DETAIL_REL'] / 'batch-runs/inc-20261119-0006.status.json', {
                'runId': 'inc-20261119-0006', 'phase': 'finished',
                'exitCode': 2, 'error': 'HTTP 429', 'rateLimited': True})
            return SimpleNamespace(returncode=2)
        with self.patched():
            result = M['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(len(calls), 1)
        self.assertFalse((self.root / M['CHECKPOINT_REL']).exists())

    def test_implementation_drift_stops_before_child(self):
        self.write(M['STATUS_REL'], {**self.initial,
                                    'implementationSha256': {'code': 'f' * 64}})
        with self.patched():
            result = M['run_once'](
                self.root, runner=lambda *_a, **_k: self.fail('no child allowed'))
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('implementation', result['error'])

    def test_second_cycle_runs_list_then_detail_with_new_ids(self):
        self.write(M['STATUS_REL'], {**self.initial, 'completedCycles': 1,
                                    'stage': 'first-page-controller',
                                    'checkpointName': 'cycle-0001.json',
                                    'checkpointSha256': '1' * 64})
        first_id = 'firstpage-20261119-auto-0012'
        detail_id = 'inc-20261119-0007'
        self.first = {
            'runId': first_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False, 'newlySaved': 20,
            'pendingAreas': 3130, 'sourceSeedSha256': SEED}
        self.detail = {
            'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False, 'completedDetailCount': 29,
            'newlySavedDetails': 1}
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            if len(calls) == 1:
                self.write(M['FIRST_REL'] / 'batch-runs' / f'{first_id}.status.json', self.first)
                self.write(M['FIRST_REL'] / 'manifest.json', {
                    'pendingAreaCount': 3130, 'sourceSeedSha256': SEED,
                    'publishable': False})
                return SimpleNamespace(returncode=1)
            if len(calls) == 2:
                self.write(M['DETAIL_REL'] / 'batch-runs' / f'{detail_id}.status.json', self.detail)
                first_raw = (self.root / M['FIRST_REL'] / 'manifest.json').read_bytes()
                self.write(M['DETAIL_REL'] / 'manifest.json', {
                    'completedDetailCount': 29,
                    'sourceFirstPageManifestSha256': M['sha'](first_raw),
                    'publishable': False})
                return SimpleNamespace(returncode=1)
            return SimpleNamespace(returncode=0)
        with self.patched(), patch.dict(self.scope, {
                '_detail_cache': lambda *_a: ({}, {str(i) for i in range(28)})}):
            result = M['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'waiting')
        self.assertEqual(result['newListPages'], 20)
        self.assertEqual(len(calls), 3)
        self.assertIn('collect-mca-area-first-pages-v3.py', calls[0][1])
        self.assertEqual(calls[0][calls[0].index('--run-id') + 1], first_id)
        self.assertEqual(calls[0][calls[0].index('--max-areas') + 1], '20')
        self.assertEqual(calls[1][calls[1].index('--run-id') + 1], detail_id)
        self.assertEqual(calls[1][calls[1].index('--max-requests') + 1], '30')

    def test_first_cycle_without_new_detail_stops_without_checkpoint(self):
        self.write(M['STATUS_REL'], self.initial)
        self.first = {
            'runId': 'firstpage-20261119-auto-0011', 'phase': 'finished',
            'exitCode': 1, 'error': None, 'rateLimited': False,
            'pendingAreas': 3150, 'newlySaved': 19, 'sourceSeedSha256': SEED}
        self.detail = {
            'runId': 'inc-20261119-0006', 'phase': 'finished',
            'exitCode': 1, 'error': None, 'rateLimited': False,
            'completedDetailCount': 27, 'newlySavedDetails': 0}
        def runner(command, **_kwargs):
            self.write(M['DETAIL_REL'] / 'batch-runs/inc-20261119-0006.status.json',
                       self.detail)
            return SimpleNamespace(returncode=1)
        with self.patched():
            result = M['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('no verified', result['error'])
        self.assertFalse((self.root / M['CHECKPOINT_REL']).exists())

    def test_missing_runtime_module_blocks_armed_state_without_child(self):
        self.write(M['STATUS_REL'], self.initial)
        with patch.dict(self.scope, {
                'modules': lambda: (_ for _ in ()).throw(
                    RuntimeError('V3 transport missing'))}):
            result = M['run_once'](
                self.root, runner=lambda *_a, **_k: self.fail('no child allowed'))
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('transport missing', result['error'])
        self.assertEqual(json.loads((self.root / M['STATUS_REL']).read_text())['phase'],
                         'blocked')


if __name__ == '__main__':
    unittest.main()
