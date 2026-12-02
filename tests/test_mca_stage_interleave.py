"""Offline behavioral checks for the opt-in serial first-page/detail Stage."""

import hashlib
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/run-mca-stage-handoff.py'))
STATE = runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'))


class StageInterleaveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = []
        self.first_number = 6
        self.pending = 2
        self.completed = 0
        self.seed = 'a' * 64
        self.implementation = {'test': 'b' * 64}
        self.base = {
            'phase': 'waiting', 'stage': 'first-page-controller',
            'publishable': False, 'seedCount': 3,
            'firstPageBatchCeiling': 200,
            'priorRecoveryAttestationSha256': 'c' * 64,
            'priorFirstPage0005RecoverySha256': 'd' * 64,
        }
        self.credential = {
            'implementationSha256': self.implementation,
            'allowedFirstRunId': 'firstpage-20261119-auto-0006',
            'allowedFirstDetailRunId': 'inc-20261119-0001',
        }
        self.module = MODULE['run_interleave_cycles'].__globals__

    def save(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, sort_keys=True), encoding='utf-8')
        return path

    def read(self, relative):
        return json.loads((self.root / relative).read_text(encoding='utf-8'))

    def fake_runner(self, command, **_kwargs):
        script = Path(command[1]).name
        self.events.append(script)
        stage = self.read('batch-runs/stage-handoff.status.json')
        self.assertIn(stage['phase'],
                      ('running', 'waiting') if script == 'sync-mca-newdata.py'
                      else ('running',))
        if script == 'run-mca-area-first-pages-auto.py':
            identifier = f'firstpage-20261119-auto-{self.first_number:04d}'
            self.first_number += 1
            self.pending -= 1
            manifest = {
                'sourceSeedSha256': self.seed, 'pendingAreaCount': self.pending,
                'completedAreaCount': 3 - self.pending,
                'allFirstPagesCached': self.pending == 0,
                'nationalComplete': False, 'publishable': False,
            }
            self.save('national-area-first-pages-20261119/manifest.json', manifest)
            self.save(f'national-area-first-pages-20261119/batch-runs/{identifier}.status.json', {
                'runId': identifier, 'phase': 'finished',
                'exitCode': 0 if self.pending == 0 else 1,
                'error': None, 'rateLimited': False, 'pendingAreas': self.pending,
                'requestsThisRun': 2, 'newlySaved': 1,
                'sourceSeedSha256': self.seed,
            })
            return SimpleNamespace(returncode=0 if self.pending == 0 else 5)
        if script == 'collect-mca-incremental-details.py':
            identifier = command[command.index('--run-id') + 1]
            self.completed += 1
            first_raw = (self.root / 'national-area-first-pages-20261119/manifest.json').read_bytes()
            self.save('national-incremental-details-20261119/manifest.json', {
                'sourceSeedSha256': self.seed, 'sourceInventorySha256': 'e' * 64,
                'sourceFirstPageManifestSha256': hashlib.sha256(first_raw).hexdigest(),
                'completedAreaCount': 3 - self.pending,
                'pendingAreaCount': self.pending,
                'completedDetailCount': self.completed,
                'nationalComplete': False, 'publishable': False,
            })
            self.save(f'national-incremental-details-20261119/batch-runs/{identifier}.status.json', {
                'runId': identifier, 'phase': 'finished', 'exitCode': 1,
                'error': None, 'rateLimited': False, 'requestsThisRun': 3,
                'newlySavedDetails': 1, 'completedDetailCount': self.completed,
                'sourceInventorySha256': 'e' * 64,
            })
            return SimpleNamespace(returncode=1)
        self.assertEqual(script, 'sync-mca-newdata.py')
        return SimpleNamespace(returncode=0)

    def audit_first(self, root, _modules, *, run_id=None):
        number = self.first_number - 1
        identifier = run_id or f'firstpage-20261119-auto-{number:04d}'
        return self.read(f'national-area-first-pages-20261119/batch-runs/{identifier}.status.json')

    def audit_details(self, root, _modules, run_id, **_kwargs):
        status = self.read(f'national-incremental-details-20261119/batch-runs/{run_id}.status.json')
        if status['error'] is not None or status['rateLimited'] is not False:
            raise RuntimeError('detail child is not clean')
        return status

    def first_state(self, *_args):
        # Both reviewed legacy verifiers require a running Stage after -0006.
        self.assertEqual(self.read('batch-runs/stage-handoff.status.json')['phase'],
                         'running')
        return self.first_number, False, self.seed

    def run_cycles(self, runner=None, **overrides):
        modules = {
            'checkpoint': STATE,
            'incremental': {
                'build_partial_queue': lambda *_a: {'uniqueIdCount': 3},
                'scan_incremental_cache':
                    lambda *_a: (set(range(self.completed)), set()),
            },
        }
        with patch.dict(self.module, {
            'verify_interleave_enable': lambda *a, **kw: self.credential,
            'audit_interleave_first': overrides.get('audit_first', self.audit_first),
            'audit_interleave_details': self.audit_details,
            'interleave_next_first': self.first_state,
            'interleave_wait_capacity': overrides.get('wait', lambda *_a: self.events.append('capacity')),
        }):
            status_path = self.root / 'batch-runs/stage-handoff.status.json'
            prior = self.read('batch-runs/stage-handoff.status.json') if status_path.exists() else self.base
            return MODULE['run_interleave_cycles'](
                self.root, prior, self.credential, 'f' * 64,
                runner=runner or self.fake_runner, modules=modules)

    def test_serial_pilot_then_next_first_and_completion(self):
        self.assertEqual(self.run_cycles(), 0)
        self.assertEqual(self.events, [
            'capacity', 'run-mca-area-first-pages-auto.py', 'capacity',
            'collect-mca-incremental-details.py', 'sync-mca-newdata.py',
        ])
        stage = self.read('batch-runs/stage-handoff.status.json')
        self.assertEqual(stage['phase'], 'waiting')
        self.assertEqual(stage['interleaveCheckpointName'], 'cycle-0001.json')
        self.assertTrue((self.root / 'batch-runs/interleave-checkpoints/cycle-0001.json').exists())
        self.assertEqual(self.run_cycles(), 0)
        self.assertEqual(self.events[-3:], [
            'capacity', 'run-mca-area-first-pages-auto.py', 'sync-mca-newdata.py',
        ])
        stage = self.read('batch-runs/stage-handoff.status.json')
        self.assertEqual(stage['phase'], 'finished')
        self.assertEqual(stage['firstPageExitCode'], 0)

    def test_failed_first_never_runs_detail_and_preserves_recovery(self):
        def failure(command, **kwargs):
            result = self.fake_runner(command, **kwargs)
            if Path(command[1]).name == 'run-mca-area-first-pages-auto.py':
                result.returncode = 2
            return result
        self.assertEqual(self.run_cycles(failure), 2)
        self.assertNotIn('collect-mca-incremental-details.py', self.events)
        status = self.read('batch-runs/stage-handoff.status.json')
        self.assertEqual(status['phase'], 'blocked')
        self.assertEqual(status['priorFirstPage0005RecoverySha256'], 'd' * 64)

    def test_detail_429_blocks_before_checkpoint_or_next_first(self):
        def limited(command, **kwargs):
            result = self.fake_runner(command, **kwargs)
            if Path(command[1]).name == 'collect-mca-incremental-details.py':
                identifier = command[command.index('--run-id') + 1]
                path = f'national-incremental-details-20261119/batch-runs/{identifier}.status.json'
                status = self.read(path)
                self.save(path, {**status, 'rateLimited': True, 'exitCode': 2})
                result.returncode = 2
            return result
        self.assertEqual(self.run_cycles(limited), 2)
        self.assertEqual(self.events.count('run-mca-area-first-pages-auto.py'), 1)
        self.assertFalse((self.root / 'batch-runs/interleave-checkpoints').exists())

    def test_first_evidence_drift_never_runs_detail(self):
        def drift(*_args, **_kwargs):
            raise RuntimeError('first-page cache drift')
        self.assertEqual(self.run_cycles(audit_first=drift), 2)
        self.assertNotIn('collect-mca-incremental-details.py', self.events)

    def test_implementation_drift_blocks_before_any_child(self):
        with patch.dict(self.module, {
            'verify_interleave_enable': lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('implementation changed')),
        }):
            self.assertEqual(MODULE['run_interleave_cycles'](
                self.root, self.base, self.credential, 'f' * 64,
                runner=self.fake_runner, modules={'checkpoint': STATE}), 2)
        self.assertEqual(self.events, [])

    def test_resume_rejects_changed_activation_pointer_before_child(self):
        self.assertEqual(self.run_cycles(), 0)
        enable = self.root / MODULE['INTERLEAVE_ENABLE']
        enable.write_text('{}', encoding='utf-8')
        args = SimpleNamespace(arm_interleave=False)
        with patch.dict(self.module, {
            'interleave_modules': lambda: {'checkpoint': STATE},
            'verify_interleave_enable': lambda *_a, **_kw: self.credential,
            'run_interleave_cycles':
                lambda *_a, **_kw: self.fail('child scheduler must not start'),
        }):
            self.assertEqual(MODULE['interleave_entry'](
                args, self.root, None, self.fake_runner), 2)
        self.assertEqual(self.events.count('run-mca-area-first-pages-auto.py'), 1)


if __name__ == '__main__':
    unittest.main()
