"""Offline checks for the independent V3 final-first-page handoff gate."""

import contextlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v3-observed-preflight.py'),
                   run_name='mca_v3_observed_preflight_test')
SCOPE = M['build_boundary_attestation'].__globals__


def safe_runtime():
    return {'tasks': {key: {'state': 'Disabled'}
                      for key in ('stage', 'observed', 'v2', 'v3')},
            'processes': []}


class FinalMetadataTests(unittest.TestCase):
    def setUp(self):
        self.codes = ['110000000000', '120000000000', '130000000000']
        self.prior = {'observations': {self.codes[0]: {'storedFileSha256': 'a'},
                                       self.codes[1]: {'storedFileSha256': 'b'}}}
        self.observations = {**self.prior['observations'],
                             self.codes[2]: {'storedFileSha256': 'c'}}
        self.boundary = {'seedCount': 3, 'priorCompletedAreas': 2,
                         'pendingAreas': 1, 'terminalFirstRunId': 'firstpage-final',
                         'seedSha256': 's' * 64}
        self.status = {'runId': 'firstpage-final', 'phase': 'finished',
                       'exitCode': 0, 'error': None, 'rateLimited': False,
                       'sourceSeedSha256': 's' * 64, 'seedCount': 3,
                       'reusedCache': 2, 'newlySaved': 1, 'attemptedAreas': 1,
                       'pendingAreas': 0, 'lastAreaCode': self.codes[2],
                       'requestsThisRun': 1, 'requestBudgetReached': False}
        self.manifest = {'seedCount': 3, 'completedAreaCount': 3,
                         'pendingAreaCount': 0, 'allFirstPagesCached': True,
                         'nationalComplete': False, 'snapshotVerified': False,
                         'publishable': False, 'sourceSeedSha256': 's' * 64,
                         'completedAreaCodes': self.codes,
                         'observations': self.observations}

    def validate(self):
        M['validate_final_metadata'](self.boundary, self.prior, self.status,
                                     self.manifest, self.codes, self.observations)

    def test_clean_terminal_child_matches_exact_new_area_set(self):
        self.validate()

    def test_partial_or_failed_child_never_advances(self):
        for change in ({'exitCode': 1}, {'exitCode': 2, 'error': 'HTTP 429'},
                       {'rateLimited': True}, {'pendingAreas': 1},
                       {'requestsThisRun': 0}, {'requestsThisRun': 61}):
            with self.subTest(change=change):
                old = dict(self.status)
                self.status.update(change)
                with self.assertRaisesRegex(RuntimeError, 'terminal'):
                    self.validate()
                self.status = old

    def test_wrong_area_or_source_or_manifest_blocks(self):
        self.status['lastAreaCode'] = self.codes[1]
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.validate()
        self.status['lastAreaCode'] = self.codes[2]
        self.manifest['sourceSeedSha256'] = 'x' * 64
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.validate()

    def test_duplicate_seed_and_prior_page_drift_block(self):
        self.codes[1] = self.codes[0]
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.validate()
        self.codes[1] = '120000000000'
        self.observations[self.codes[0]] = {'storedFileSha256': 'changed'}
        self.manifest['observations'] = self.observations
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.validate()

    def test_zero_pending_cannot_be_terminal_successor(self):
        self.prior['observations'] = dict(self.observations)
        self.boundary['pendingAreas'] = 0
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            self.validate()


class BoundaryAttestationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.original_v3 = SCOPE['V3']
        self.v3 = dict(self.original_v3)
        self.seed = self.put('national-area-tree-seeds-20261119.json', {'seeds': []})
        self.put('area-tree-20261119/manifest.json', {'complete': True})
        self.put('batch-runs/stage-handoff.status.json', {'phase': 'blocked'})
        self.put('batch-runs/observed-stage-handoff.status.json', {'phase': 'blocked'})
        self.first = self.put(
            'national-area-first-pages-20261119/manifest.json',
            {'sourceSeedSha256': M['digest'](self.seed), 'seedCount': 3289,
             'completedAreaCount': 3288, 'pendingAreaCount': 1})
        self.detail = self.put('national-incremental-details-20261119/manifest.json',
                               {'completedDetailCount': 80})
        self.checkpoint = self.put('batch-runs/interleave-v3-checkpoints/cycle-0001.json',
                                   {'kind': 'mca-interleave-v3-cycle'})
        self.put('batch-runs/interleave-v3-checkpoints/cycle-0001.first-manifest.json',
                 self.first, raw=True)
        self.put('batch-runs/interleave-v3-checkpoints/cycle-0001.detail-manifest.json',
                 self.detail, raw=True)
        self.put('national-area-first-pages-20261119/batch-runs/'
                 'firstpage-20261119-auto-0011.status.json', {'phase': 'finished'})
        self.put('national-incremental-details-20261119/batch-runs/'
                 'inc-20261119-0006.status.json', {'phase': 'finished'})
        self.state = {'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v3',
                      'phase': 'waiting', 'stage': 'first-page-controller',
                      'completedCycles': 1,
                      'checkpointSha256': M['digest'](self.checkpoint),
                      'recoveryAttestationSha256': 'r' * 64,
                      'implementationSha256': {'script.py': 'i' * 64},
                      'nationalComplete': False, 'publishable': False}
        self.status = self.put('batch-runs/interleave-v3.status.json', self.state)
        self.report = {'assessment': {'state': 'candidate', 'pendingAreas': 1},
                       'statusSha256': M['digest'](self.status),
                       'firstManifestSha256': M['digest'](self.first),
                       'lastCheckpointSha256': self.state['checkpointSha256'],
                       'nextFirstPageRunId': 'firstpage-20261119-auto-0012',
                       'nextDetailRunId': 'inc-20261119-0007'}
        self.v3.update({
            'modules': lambda: {'fetcher': {'exclusive_run_lock':
                                            lambda _path: contextlib.nullcontext()}},
            'verify_migration': lambda _root, _modules:
            ({'seedSha256': M['digest'](self.seed)}, 'r' * 64),
            'verify_history': lambda *_args: self.state['checkpointSha256'],
            'audit_existing_details': lambda *_args, **_kwargs: 80,
            'implementation': lambda: self.state['implementationSha256'],
        })
        self.patch_v3 = patch.dict(SCOPE, {'V3': self.v3})
        self.patch_v3.start()
        self.addCleanup(self.patch_v3.stop)

    def put(self, relative, value, *, raw=False):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        content = value if raw else (json.dumps(value) + '\n').encode('utf-8')
        path.write_bytes(content)
        return content

    def build(self, *, runtime=safe_runtime):
        return M['build_boundary_attestation'](
            self.root, assess=lambda _root: self.report, runtime=runtime)

    def test_quiet_boundary_binds_checkpoint_and_old_failures(self):
        attestation = self.build()
        self.assertEqual(attestation['terminalFirstRunId'],
                         'firstpage-20261119-auto-0012')
        self.assertEqual(attestation['pendingAreas'], 1)
        self.assertEqual(attestation['checkpointInventorySha256'],
                         M['checkpoint_inventory'](self.root, 1))
        self.assertFalse(attestation['publishable'])
        self.assertEqual(json.loads((self.root / 'batch-runs/stage-handoff.status.json')
                                    .read_bytes())['phase'], 'blocked')

    def test_enabled_scheduler_or_process_blocks_without_attestation(self):
        enabled = safe_runtime()
        enabled['tasks']['v3']['state'] = 'Ready'
        running = safe_runtime()
        running['processes'] = [{'pid': 1}]
        for runtime in (enabled, running):
            with self.subTest(runtime=runtime):
                with self.assertRaises(RuntimeError):
                    self.build(runtime=lambda: runtime)
                self.assertFalse((self.root / M['ATTEST_REL']).exists())

    def test_checkpoint_or_report_drift_blocks(self):
        checkpoint_path = (self.root /
                           'batch-runs/interleave-v3-checkpoints/cycle-0001.json')
        checkpoint_path.write_bytes(checkpoint_path.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'checkpoint'):
            self.build()
        self.assertFalse((self.root / M['ATTEST_REL']).exists())

    def test_arm_is_exclusive_and_preserves_old_states(self):
        before = [(self.root / path).read_bytes() for path in M['OLD_STATES']]
        result = M['arm_boundary'](self.root, assess=lambda _root: self.report,
                                    runtime=safe_runtime)
        self.assertEqual(result['state'], 'armed')
        saved = json.loads((self.root / M['ATTEST_REL']).read_bytes())
        self.assertEqual(saved['pendingAreas'], 1)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            M['arm_boundary'](self.root, assess=lambda _root: self.report,
                              runtime=safe_runtime)
        self.assertEqual(before, [(self.root / path).read_bytes()
                                  for path in M['OLD_STATES']])

    def test_armed_boundary_is_reverified_before_any_final_request(self):
        M['arm_boundary'](self.root, assess=lambda _root: self.report,
                          runtime=safe_runtime)
        verified = M['verify_armed_boundary'](
            self.root, assess=lambda _root: self.report, runtime=safe_runtime)
        self.assertEqual(verified['boundary']['pendingAreas'], 1)
        self.assertEqual(verified['boundaryAttestationSha256'],
                         M['digest']((self.root / M['ATTEST_REL']).read_bytes()))
        with self.assertRaisesRegex(RuntimeError, 'disabled'):
            M['verify_armed_boundary'](
                self.root, assess=lambda _root: self.report,
                runtime=lambda: {**safe_runtime(),
                                 'tasks': {**safe_runtime()['tasks'],
                                           'v3': {'state': 'Ready'}}})
        old = self.root / M['OLD_STATES'][0]
        old.write_bytes(old.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'attestation'):
            M['verify_armed_boundary'](
                self.root, assess=lambda _root: self.report, runtime=safe_runtime)

    def test_armed_boundary_rejects_noncanonical_bytes(self):
        M['arm_boundary'](self.root, assess=lambda _root: self.report,
                          runtime=safe_runtime)
        path = self.root / M['ATTEST_REL']
        path.write_bytes(path.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'canonical'):
            M['verify_armed_boundary'](
                self.root, assess=lambda _root: self.report, runtime=safe_runtime)

    def test_scheduler_reenabled_before_write_blocks(self):
        calls = 0
        def runtime():
            nonlocal calls
            calls += 1
            if calls == 1:
                return safe_runtime()
            result = safe_runtime()
            result['tasks']['v3']['state'] = 'Ready'
            return result
        with self.assertRaisesRegex(RuntimeError, 'disabled'):
            M['arm_boundary'](self.root, assess=lambda _root: self.report,
                              runtime=runtime)
        self.assertEqual(calls, 2)
        self.assertFalse((self.root / M['ATTEST_REL']).exists())

    def test_current_collection_is_not_due_and_never_writes(self):
        self.state['phase'] = 'running'
        self.put('batch-runs/interleave-v3.status.json', self.state)
        self.put('national-area-first-pages-20261119/manifest.json',
                 {'pendingAreaCount': 3131})
        result = M['check_final'](self.root,
                                  runtime=lambda: self.fail('no Windows probe needed'))
        self.assertEqual(result['state'], 'not_due')
        self.assertEqual(result['pendingAreas'], 3131)
        self.assertFalse((self.root / M['ATTEST_REL']).exists())

    def test_missing_attestation_at_terminal_boundary_blocks(self):
        with self.assertRaisesRegex(RuntimeError, 'attestation absent'):
            M['check_final'](self.root, runtime=safe_runtime)


