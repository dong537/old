"""Offline behavior tests for the V3-gated level-three child probe."""

import base64
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
M = runpy.run_path(str(PROJECT / 'scripts/probe-mca-level3-children-v3.py'),
                   run_name='mca_level3_probe_v3_test')
OVERLAY = runpy.run_path(str(PROJECT / 'scripts/build-mca-level4-overlay-seeds.py'),
                         run_name='mca_level3_probe_v3_overlay_test')
API = 'https://yanglao.mca.gov.cn/ylxxptapi/console/area/childs/'


def node(identifier, parent, level, name, code):
    return {'id': identifier, 'pid': parent, 'level': level,
            'name': name, 'sbcode': code}


def wrapper(parent, children):
    body = {'code': 0, 'data': children}
    raw = json.dumps(body, ensure_ascii=False).encode('utf-8')
    return {'schemaVersion': 1, 'parentId': parent,
            'sourceUrl': API + parent, 'method': 'GET',
            'httpStatus': 200, 'fetchedAtUtc': '2026-11-20T00:00:00+00:00',
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'responseSha256': hashlib.sha256(raw).hexdigest(),
            'response': body}


class Flag:
    def __init__(self):
        self.value = False

    def is_set(self):
        return self.value

    def set(self):
        self.value = True


class FakeLimiter:
    def __init__(self):
        self.requests_started = 0
        self.exhausted = Flag()
        self.blocked = Flag()
        self.block_reason = None
        self.cooldown_until_utc = None

    def trip(self):
        self.blocked.set()
        self.block_reason = 'HTTP 429'
        self.cooldown_until_utc = '2026-11-20T02:00:00+00:00'


