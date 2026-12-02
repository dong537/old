"""Offline final-batch controller tests using private fixtures and fake runners."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(PROJECT / 'scripts/run-mca-final-firstpage-v1.py'),
                   run_name='mca_final_firstpage_test')
PRE = M['PRE']
V3 = PRE['V3']


class FinalFirstPageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.old = {}
        for relative, value in (
                ('batch-runs/interleave-v3.status.json', {'phase': 'waiting'}),
                ('batch-runs/stage-handoff.status.json', {'phase': 'blocked'}),
                ('batch-runs/observed-stage-handoff.status.json', {'phase': 'blocked'}),
                ('national-incremental-details-20261119/manifest.json',
                 {'completedDetailCount': 80}),
                ('national-area-tree-seeds-20261119.json', {'seedCount': 3289}),
                ('area-tree-20261119/manifest.json', {'treeWalkComplete': True}),
                ('hourly-request-budget.json',
                 {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                  'requestStartedAtUtc': []}),
                ('national-area-first-pages-20261119/manifest.json',
                 {'pendingAreaCount': 20})):
            self.old[relative] = self.put(relative, value)
        for path in (*V3['checkpoint_paths'](self.root, 1),
                     self.root / V3['FIRST_REL'] / 'batch-runs' /
                     (V3['first_id'](1) + '.status.json'),
                     self.root / V3['DETAIL_REL'] / 'batch-runs' /
                     (V3['detail_id'](1) + '.status.json')):
            self.put(path.relative_to(self.root), {'frozen': True})
        self.run_id = V3['first_id'](2)
        self.boundary = {
            'schemaVersion': 1, 'kind': 'mca-v3-firstpage-boundary-v1',
            'completedCycles': 1, 'seedCount': 3289,
            'priorCompletedAreas': 3269, 'pendingAreas': 20,
            'terminalFirstRunId': self.run_id,
            'unstartedDetailRunId': V3['detail_id'](2),
            'v3StatusSha256': PRE['digest'](self.old['batch-runs/interleave-v3.status.json']),
            'priorDetailManifestSha256': PRE['digest'](
                self.old['national-incremental-details-20261119/manifest.json']),
            'seedSha256': PRE['digest'](self.old['national-area-tree-seeds-20261119.json']),
            'treeManifestSha256': PRE['digest'](self.old['area-tree-20261119/manifest.json']),
            'oldStateSha256': {name: PRE['digest'](self.old[name])
                               for name in PRE['OLD_STATES']},
            'checkpointInventorySha256': PRE['checkpoint_inventory'](self.root, 1),
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }
        self.attest_raw = self.put(PRE['ATTEST_REL'], self.boundary)
        self.calls = []

    def put(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = (json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
        path.write_bytes(raw)
        return raw

    def verifier(self, root, *, runtime=None):
        self.assertEqual(root, self.root)
        return {'boundary': self.boundary,
                'boundaryAttestationSha256': PRE['digest'](self.attest_raw)}

    def runner(self, root, run_id, *, max_areas, max_requests, interval, jitter,
               exit_code=0, requests=25, saved=20, rate_limited=False,
               error=None, budget_reached=False):
        self.calls.append((root, run_id, max_areas, max_requests, interval, jitter))
        result = {
            'runId': run_id, 'phase': 'finished', 'exitCode': exit_code,
            'sourceSeedSha256': self.boundary['seedSha256'],
            'seedCount': 3289, 'reusedCache': 3269,
            'attemptedAreas': saved, 'newlySaved': saved,
            'pendingAreas': 20 - saved, 'requestsThisRun': requests,
            'requestBudgetReached': budget_reached,
            'rateLimited': rate_limited, 'error': error,
        }
        self.put(V3['FIRST_REL'] / 'batch-runs' / (run_id + '.status.json'), result)
        self.put(V3['FIRST_REL'] / 'manifest.json',
                 {'pendingAreaCount': 20 - saved, 'completedAreaCount': 3269 + saved})
        if requests:
            timestamp = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
            self.put('hourly-request-budget.json',
                     {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                      'requestStartedAtUtc': [timestamp] * requests})
        return result

    def run_with(self, **kwargs):
        return M['run_final'](
            self.root, verifier=self.verifier,
            runner=lambda *args, **options: self.runner(*args, **options, **kwargs))

    def assert_old_bytes_preserved(self):
        for relative, original in self.old.items():
            if relative == 'national-area-first-pages-20261119/manifest.json':
                continue
            if relative == 'hourly-request-budget.json':
                continue
            self.assertEqual((self.root / relative).read_bytes(), original)

    def reviewed(self):
        child_path = (self.root / V3['FIRST_REL'] / 'batch-runs' /
                      (self.run_id + '.status.json'))
        return {
            'state': 'ready_for_handoff',
            'boundaryAttestationSha256': PRE['digest'](self.attest_raw),
            'terminalStatusSha256': PRE['digest'](child_path.read_bytes()),
            'terminalManifestSha256': PRE['digest'](
                (self.root / V3['FIRST_REL'] / 'manifest.json').read_bytes()),
            'firstPageInventorySha256': 'b' * 64,
            'completedAreaCount': 3289,
        }

    def test_twenty_pages_allow_multiple_clock_heads_without_detail_requests(self):
        result = self.run_with(requests=26)
        self.assertEqual(result['phase'], 'awaiting_final_audit')
        self.assertEqual(result['pendingAreas'], 0)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0][2:], (20, 60, 60, 10))
        self.assertFalse((self.root / V3['DETAIL_REL'] / 'batch-runs' /
                          (self.boundary['unstartedDetailRunId'] + '.status.json')).exists())
        self.assert_old_bytes_preserved()

    def test_site_lock_remains_held_through_runner_and_review(self):
        fetcher = M['FIRST']['FETCHER']
        def assert_locked(_root):
            with self.assertRaises(fetcher['FetchError']):
                with fetcher['exclusive_run_lock'](_root):
                    self.fail('site lock must remain held')
        def guarded_runner(root, run_id, **options):
            assert_locked(root)
            return self.runner(root, run_id, **options, requests=26)
        result = M['run_final'](self.root, verifier=self.verifier,
                                runner=guarded_runner)
        self.assertEqual(result['phase'], 'awaiting_final_audit')
        reviewed = self.reviewed()
        def guarded_review(root, runtime=None):
            assert_locked(root)
            return reviewed
        self.assertEqual(M['finalize'](self.root, reviewer=guarded_review)['phase'],
                         'finished')

    def test_independent_final_audit_finishes_without_starting_downstream(self):
        self.run_with(requests=26)
        reviewed = self.reviewed()
        result = M['finalize'](self.root, reviewer=lambda _root, runtime=None: reviewed)
        self.assertEqual(result['phase'], 'finished')
        self.assertFalse(result['downstreamStarted'])
        self.assertTrue((self.root / M['PROOF_REL']).is_file())
        gate = M['verify_finished'](
            self.root, reviewer=lambda _root, runtime=None: reviewed)
        self.assertEqual(gate['state'], 'finished_verified')
        self.assertEqual(gate['terminalProofSha256'], result['proofSha256'])
        self.assert_old_bytes_preserved()

    def test_probe_gate_rejects_unfinalized_and_tampered_proofs(self):
        self.run_with(requests=26)
        with self.assertRaisesRegex(RuntimeError, 'not finished'):
            M['verify_finished'](
                self.root, reviewer=lambda *_a, **_k: self.fail('no review'))
        reviewed = self.reviewed()
        M['finalize'](self.root, reviewer=lambda _root, runtime=None: reviewed)
        proof_path = self.root / M['PROOF_REL']
        proof_path.write_bytes(proof_path.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'proof is invalid'):
            M['verify_finished'](
                self.root, reviewer=lambda *_a, **_k: self.fail('no review'))

    def test_probe_gate_rejects_independent_review_drift(self):
        self.run_with(requests=26)
        reviewed = self.reviewed()
        M['finalize'](self.root, reviewer=lambda _root, runtime=None: reviewed)
        drift = {**reviewed, 'terminalManifestSha256': 'c' * 64}
        with self.assertRaisesRegex(RuntimeError, 'independently audited'):
            M['verify_finished'](
                self.root, reviewer=lambda _root, runtime=None: drift)

    def test_finalize_detects_manifest_mutation_after_review(self):
        self.run_with(requests=26)
        reviewed = self.reviewed()
        def drifting_review(_root, runtime=None):
            self.put(V3['FIRST_REL'] / 'manifest.json', {'changed': True})
            return reviewed
        with self.assertRaisesRegex(RuntimeError, 'audit disagrees'):
            M['finalize'](self.root, reviewer=drifting_review)
        self.assertFalse((self.root / M['PROOF_REL']).exists())
        _raw, state = M['read'](self.root / M['STATUS_REL'])
        self.assertEqual(state['phase'], 'awaiting_final_audit')

    def test_clean_capacity_yield_is_not_retried_or_called_site_failure(self):
        result = self.run_with(exit_code=1, saved=15, requests=60,
                               budget_reached=True)
        self.assertEqual(result['phase'], 'capacity_yield')
        self.assertEqual(result['pendingAreas'], 5)
        self.assertEqual(len(self.calls), 1)
        with self.assertRaisesRegex(RuntimeError, 'already started'):
            self.run_with()
        self.assertEqual(len(self.calls), 1)
        self.assert_old_bytes_preserved()

    def test_429_and_failed_child_block_without_retry(self):
        result = self.run_with(exit_code=2, saved=4, requests=6,
                               rate_limited=True, error='HTTP 429')
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'child_failed')
        self.assertEqual(len(self.calls), 1)
        self.assert_old_bytes_preserved()

    def test_forged_zero_request_success_is_blocked(self):
        result = self.run_with(exit_code=0, saved=20, requests=0)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'invalid_child')
        self.assertEqual(len(self.calls), 1)

    def test_reported_requests_without_ledger_change_are_blocked(self):
        original_ledger = self.old['hourly-request-budget.json']
        def false_ledger(root, run_id, **options):
            result = self.runner(root, run_id, **options, requests=26)
            (self.root / 'hourly-request-budget.json').write_bytes(original_ledger)
            return result
        result = M['run_final'](self.root, verifier=self.verifier,
                                runner=false_ledger)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['errorType'], 'RuntimeError')
        self.assertEqual(len(self.calls), 1)

    def test_live_default_runner_refuses_alternate_root(self):
        with self.assertRaisesRegex(RuntimeError, 'root differs'):
            M['default_runner'](self.root, self.run_id, max_areas=20,
                                max_requests=60, interval=60, jitter=10)

    def test_interrupted_single_page_preserves_partial_child(self):
        def interrupted(root, run_id, **options):
            self.calls.append((root, run_id))
            self.put(V3['FIRST_REL'] / 'batch-runs' / (run_id + '.status.json'),
                     {'phase': 'running', 'newlySaved': 1})
            self.put(V3['FIRST_REL'] / 'area-110000000000/pages/00001.json',
                     {'source': 'partial'})
            raise OSError('interrupted after page write')
        result = M['run_final'](self.root, verifier=self.verifier,
                                runner=interrupted)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['errorType'], 'OSError')
        self.assertTrue((self.root / V3['FIRST_REL'] /
                         'area-110000000000/pages/00001.json').is_file())
        self.assertEqual(len(self.calls), 1)
        self.assert_old_bytes_preserved()

    def test_source_sha_drift_blocks_and_preserves_old_state(self):
        def drift(root, run_id, **options):
            result = self.runner(root, run_id, **options)
            self.put('national-area-tree-seeds-20261119.json', {'changed': True})
            return result
        result = M['run_final'](self.root, verifier=self.verifier, runner=drift)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['errorType'], 'RuntimeError')
        self.assertEqual(len(self.calls), 1)
        self.assertEqual((self.root / 'batch-runs/interleave-v3.status.json').read_bytes(),
                         self.old['batch-runs/interleave-v3.status.json'])

    def test_invalid_preflight_sends_no_requests_and_writes_no_controller(self):
        def denied(_root, *, runtime=None):
            raise RuntimeError('boundary changed')
        with self.assertRaisesRegex(RuntimeError, 'boundary changed'):
            M['run_final'](self.root, verifier=denied,
                            runner=lambda *_a, **_k: self.fail('no request'))
        self.assertFalse((self.root / M['STATUS_REL']).exists())
        self.assert_old_bytes_preserved()

    def test_default_cli_does_not_send_requests(self):
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        self.assertEqual(M['main'](['--root', empty.name]), 2)
        self.assertFalse((Path(empty.name) / M['STATUS_REL']).exists())


if __name__ == '__main__':
    unittest.main()