class RuntimeGuardTests(unittest.TestCase):
    def test_quiet_runtime_requires_disabled_task_and_no_collector(self):
        M['quiet_runtime'](safe_runtime())
        for value in (None, {}, {'tasks': None},
                      {'tasks': {'v3': {'state': 'Disabled'}}},
                      {'tasks': {'v3': {'state': 'Running'}}, 'processes': []},
                      {**safe_runtime(), 'processes': [{'pid': 42}]}):
            with self.subTest(value=value), self.assertRaises(RuntimeError):
                M['quiet_runtime'](value)

    def test_enabled_old_task_blocks_without_process(self):
        for name in ('stage', 'observed', 'v2'):
            with self.subTest(name=name):
                observation = safe_runtime()
                observation['tasks'][name]['state'] = 'Ready'
                with self.assertRaisesRegex(RuntimeError, 'disabled'):
                    M['quiet_runtime'](observation)

    def test_cli_error_does_not_echo_private_path(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = M['main'](['--check-final', '--root', folder.name])
        self.assertEqual(result, 2)
        parsed = json.loads(output.getvalue())
        self.assertEqual(parsed['reasonCode'],
                         'final_handoff_evidence_unavailable_or_invalid')
        self.assertNotIn(folder.name, output.getvalue())


if __name__ == '__main__':
    unittest.main()
