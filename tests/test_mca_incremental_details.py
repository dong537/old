"""Offline integration checks for partial-list, raw-byte MCA detail collection."""

import base64
import hashlib
import json
import runpy
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/collect-mca-incremental-details.py'
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'))
BUILDER = runpy.run_path(str(PROJECT / 'scripts/build-mca-area-seeds.py'))
AREA_API = 'https://yanglao.mca.gov.cn/ylxxptapi/console/area/childs/'
PARENT, CHILD = '440000000000', '440100000000'
ONE, TWO, THREE = 'ID000001', 'ID000002', 'ID000003'


class IncrementalDetailsTests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tree = self.root / 'area-tree-20261119'
        (self.tree / 'responses').mkdir(parents=True)
        self._tree('-1', [{'id': 'province', 'pid': '-1', 'level': 1,
                           'name': 'province', 'sbcode': PARENT}])
        self._tree('province', [{'id': 'city', 'pid': 'province', 'level': 2,
                                 'name': 'city', 'sbcode': CHILD}])
        self._tree('city', [])
        (self.tree / 'manifest.json').write_text(json.dumps({
            'schemaVersion': 1, 'scope': 'coded-mainland-roots-through-level-3',
            'maxLevel': 3, 'treeWalkComplete': True, 'rateLimited': False,
            'lastError': None, 'pendingParentIds': [], 'savedResponses': 3,
            'discoveredNodes': 2, 'rootNodes': 1, 'queryableRootNodes': 1,
            'excludedRootNodes': 0, 'auditedAtUtc': '2026-11-19T00:00:00+00:00',
        }), encoding='utf-8')
        self.seed = self.root / 'national-area-tree-seeds-20261119.json'
        self.seed.write_text(json.dumps(BUILDER['build_seeds'](self.tree),
                                        ensure_ascii=False), encoding='utf-8')
        self.first = self.root / 'national-area-first-pages-20261119'
        self.output = self.root / 'national-incremental-details-20261119'
        self._page(PARENT, [ONE, TWO])
        self._manifest()
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [],
        }), encoding='utf-8')
        self.calls = []

    def _tree(self, parent, children):
        body = {'code': 0, 'data': children}
        raw = json.dumps(body).encode()
        (self.tree / 'responses' / f'{parent}.json').write_text(json.dumps({
            'schemaVersion': 1, 'parentId': parent,
            'sourceUrl': AREA_API + parent, 'method': 'GET',
            'httpStatus': 200, 'fetchedAtUtc': '2026-11-18T23:00:00+00:00',
            'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': body,
        }), encoding='utf-8')

    def _page(self, code, identifiers):
        body = {'code': 0, 'data': {'current': 1, 'size': 10,
                'total': len(identifiers),
                'records': [{'axbe0001': item, 'areaCode': code}
                            for item in identifiers]}}
        raw = json.dumps(body, separators=(',', ':')).encode()
        path = self.first / f'area-{code}' / 'pages' / '00001.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            'schemaVersion': 1, 'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.module['FETCHER']['API_BASE'] +
                        self.module['FETCHER']['LIST_PATH'],
                        'method': 'POST', 'params': {'current': 1, 'size': 10,
                                                   'areaCode': code, 'checkSort': 1}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': body,
        }), encoding='utf-8')

    def _manifest(self):
        seed = json.loads(self.seed.read_text(encoding='utf-8'))
        observations = {}
        for item in seed['seeds']:
            code = item['sbcode']
            path = self.first / f'area-{code}' / 'pages' / '00001.json'
            if path.exists():
                observation = FIRST['checked_cached_page'](path, code)
                observation['sourceNodeId'] = item['sourceNodeId']
                observations[code] = observation
        progress = FIRST['progress_document'](
            self.seed, hashlib.sha256(self.seed.read_bytes()).hexdigest(),
            seed['seeds'], observations)
        (self.first / 'manifest.json').write_text(json.dumps(progress), encoding='utf-8')

    def _detail_wrapper(self, endpoint, identifier):
        body = {'code': 0, 'data': {'axbe0001': identifier}}
        raw = json.dumps(body).encode()
        return {
            'schemaVersion': 1, 'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.module['FETCHER']['API_BASE'] + endpoint,
                        'method': 'POST', 'params': {'axbe0001': identifier}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': body,
        }

    def _fake_detail(self, identifier, folder, limiter, timeout, attempts,
                     *, preserve_raw=False):
        self.calls.append((identifier, limiter.interval, attempts, preserve_raw))
        endpoints = {}
        for name in self.module['FETCHER']['DETAIL_PATHS']:
            wrapper = self._detail_wrapper(name, identifier)
            self.module['FETCHER']['save_json'](
                folder / 'detail-checkpoints' / identifier / f'{name}.json', wrapper)
            endpoints[name] = wrapper
        self.module['FETCHER']['save_json'](folder / 'details' / f'{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier, 'endpoints': endpoints,
        })
        return identifier

    def _run(self, run_id, *, max_ids=1, fake=None):
        with patch.dict(self.module['FETCHER'],
                        {'collect_detail': fake or self._fake_detail}):
            return self.module['run_batch'](
                self.seed, self.tree, self.first, self.output, run_id,
                max_ids=max_ids, max_requests=5, interval=60, jitter=10,
                timeout=1)

    def test_partial_manifest_yields_real_observed_ids_only(self):
        queue = self.module['build_partial_queue'](self.seed, self.tree, self.first)
        self.assertEqual(queue['uniqueIdCount'], 2)
        self.assertEqual(queue['completedAreaCount'], 1)
        self.assertEqual(queue['pendingAreaCount'], 1)
        self.assertFalse(queue['nationalComplete'])
        self.assertEqual({item['institutionId'] for item in queue['items']}, {ONE, TWO})

    def test_growth_and_resume_do_not_requery_completed_detail(self):
        first = self._run('incremental-001')
        self.assertEqual(first['exitCode'], 1)
        self.assertEqual(self.calls, [(ONE, 60, 1, True)])
        self._page(CHILD, [TWO, THREE])
        self._manifest()
        second = self._run('incremental-002', max_ids=2)
        self.assertEqual(second['exitCode'], 0)
        self.assertEqual([call[0] for call in self.calls], [ONE, TWO, THREE])
        self.assertEqual(second['completedDetailCount'], 3)
        self.assertFalse(second['nationalComplete'])
        self.assertFalse(second['publishable'])
        source = json.loads((self.output / 'sources' / f'{ONE}.json').read_text())
        self.assertEqual(source['institutionId'], ONE)
        self.assertEqual(source['areaCode'], PARENT)

    def test_tampered_source_manifest_blocks_requests(self):
        path = self.first / 'manifest.json'
        document = json.loads(path.read_text(encoding='utf-8'))
        document['completedAreaCount'] = 2
        path.write_text(json.dumps(document), encoding='utf-8')
        status = self._run('bad-source')
        self.assertEqual(status['exitCode'], 2)
        self.assertEqual(self.calls, [])

    def test_corrupt_detail_checkpoint_blocks_resume(self):
        self._run('incremental-001')
        path = self.output / 'detail-checkpoints' / ONE / 'orgBaseDetail.json'
        value = json.loads(path.read_text(encoding='utf-8'))
        value['responseSha256'] = '0' * 64
        path.write_text(json.dumps(value), encoding='utf-8')
        self.calls.clear()
        status = self._run('incremental-002')
        self.assertEqual(status['exitCode'], 2)
        self.assertEqual(self.calls, [])

    def test_bad_source_binding_blocks_resume(self):
        self._run('incremental-001')
        path = self.output / 'sources' / f'{ONE}.json'
        value = json.loads(path.read_text(encoding='utf-8'))
        value['storedFileSha256'] = '0' * 64
        path.write_text(json.dumps(value), encoding='utf-8')
        self.calls.clear()
        status = self._run('incremental-002')
        self.assertEqual(status['exitCode'], 2)
        self.assertEqual(self.calls, [])

    def test_corrupt_incremental_manifest_blocks_requests(self):
        self._run('incremental-001')
        path = self.output / 'manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        manifest['completedDetailCount'] = 99
        path.write_text(json.dumps(manifest), encoding='utf-8')
        self.calls.clear()
        status = self._run('incremental-002')
        self.assertEqual(status['exitCode'], 2)
        self.assertEqual(self.calls, [])

    def test_stale_progress_manifest_recovers_from_verified_detail_cache(self):
        self.assertEqual(self._run('incremental-001')['exitCode'], 1)
        path = self.output / 'manifest.json'
        manifest = json.loads(path.read_text(encoding='utf-8'))
        manifest['completedDetailCount'] = 0
        manifest['detailsCompleteForCurrentPartialObservation'] = False
        path.write_text(json.dumps(manifest), encoding='utf-8')
        next_batch = self._run('incremental-002')
        self.assertEqual(next_batch['exitCode'], 0)
        self.assertEqual([call[0] for call in self.calls], [ONE, TWO])

    def test_429_stops_and_sets_site_cooldown(self):
        def limited(identifier, folder, limiter, timeout, attempts, *, preserve_raw):
            self.calls.append(identifier)
            limiter.trip('HTTP 429 during test', '3600')
            raise self.module['FETCHER']['FetchError']('HTTP 429')
        status = self._run('limited', max_ids=2, fake=limited)
        self.assertEqual(status['exitCode'], 2)
        self.assertEqual(self.calls, [ONE])
        self.assertTrue(status['rateLimited'])
        self.assertTrue((self.root / 'rate-limit.json').exists())

    def test_promote_reuses_raw_endpoints_in_fixed_queue_without_requests(self):
        self.assertEqual(self._run('incremental-001', max_ids=2)['exitCode'], 0)
        self._page(CHILD, [TWO, THREE])
        self._manifest()
        self.assertEqual(self._run('incremental-002', max_ids=1)['exitCode'], 0)
        destination = self.root / 'national-observed-details-20261119'
        followup = self.root / 'national-area-followup-pages-20261119'
        with patch.dict(self.module['FETCHER'],
                        {'request_json': lambda *a, **kw: self.fail('HTTP requested')}):
            report = self.module['promote_to_final'](
                self.seed, self.tree, self.first, followup,
                self.output, destination)
            again = self.module['promote_to_final'](
                self.seed, self.tree, self.first, followup,
                self.output, destination)
        self.assertEqual(report['newlyPromotedCount'], 3)
        self.assertEqual(again['newlyPromotedCount'], 0)
        final_queue = self.module['DETAIL']['build_queue'](
            self.seed, self.tree, self.first, followup)
        self.assertEqual(self.module['DETAIL']['scan_detail_cache'](
            destination, final_queue), {ONE, TWO, THREE})
        first = json.loads((self.output / 'details' / f'{ONE}.json').read_text())
        copied = json.loads((destination / 'details' / f'{ONE}.json').read_text())
        self.assertEqual(first['endpoints'], copied['endpoints'])

    def test_promote_preflights_all_conflicts_before_any_copy(self):
        self.assertEqual(self._run('incremental-001', max_ids=2)['exitCode'], 0)
        self._page(CHILD, [])
        self._manifest()
        destination = self.root / 'national-observed-details-20261119'
        checkpoint = destination / 'detail-checkpoints' / TWO / 'orgBaseDetail.json'
        checkpoint.parent.mkdir(parents=True)
        conflicting = self._detail_wrapper('orgBaseDetail', TWO)
        conflicting['response']['data']['changed'] = True
        raw = json.dumps(conflicting['response']).encode()
        conflicting['rawBodyBase64'] = base64.b64encode(raw).decode('ascii')
        conflicting['responseSha256'] = hashlib.sha256(raw).hexdigest()
        checkpoint.write_text(json.dumps(conflicting), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self.module['promote_to_final'](
                self.seed, self.tree, self.first,
                self.root / 'national-area-followup-pages-20261119',
                self.output, destination)
        self.assertFalse((destination / 'details').exists())
        self.assertFalse((destination / 'detail-checkpoints' / ONE).exists())

    def test_promote_copies_valid_single_endpoint_checkpoint(self):
        queue = self.module['build_partial_queue'](self.seed, self.tree, self.first)
        item = next(row for row in queue['items'] if row['institutionId'] == ONE)
        self.module['FETCHER']['save_json'](
            self.output / 'sources' / f'{ONE}.json',
            self.module['_source_binding'](queue, item))
        source = self.output / 'detail-checkpoints' / ONE / 'orgBaseDetail.json'
        self.module['FETCHER']['save_json'](
            source, self._detail_wrapper('orgBaseDetail', ONE))
        self._page(CHILD, [])
        self._manifest()
        destination = self.root / 'national-observed-details-20261119'
        report = self.module['promote_to_final'](
            self.seed, self.tree, self.first,
            self.root / 'national-area-followup-pages-20261119',
            self.output, destination)
        self.assertEqual(report['newlyPromotedCheckpointCount'], 1)
        self.assertEqual(report['newlyPromotedCount'], 0)
        copied = destination / 'detail-checkpoints' / ONE / 'orgBaseDetail.json'
        self.assertEqual(source.read_bytes(), copied.read_bytes())

    def test_budget_stop_resumes_from_verified_single_endpoint(self):
        called = []
        def first_request(name, params, limiter, timeout, attempts,
                          *, preserve_raw=False):
            called.append(name)
            if name == 'yangLaoOrgDetail':
                raise self.module['FETCHER']['BudgetExhausted']('test budget stop')
            return self._detail_wrapper(name, params['axbe0001'])
        globals_ = self.module['FETCHER']['collect_detail'].__globals__
        with patch.dict(globals_, {'request_json': first_request}):
            first = self.module['run_batch'](
                self.seed, self.tree, self.first, self.output,
                'single-endpoint-001', max_ids=1, max_requests=5,
                interval=60, jitter=10, timeout=1)
        self.assertEqual(first['exitCode'], 1)
        self.assertTrue(first['requestBudgetReached'])
        self.assertEqual(first['completedDetailCount'], 0)
        def second_request(name, params, limiter, timeout, attempts,
                           *, preserve_raw=False):
            called.append(name)
            return self._detail_wrapper(name, params['axbe0001'])
        with patch.dict(globals_, {'request_json': second_request}):
            second = self.module['run_batch'](
                self.seed, self.tree, self.first, self.output,
                'single-endpoint-002', max_ids=1, max_requests=5,
                interval=60, jitter=10, timeout=1)
        self.assertEqual(second['completedDetailCount'], 1)
        self.assertEqual(called, ['orgBaseDetail', 'yangLaoOrgDetail',
                                  'yangLaoOrgDetail'])
        self.assertTrue((self.output / 'details' / f'{ONE}.json').is_file())


if __name__ == '__main__':
    unittest.main()
