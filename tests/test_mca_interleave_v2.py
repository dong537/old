"""Offline behavior tests for the separate reviewed V2 Stage generation."""

import contextlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/run-mca-interleave-v2.py'
MODULE = runpy.run_path(str(SCRIPT), run_name='mca_v2_test')
RECOVERY = 'a' * 64
OLD_CHECKPOINT = 'b' * 64
OLD_STAGE = 'c' * 64
SEED = 'd' * 64


class V2StageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.proof = {
            'oldStageStatusSha256': OLD_STAGE,
            'oldCheckpointSha256': OLD_CHECKPOINT,
            'seedSha256': SEED, 'seedCount': 3289, 'savedPageCount': 119,
            'earliestResumeAtUtc': '2000-01-01T00:00:00+00:00',
        }
        self.scope = MODULE['run_once'].__globals__
        self._context = contextlib.nullcontext
        self.fake_modules = {
            'fetcher': {'exclusive_run_lock': lambda _path: self._context()},
            'first_auto': {'audit_yield_cache': lambda _sha: ('before',),
                           'verify_yield_checkpoint': lambda *_a, **_k: {}},
            'legacy': {'interleave_modules': lambda: {
                'incremental': {
                    'build_partial_queue': lambda *_a: {'uniqueIdCount': 5},
                    'scan_incremental_cache': lambda *_a: (set(), set())}},
                'audit_interleave_details': lambda *_a, **_k: self.detail_status},
        }
        self.status_path = self.root / MODULE['STATUS_REL']
        self.initial = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v2',
            'phase': 'waiting', 'stage': 'first-page-controller',
            'recoveryAttestationSha256': RECOVERY,
            'oldStageStatusSha256': OLD_STAGE,
            'oldCheckpointSha256': OLD_CHECKPOINT,
            'implementationSha256': {'code': 'e' * 64},
            'completedCycles': 0, 'checkpointName': None,
            'checkpointSha256': None, 'nationalComplete': False,
            'publishable': False,
        }

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value) + '\n', encoding='utf-8')

    def patched(self):
        return patch.dict(self.scope, {
            'modules': lambda: self.fake_modules,
            'verify_original': lambda *_a: (self.proof, RECOVERY),
            'verify_history': lambda *_a: OLD_CHECKPOINT,
            '_preflight': lambda *_a: MODULE['datetime'].now(MODULE['timezone'].utc),
            'audit_existing_details': lambda *_a, **_k: 0,
            'implementation': lambda: self.initial['implementationSha256'],
        })

    def test_arm_writes_only_v2_waiting_state_and_refuses_repeat(self):
        self.fake_modules['fetcher']['exclusive_run_lock'] = lambda _path: self._context()
        with self.patched():
            result = MODULE['arm'](self.root)
            self.assertEqual(result['phase'], 'waiting')
            self.assertEqual(result['completedCycles'], 0)
            self.assertFalse(result['publishable'])
            self.assertTrue(self.status_path.is_file())
            with self.assertRaisesRegex(RuntimeError, 'already exists'):
                MODULE['arm'](self.root)
        self.assertFalse((self.root / MODULE['LEGACY_STAGE']).exists())

    def test_failed_first_child_blocks_without_detail_or_retry(self):
        self.write_json(self.status_path, self.initial)
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            self.write_json(
                self.root / MODULE['FIRST_REL'] / 'batch-runs' /
                'firstpage-20261119-auto-0010.status.json',
                {'runId': 'firstpage-20261119-auto-0010',
                 'phase': 'finished', 'exitCode': 2, 'error': 'RemoteDisconnected'})
            return SimpleNamespace(returncode=2)
        with self.patched():
            result = MODULE['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(len(calls), 1)
        self.assertIn('--max-areas', calls[0])
        self.assertEqual(calls[0][calls[0].index('--max-areas') + 1], '1')
        self.assertEqual(calls[0][calls[0].index('--max-requests') + 1], '2')
        self.assertEqual(json.loads(self.status_path.read_text())['phase'], 'blocked')

    def test_waits_for_existing_hourly_budget_without_child(self):
        self.write_json(self.status_path, self.initial)
        future = MODULE['datetime'].now(MODULE['timezone'].utc) + MODULE['timedelta'](minutes=5)
        with self.patched(), patch.dict(self.scope, {'_preflight': lambda *_a: future}):
            result = MODULE['run_once'](self.root, runner=lambda *_a, **_k: self.fail('child sent'))
        self.assertEqual(result['phase'], 'waiting')
        self.assertEqual(result['requestsSent'], 0)
        self.assertEqual(json.loads(self.status_path.read_text())['phase'], 'waiting')

    def test_preflight_evidence_error_persists_blocked_without_request(self):
        self.write_json(self.status_path, self.initial)
        with self.patched(), patch.dict(
                self.scope, {'audit_existing_details': lambda *_a, **_k:
                            (_ for _ in ()).throw(RuntimeError('raw detail changed'))}):
            result = MODULE['run_once'](
                self.root, runner=lambda *_a, **_k: self.fail('child sent'))
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('raw detail changed', result['error'])
        self.assertEqual(json.loads(self.status_path.read_text())['phase'], 'blocked')

    def test_missing_verifier_modules_persists_blocked_without_request(self):
        self.write_json(self.status_path, self.initial)
        with patch.dict(self.scope, {
                'modules': lambda: (_ for _ in ()).throw(
                    RuntimeError('reviewed verifier missing'))}):
            result = MODULE['run_once'](
                self.root, runner=lambda *_a, **_k: self.fail('child sent'))
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('reviewed verifier missing', result['error'])
        self.assertEqual(json.loads(self.status_path.read_text())['phase'], 'blocked')

    def test_existing_detail_cache_is_audited_before_new_list_request(self):
        detail_manifest = self.root / MODULE['DETAIL_REL'] / 'manifest.json'
        self.write_json(detail_manifest, {
            'sourceSeedSha256': SEED, 'completedDetailCount': 3,
            'completedAreaCount': 108, 'publishable': False})
        incremental = {
            'build_partial_queue': lambda *_a: {
                'completedAreaCount': 119, 'sourceInventorySha256': '1' * 64,
                'sourceFirstPageManifestSha256': '2' * 64},
            'scan_incremental_cache': lambda *_a: ({'one', 'two'}, set()),
        }
        with self.assertRaisesRegex(RuntimeError, 'detail manifest'):
            MODULE['audit_existing_details'](
                self.root, {'incremental': incremental}, self.proof)
        self.write_json(detail_manifest, {
            'sourceSeedSha256': SEED, 'completedDetailCount': 2,
            'completedAreaCount': 108, 'publishable': False})
        self.assertEqual(MODULE['audit_existing_details'](
            self.root, {'incremental': incremental}, self.proof), 2)
        with self.assertRaisesRegex(RuntimeError, 'detail manifest'):
            MODULE['audit_existing_details'](
                self.root, {'incremental': incremental}, self.proof,
                require_current_source=True)
        self.write_json(detail_manifest, {
            'sourceSeedSha256': SEED, 'completedDetailCount': 2,
            'completedAreaCount': 119, 'sourceInventorySha256': '1' * 64,
            'sourceFirstPageManifestSha256': '2' * 64,
            'publishable': False})
        self.assertEqual(MODULE['audit_existing_details'](
            self.root, {'incremental': incremental}, self.proof,
            require_current_source=True), 2)

    def test_successful_gray_cycle_freezes_both_manifests_and_ids(self):
        self.write_json(self.status_path, self.initial)
        first_id = 'firstpage-20261119-auto-0010'
        detail_id = 'inc-20261119-0004'
        first = {'runId': first_id, 'phase': 'finished', 'exitCode': 1,
                 'error': None, 'rateLimited': False, 'pendingAreas': 3169,
                 'newlySaved': 1, 'sourceSeedSha256': SEED}
        detail = {'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
                  'error': None, 'rateLimited': False, 'completedDetailCount': 1,
                  'newlySavedDetails': 1}
        self.detail_status = detail
        self.write_json(
            self.root / 'batch-runs/interleave-checkpoints/cycle-0003.json',
            {'completedDetailCount': 0})
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            if len(calls) == 1:
                self.write_json(self.root / MODULE['FIRST_REL'] / 'batch-runs' /
                                f'{first_id}.status.json', first)
                self.write_json(self.root / MODULE['FIRST_REL'] / 'manifest.json',
                                {'pendingAreaCount': 3169, 'sourceSeedSha256': SEED,
                                 'publishable': False})
                return SimpleNamespace(returncode=1)
            if len(calls) == 2:
                self.write_json(self.root / MODULE['DETAIL_REL'] / 'batch-runs' /
                                f'{detail_id}.status.json', detail)
                raw = (self.root / MODULE['FIRST_REL'] / 'manifest.json').read_bytes()
                self.write_json(self.root / MODULE['DETAIL_REL'] / 'manifest.json', {
                    'completedDetailCount': 1, 'sourceFirstPageManifestSha256':
                    MODULE['sha'](raw), 'publishable': False})
                return SimpleNamespace(returncode=1)
            return SimpleNamespace(returncode=0)
        with self.patched():
            result = MODULE['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'waiting')
        self.assertEqual(result['newListPages'], 1)
        self.assertEqual(result['newCompleteDetails'], 1)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[1][calls[1].index('--max-ids') + 1], '1')
        self.assertEqual(calls[1][calls[1].index('--max-requests') + 1], '6')
        state = json.loads(self.status_path.read_text())
        self.assertEqual(state['completedCycles'], 1)
        self.assertEqual(state['checkpointName'], 'cycle-0001.json')
        self.assertEqual(MODULE['verify_history'](self.root, state, self.proof),
                         state['checkpointSha256'])
        first_path = self.root / MODULE['FIRST_REL'] / 'batch-runs' / f'{first_id}.status.json'
        first_path.write_text(first_path.read_text() + ' ', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'checkpoint'):
            MODULE['verify_history'](self.root, state, self.proof)

    def test_no_progress_blocks_without_empty_checkpoint(self):
        self.write_json(self.status_path, self.initial)
        first_id = 'firstpage-20261119-auto-0010'
        detail_id = 'inc-20261119-0004'
        self.detail_status = {
            'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False,
            'completedDetailCount': 0, 'newlySavedDetails': 0}
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            if len(calls) == 1:
                self.write_json(
                    self.root / MODULE['FIRST_REL'] / 'batch-runs' / f'{first_id}.status.json',
                    {'runId': first_id, 'phase': 'finished', 'exitCode': 1,
                     'error': None, 'rateLimited': False, 'newlySaved': 0})
                return SimpleNamespace(returncode=1)
            if len(calls) == 2:
                return SimpleNamespace(returncode=1)
            self.fail('empty cycle must not sync')
        with self.patched():
            result = MODULE['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('no verified list or detail progress', result['error'])
        self.assertEqual(len(calls), 2)
        self.assertFalse((self.root / MODULE['CHECKPOINT_REL']).exists())

    def test_sync_failure_keeps_frozen_cycle_pointer(self):
        self.write_json(self.status_path, self.initial)
        first_id = 'firstpage-20261119-auto-0010'
        detail_id = 'inc-20261119-0004'
        first = {'runId': first_id, 'phase': 'finished', 'exitCode': 1,
                 'error': None, 'rateLimited': False, 'pendingAreas': 3169,
                 'newlySaved': 1, 'sourceSeedSha256': SEED}
        self.detail_status = {
            'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
            'error': None, 'rateLimited': False,
            'completedDetailCount': 1, 'newlySavedDetails': 1}
        calls = []
        def runner(command, **_kwargs):
            calls.append(command)
            if len(calls) == 1:
                self.write_json(self.root / MODULE['FIRST_REL'] / 'batch-runs' /
                                f'{first_id}.status.json', first)
                self.write_json(self.root / MODULE['FIRST_REL'] / 'manifest.json', {
                    'pendingAreaCount': 3169, 'sourceSeedSha256': SEED,
                    'publishable': False})
                return SimpleNamespace(returncode=1)
            if len(calls) == 2:
                self.write_json(self.root / MODULE['DETAIL_REL'] / 'batch-runs' /
                                f'{detail_id}.status.json', self.detail_status)
                first_raw = (self.root / MODULE['FIRST_REL'] / 'manifest.json').read_bytes()
                self.write_json(self.root / MODULE['DETAIL_REL'] / 'manifest.json', {
                    'completedDetailCount': 1,
                    'sourceFirstPageManifestSha256': MODULE['sha'](first_raw),
                    'publishable': False})
                return SimpleNamespace(returncode=1)
            return SimpleNamespace(returncode=2)
        with self.patched():
            result = MODULE['run_once'](self.root, runner=runner)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('mirror failed', result['error'])
        state = json.loads(self.status_path.read_text())
        self.assertEqual(state['completedCycles'], 1)
        self.assertEqual(state['checkpointName'], 'cycle-0001.json')
        self.assertEqual(state['checkpointSha256'], MODULE['sha'](
            (self.root / MODULE['CHECKPOINT_REL'] / 'cycle-0001.json').read_bytes()))


if __name__ == '__main__':
    unittest.main()
