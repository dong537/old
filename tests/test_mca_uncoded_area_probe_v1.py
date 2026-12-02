"""Offline behavior tests for the isolated unencoded MCA area probe."""

from __future__ import annotations

import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/probe-mca-uncoded-area-codes-v1.py'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')
    path.write_bytes(raw)
    return sha(raw)


def wrapper(page, code, rows, *, endpoint='list'):
    response = {'code': 0, 'data': {'current': page, 'size': 10,
                'total': len(rows), 'records': rows}}
    raw = json.dumps(response, ensure_ascii=False).encode('utf-8')
    stamp = datetime.now(timezone.utc).isoformat()
    return {'schemaVersion': 1, 'requestedAtUtc': stamp,
            'fetchedAtUtc': stamp, 'httpStatus': 200,
            'request': {'url': 'https://yanglao.mca.gov.cn/ylxxptapi/ylfwpt/ylfw/queryOrganizationDataList',
                        'method': 'POST', 'params': {'current': page, 'size': 10,
                            'areaCode': code, 'checkSort': 1}},
            'responseSha256': sha(raw),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': response}


class UncodedAreaProbeTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('offline')).start()
        patch.object(socket, 'create_connection', side_effect=AssertionError('offline')).start()
        self.module = runpy.run_path(str(SCRIPT), run_name='mca_uncoded_probe_test')
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'private'
        self.root.mkdir()
        self.target = Path(temporary.name) / 'newdata'
        self.calls = []
        self.lock_stack = []
        self.lock_order = []
        self.limiter_args = []
        self.codes = ['150702000000', '231121000000', '420304000000',
                      '999999000000']
        self.candidate_sha = self.make_sources()
        put(self.root / 'hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': []})

    def make_sources(self):
        seed_path = self.root / 'national-area-tree-seeds-20261119.json'
        seed_sha = put(seed_path, {'seedCount': 2, 'seeds': [
            {'sbcode': '440000000000'}, {'sbcode': '420304000000'}]})
        tree_sha = put(self.root / 'area-tree-20261119/manifest.json',
                       {'source': 'fixture'})
        nodes = []
        for i, code in enumerate(self.codes):
            node_id = f'{i + 1:032x}'
            raw_node = {'id': node_id, 'pid': 'parent',
                        'code': f'{node_id}:{code}', 'name': f'place-{i}'}
            tree_response = {'code': 0, 'data': [raw_node]}
            tree_body = json.dumps(tree_response).encode('utf-8')
            tree_wrapper = {'responseSha256': sha(tree_body),
                'rawBodyBase64': base64.b64encode(tree_body).decode('ascii'),
                'response': tree_response}
            tree_path = f'area-tree-20261119/responses/{node_id}.json'
            put(self.root / tree_path, tree_wrapper)
            pages = []
            if i in (0, 1):
                page_path = (f'national-area-first-pages-20261119/'
                             f'area-150000000000/pages/{i+1:05d}.json')
                page = wrapper(1, '150000000000', [
                    {'axbe0001': f'ORG{i}', 'areaCode': code}])
                page_sha = put(self.root / page_path, page)
                pages = [{'sourcePagePath': page_path,
                    'sourceFileSha256': page_sha,
                    'responseSha256': page['responseSha256'],
                    'fetchedAtUtc': page['fetchedAtUtc'],
                    'requestAreaCode': '150000000000',
                    'pageNumber': 1, 'rowCount': 1}]
            nodes.append({'sourceNodeId': node_id, 'sourceParentNodeId': 'parent',
                'level': 3, 'name': f'place-{i}', 'rawNode': raw_node,
                'rawCodeSuffix': code, 'sourceResponsePath': tree_path,
                'sourceResponseSha256': sha(tree_body),
                'seedCodeConflict': {'sbcode': code} if i == 2 else None,
                'observedListRows': {'rowCount': len(pages), 'pages': pages}})
        doc = {'schemaVersion': 1, 'kind': 'mca-uncoded-area-code-candidates',
               'candidateCodeStatus': 'unverified_raw_code_suffix_not_query_seed',
               'sourceSeedPath': seed_path.name, 'sourceSeedSha256': seed_sha,
               'sourceTreeManifestPath': 'area-tree-20261119/manifest.json',
               'sourceTreeManifestSha256': tree_sha,
               'counts': {'queryableSeeds': 2, 'uncodedNodes': 4},
               'uncodedNodes': nodes, 'unmatchedListAreaCodes': [
                   {'rawAreaCode': '140202000000', 'rowCount': 1, 'pages': []}],
               'nationalComplete': False, 'snapshotVerified': False,
               'publishable': False}
        return put(self.root / 'research/uncoded-area-code-candidates-20261120.json', doc)

    def locks(self):
        def make(name):
            @contextmanager
            def hold(_path):
                self.lock_stack.append(name)
                self.lock_order.append(name)
                try:
                    yield
                finally:
                    self.lock_stack.pop()
            return hold
        return tuple(make(name) for name in ('stage', 'tree', 'site'))

    def runtime_observer(self):
        core = self.module['CORE']
        attester = core['ATTEST']
        names = set(attester['V5']['PROBE']['TASK_NAMES']) | {attester['TASK_NAME']}
        return {'tasks': {name: 'Disabled' for name in names}, 'processes': []}

    def limiter_factory(self, interval, jitter, maximum, ledger_path):
        self.limiter_args.append((interval, jitter, maximum, ledger_path))
        owner = self

        class Limiter:
            def __init__(self):
                self.requests_started = 0
                self.blocked = threading.Event()
                self.exhausted = threading.Event()
                self.block_reason = None
                self.cooldown_until_utc = None

            def wait(self):
                state = json.loads(ledger_path.read_bytes())
                current = datetime.now(timezone.utc) - timedelta(minutes=10)
                if state['requestStartedAtUtc']:
                    prior = datetime.fromisoformat(state['requestStartedAtUtc'][-1])
                    current = max(current, prior + timedelta(microseconds=1))
                stamp = current.isoformat()
                state['requestStartedAtUtc'].append(stamp)
                put(ledger_path, state)
                self.requests_started += 1

            def trip(self, reason):
                self.blocked.set()
                self.block_reason = reason
                self.cooldown_until_utc = (datetime.now(timezone.utc)
                                           + timedelta(hours=1)).isoformat()

        return Limiter()

    def transport(self, code, limiter):
        self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
        self.calls.append(code)
        limiter.wait()  # 校时请求
        limiter.wait()  # 列表请求
        return wrapper(1, code, [{'axbe0001': 'ORG-' + code, 'areaCode': code}])

    def run_batch(self, run_id='probe-test-001', **kwargs):
        return self.module['run_batch'](self.root, run_id=run_id,
            expected_candidate_sha=self.candidate_sha,
            transport=kwargs.pop('transport', self.transport),
            limiter_factory=self.limiter_factory, lockers=self.locks(),
            runtime_observer=self.runtime_observer, **kwargs)

    def test_classification_requires_row_evidence_and_rejects_conflict(self):
        report = self.module['check'](self.root,
            expected_candidate_sha=self.candidate_sha)
        self.assertEqual(report['eligibleCodes'], self.codes[:2])
        self.assertEqual(report['heldConflictCodes'], [self.codes[2]])
        self.assertEqual(report['heldNoRowEvidence'], 1)
        self.assertEqual(report['unmatchedRowCodes'], 1)
        self.assertEqual(report['observedCodes'], [])
        self.assertFalse((self.root / 'uncoded-area-code-probe-v1').exists())

    def test_batch_is_serial_and_receipted_then_sidecar_is_idempotent(self):
        result = self.run_batch(max_codes=2, max_requests=4)
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(self.calls, self.codes[:2])
        self.assertEqual(self.limiter_args[0][:3], (60, 10, 4))
        self.assertEqual(self.lock_order, ['stage', 'tree', 'site'])
        verified = self.module['verify_run'](self.root, 'probe-test-001',
            expected_candidate_sha=self.candidate_sha)
        self.assertEqual(verified['observedCodes'], self.codes[:2])
        self.assertEqual(verified['matchingRowCodes'], self.codes[:2])
        report = self.module['sync'](self.root, self.target,
            expected_candidate_sha=self.candidate_sha)
        self.assertEqual(report['sealedRuns'], 1)
        self.assertEqual(report['observedCodes'], 2)
        self.assertTrue(self.module['verify_sync'](self.root, self.target,
            expected_candidate_sha=self.candidate_sha)['verified'])
        self.assertTrue(self.module['sync'](self.root, self.target,
            expected_candidate_sha=self.candidate_sha)['unchanged'])

    def test_403_stops_batch_and_blocks_further_runs(self):
        def forbidden(code, limiter):
            self.calls.append(code)
            limiter.wait()
            raise self.module['FETCHER']['FetchError']('queryOrganizationDataList: HTTP 403')
        result = self.run_batch(transport=forbidden, max_codes=2, max_requests=4)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(self.calls, self.codes[:1])
        self.assertTrue((self.root / 'rate-limit.json').is_file())
        self.assertFalse((self.root / 'uncoded-area-code-probe-v1/runs/probe-test-001/receipt.json').exists())
        with self.assertRaisesRegex(RuntimeError, 'unsealed|blocked'):
            self.module['check'](self.root, expected_candidate_sha=self.candidate_sha)

    def test_yielded_unobserved_code_can_be_collected_in_next_run(self):
        first = self.run_batch(run_id='probe-test-001', max_codes=2, max_requests=2)
        self.assertEqual(first['phase'], 'yielded')
        self.assertEqual(first['completedCodes'], self.codes[:1])
        second = self.run_batch(run_id='probe-test-002', max_codes=2, max_requests=2)
        self.assertEqual(second['phase'], 'finished')
        self.assertEqual(second['completedCodes'], self.codes[1:2])
        report = self.module['check'](self.root,
            expected_candidate_sha=self.candidate_sha)
        self.assertEqual(report['observedCodes'], self.codes[:2])

    def test_mirror_byte_tamper_is_detected(self):
        self.run_batch(max_codes=1, max_requests=2)
        self.module['sync'](self.root, self.target,
                            expected_candidate_sha=self.candidate_sha)
        snapshot = self.module['MIRROR']['load_latest'](self.target)
        blob = self.target / snapshot['files'][0]['objectRelativePath']
        blob.write_bytes(blob.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'SHA'):
            self.module['verify_sync'](self.root, self.target,
                expected_candidate_sha=self.candidate_sha)

    def test_tampering_source_page_or_mirror_fails_closed(self):
        first = self.root / 'national-area-first-pages-20261119/area-150000000000/pages/00001.json'
        first.write_bytes(first.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'SHA|evidence'):
            self.module['check'](self.root, expected_candidate_sha=self.candidate_sha)


if __name__ == '__main__':
    unittest.main()