class V3Level3ProbeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tree = self.root / 'area-tree-20261119'
        self.probe = self.root / M['PROBE_NAME']
        responses = self.tree / 'responses'
        responses.mkdir(parents=True)
        children = {
            '-1': [node('province', '-1', 1, '广东省', '440000000000')],
            'province': [node('city', 'province', 2, '广州市', '440100000000')],
            'city': [node('county-a', 'city', 3, '甲区', '440101000000'),
                     node('county-b', 'city', 3, '乙区', '440102000000')],
        }
        for parent, rows in children.items():
            (responses / f'{parent}.json').write_text(
                json.dumps(wrapper(parent, rows), ensure_ascii=False),
                encoding='utf-8')
        (self.tree / 'manifest.json').write_text(json.dumps({
            'schemaVersion': 1, 'scope': 'coded-mainland-roots-through-level-3',
            'maxLevel': 3, 'treeWalkComplete': True, 'rateLimited': False,
            'lastError': None, 'pendingParentIds': [], 'savedResponses': 3,
            'discoveredNodes': 4, 'rootNodes': 1,
            'queryableRootNodes': 1, 'excludedRootNodes': 0,
            'auditedAtUtc': '2026-11-20T00:00:00+00:00'}), encoding='utf-8')
        runs = self.root / 'batch-runs'
        runs.mkdir()
        (runs / 'stage-handoff.status.json').write_text(
            json.dumps({'phase': 'blocked', 'firstPageExitCode': None}), encoding='utf-8')
        (runs / 'observed-stage-handoff.status.json').write_text(
            json.dumps({'phase': 'blocked'}), encoding='utf-8')
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': []}), encoding='utf-8')
        self.report = {'state': 'ready_for_handoff', 'readOnly': True,
                       'publishable': False, 'completedAreaCount': 3289,
                       'boundaryAttestationSha256': 'a' * 64,
                       'terminalStatusSha256': 'b' * 64,
                       'terminalManifestSha256': 'c' * 64,
                       'firstPageInventorySha256': 'd' * 64}
        self.final_report = {'state': 'finished_verified', 'readOnly': True,
                             'publishable': False, 'completedAreaCount': 3289,
                             'boundaryAttestationSha256': 'a' * 64,
                             'finalStatusSha256': 'e' * 64,
                             'terminalProofSha256': 'f' * 64}
        self.calls = []

    def verify(self, _root):
        return self.report

    def final_verify(self, _root):
        return self.final_report

    def fetch(self, parent, limiter, _timeout):
        self.calls.append(parent)
        limiter.requests_started += 1
        children = ([node('town', 'county-a', 4, '甲镇', '440101001000')]
                    if parent == 'county-a' else [])
        return wrapper(parent, children)

    def run_probe(self, number, *, max_parents=20, fetch=None, verify=None,
                  final_verify=None):
        return M['run_batch'](self.root, number, FakeLimiter(),
                              fetch=fetch or self.fetch,
                              verify=verify or self.verify,
                              final_verify=final_verify or self.final_verify,
                              max_parents=max_parents, timeout=1)

    def test_partial_then_complete_with_old_blocked_states_untouched(self):
        old_stage = (self.root / 'batch-runs/stage-handoff.status.json').read_bytes()
        first = self.run_probe(1, max_parents=1)
        self.assertEqual(first['outcome'], 'partial')
        self.assertEqual(first['savedResponses'], 1)
        self.assertEqual(self.calls, ['county-a'])
        second = self.run_probe(2, max_parents=1)
        self.assertEqual(second['outcome'], 'complete')
        self.assertEqual(self.calls, ['county-a', 'county-b'])
        manifest = json.loads((self.probe / 'manifest.json').read_text(encoding='utf-8'))
        binding = M['finished_handoff_digest'](self.report, self.final_report)
        self.assertEqual(manifest['sourceHandoffSha256'], binding)
        self.assertEqual(second['sourceHandoffSha256'], binding)
        self.assertEqual(manifest['level4NodeCount'], 1)
        self.assertEqual((self.root / 'batch-runs/stage-handoff.status.json').read_bytes(),
                         old_stage)
        self.assertEqual(OVERLAY['preflight'](self.tree, self.probe)['status'], 'ready')

    def test_missing_or_invalid_handoff_blocks_before_request_or_status(self):
        for report in ({'state': 'not_due'},
                       {'state': 'ready_for_handoff', 'readOnly': False,
                        'publishable': False, 'completedAreaCount': 3289},
                       None):
            with self.subTest(report=report):
                with self.assertRaises(RuntimeError):
                    self.run_probe(1, verify=lambda _root, item=report: item)
                self.assertEqual(self.calls, [])
                self.assertFalse(self.probe.exists())

    def test_unfinalized_or_mismatched_controller_proof_blocks_first_request(self):
        for final in ({'state': 'waiting'},
                      {**self.final_report, 'boundaryAttestationSha256': '0' * 64},
                      None):
            with self.subTest(final=final):
                with self.assertRaises(RuntimeError):
                    self.run_probe(1, final_verify=lambda _root, item=final: item)
                self.assertEqual(self.calls, [])
                self.assertFalse(self.probe.exists())

    def test_handoff_drift_blocks_resume_before_request(self):
        self.run_probe(1, max_parents=1)
        self.report = {**self.report, 'terminalManifestSha256': 'e' * 64}
        with self.assertRaisesRegex(RuntimeError, 'another V3 handoff'):
            self.run_probe(2, max_parents=1)
        self.assertEqual(self.calls, ['county-a'])
        self.assertFalse((self.probe / 'batch-runs/batch-0002.status.json').exists())

    def test_final_controller_proof_drift_blocks_resume_before_request(self):
        self.run_probe(1, max_parents=1)
        self.final_report = {**self.final_report, 'terminalProofSha256': '0' * 64}
        with self.assertRaisesRegex(RuntimeError, 'another V3 handoff'):
            self.run_probe(2, max_parents=1)
        self.assertEqual(self.calls, ['county-a'])

    def test_official_tree_drift_blocks_resume_before_request(self):
        self.run_probe(1, max_parents=1)
        path = self.tree / 'responses/city.json'
        changed = json.loads(path.read_text(encoding='utf-8'))
        changed['response']['data'][0]['name'] = '来源已改变'
        path.write_text(json.dumps(changed, ensure_ascii=False), encoding='utf-8')
        with self.assertRaises((RuntimeError, ValueError)):
            self.run_probe(2, max_parents=1)
        self.assertEqual(self.calls, ['county-a'])
        self.assertFalse((self.probe / 'batch-runs/batch-0002.status.json').exists())

    def test_429_trips_shared_cooldown_and_blocks_without_retry(self):
        limiter = FakeLimiter()
        def fail(parent, current, _timeout):
            self.calls.append(parent)
            current.requests_started += 1
            current.trip()
            raise M['CORE']['FetchError']('HTTP 429')
        status = M['run_batch'](self.root, 1, limiter, fetch=fail,
                                verify=self.verify, final_verify=self.final_verify,
                                max_parents=2, timeout=1)
        self.assertEqual(status['outcome'], 'blocked')
        self.assertTrue(status['rateLimited'])
        self.assertEqual(self.calls, ['county-a'])
        self.assertTrue((self.root / 'rate-limit.json').exists())
        with self.assertRaises(M['CORE']['FetchError']):
            self.run_probe(2)
        self.assertEqual(self.calls, ['county-a'])

    def test_unknown_request_outcome_blocks_resume(self):
        def interrupted(parent, limiter, _timeout):
            self.calls.append(parent)
            limiter.requests_started += 1
            raise KeyboardInterrupt()
        first = self.run_probe(1, fetch=interrupted)
        self.assertEqual(first['outcome'], 'blocked')
        self.assertIn('KeyboardInterrupt', first['error'])
        with self.assertRaisesRegex(RuntimeError, 'blocked'):
            self.run_probe(2)
        self.assertEqual(self.calls, ['county-a'])

    def test_terminated_running_batch_requires_manual_audit(self):
        self.run_probe(1, max_parents=1)
        path = self.probe / 'batch-runs/batch-0001.status.json'
        status = json.loads(path.read_text(encoding='utf-8'))
        status['phase'] = 'running'
        status['outcome'] = None
        path.write_text(json.dumps(status), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'unfinished'):
            self.run_probe(2)
        self.assertEqual(self.calls, ['county-a'])

    def test_handoff_changes_after_first_response_stops_before_next(self):
        checks = 0
        def drifting(_root):
            nonlocal checks
            checks += 1
            return (self.report if checks < 3 else
                    {**self.report, 'terminalStatusSha256': 'e' * 64})
        status = self.run_probe(1, verify=drifting)
        self.assertEqual(status['outcome'], 'blocked')
        self.assertEqual(self.calls, ['county-a'])
        self.assertEqual(status['savedResponses'], 1)
        self.assertTrue((self.probe / 'responses/county-a.json').exists())

    def test_handoff_fingerprint_is_deterministic_and_private(self):
        self.assertEqual(
            M['finished_handoff_digest'](self.report, self.final_report),
            M['finished_handoff_digest'](dict(self.report), dict(self.final_report)))
        self.assertFalse(self.probe.exists())

    def test_runtime_removes_only_current_identified_probe(self):
        observed = {'tasks': {'v3': {'state': 'Disabled'}}, 'processes': [
            {'pid': 7, 'commandLine': 'python scripts/probe-mca-level3-children-v3.py'},
            {'pid': 8, 'commandLine': 'python scripts/probe-mca-level3-children-v3.py'},
            {'pid': 7, 'commandLine': 'python unrelated.py'},
        ]}
        filtered = M['ignore_current_probe'](observed, own_pid=7)
        self.assertEqual(len(filtered['processes']), 2)
        self.assertEqual(len(observed['processes']), 3)
        with self.assertRaisesRegex(RuntimeError, 'invalid'):
            M['ignore_current_probe']({'processes': [None]}, own_pid=7)


if __name__ == '__main__':
    unittest.main()
