"""Offline V6 queue checks against verified private MCA first-page originals."""

import base64
from contextlib import nullcontext
import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/build-mca-partial-queue-v6.py'
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'))
SEEDS = runpy.run_path(str(PROJECT / 'scripts/build-mca-area-seeds.py'))
API = 'https://yanglao.mca.gov.cn/ylxxptapi/console/area/childs/'
PARENT, CHILD = '440000000000', '440100000000'


class PartialQueueV6Tests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.tree = self.root / 'area-tree-20261119'
        (self.tree / 'responses').mkdir(parents=True)
        self._tree('-1', [self._node('province', '-1', 1, PARENT)])
        self._tree('province', [self._node('city', 'province', 2, CHILD)])
        self._tree('city', [])
        (self.tree / 'manifest.json').write_text(json.dumps({
            'schemaVersion': 1, 'scope': 'coded-mainland-roots-through-level-3',
            'maxLevel': 3, 'treeWalkComplete': True, 'rateLimited': False,
            'lastError': None, 'pendingParentIds': [], 'savedResponses': 3,
            'discoveredNodes': 2, 'rootNodes': 1, 'queryableRootNodes': 1,
            'excludedRootNodes': 0, 'auditedAtUtc': '2026-11-19T00:00:00+00:00',
        }), encoding='utf-8')
        self.seed = self.root / 'national-area-tree-seeds-20261119.json'
        self.seed.write_text(json.dumps(SEEDS['build_seeds'](self.tree),
                                        ensure_ascii=False), encoding='utf-8')
        self.first = self.root / 'national-area-first-pages-20261119'
        self._page(PARENT, [self._record('0071', 'Short'),
                            self._record('ID000001', 'Shared')])
        self._page(CHILD, [self._record('ID000001', 'Shared')])
        self._manifest()

    @staticmethod
    def _node(identifier, parent, level, code):
        return {'id': identifier, 'pid': parent, 'level': level,
                'name': identifier, 'sbcode': code}

    @staticmethod
    def _record(identifier, name):
        return {'axbe0001': identifier, 'axbe0003': name,
                'areaCode': CHILD, 'axbe0013': 'Same address'}

    def _tree(self, parent, children):
        body = {'code': 0, 'data': children}
        raw = json.dumps(body).encode('utf-8')
        (self.tree / 'responses' / f'{parent}.json').write_text(json.dumps({
            'schemaVersion': 1, 'parentId': parent, 'sourceUrl': API + parent,
            'method': 'GET', 'httpStatus': 200,
            'fetchedAtUtc': '2026-11-18T23:00:00+00:00',
            'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': body,
        }), encoding='utf-8')

    def _page_path(self, code):
        return self.first / f'area-{code}' / 'pages/00001.json'

    def _page(self, code, records):
        body = {'code': 0, 'data': {'current': 1, 'size': 10,
                'total': len(records), 'records': records}}
        raw = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        path = self._page_path(code)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            'schemaVersion': 1, 'fetchedAtUtc': '2026-11-20T01:00:00+00:00',
            'request': {'url': FIRST['FETCHER']['API_BASE'] +
                        FIRST['FETCHER']['LIST_PATH'], 'method': 'POST',
                        'params': {'current': 1, 'size': 10,
                                   'areaCode': code, 'checkSort': 1}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'response': body,
        }, ensure_ascii=False), encoding='utf-8')

    def _manifest(self):
        document = json.loads(self.seed.read_text(encoding='utf-8'))
        observations = {}
        for seed in document['seeds']:
            code = seed['sbcode']
            path = self._page_path(code)
            if path.exists():
                observation = FIRST['checked_cached_page'](path, code)
                observation['sourceNodeId'] = seed['sourceNodeId']
                observations[code] = observation
        manifest = FIRST['progress_document'](
            self.seed, hashlib.sha256(self.seed.read_bytes()).hexdigest(),
            document['seeds'], observations)
        (self.first / 'manifest.json').write_text(json.dumps(manifest),
                                                   encoding='utf-8')

    def _build(self):
        return self.module['build_partial_queue'](self.seed, self.tree, self.first)

    def test_merges_same_id_sources_and_keeps_private_short_id(self):
        queue = self._build()
        self.assertEqual(queue['sourceObservationCount'], 3)
        self.assertEqual(queue['uniqueIdCount'], 2)
        self.assertFalse(queue['nationalComplete'])
        self.assertFalse(queue['snapshotVerified'])
        self.assertFalse(queue['publishable'])
        items = {item['institutionId']: item for item in queue['items']}
        self.assertEqual(set(items), {'0071', 'ID000001'})
        self.assertEqual(len(items['ID000001']['sourcePages']), 2)
        self.assertEqual(len(items['0071']['sourcePages']), 1)
        for item in queue['items']:
            for source in item['sourcePages']:
                self.assertEqual(hashlib.sha256(
                    Path(source['pagePath']).read_bytes()).hexdigest(),
                    source['storedFileSha256'])

    def test_rejects_conflicting_name_for_the_same_id(self):
        self._page(CHILD, [self._record('ID000001', 'Different')])
        self._manifest()
        with self.assertRaisesRegex(ValueError, 'conflict'):
            self._build()

    def test_rejects_tampered_original_http_body(self):
        path = self._page_path(CHILD)
        wrapper = json.loads(path.read_text(encoding='utf-8'))
        wrapper['response']['data']['records'][0]['axbe0003'] = 'Tampered'
        path.write_text(json.dumps(wrapper), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'original HTTP bytes'):
            self._build()

    def test_rejects_record_without_id(self):
        self._page(CHILD, [{'axbe0003': 'Missing ID', 'areaCode': CHILD}])
        with self.assertRaisesRegex(RuntimeError, 'missing institution ID'):
            self._build()

    def test_rejects_unsupported_six_digit_id(self):
        self._page(CHILD, [self._record('123456', 'Unsupported')])
        self._manifest()
        with self.assertRaisesRegex(ValueError, 'unsupported institution ID'):
            self._build()

    def test_real_216_first_pages_stay_private_and_keep_nine_short_ids(self):
        root = PROJECT / 'data/private/mca-institutions-2026-11-18'
        queue = self.module['build_partial_queue'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119')
        self.assertEqual(queue['completedAreaCount'], 216)
        self.assertEqual(queue['sourceObservationCount'], 2104)
        self.assertEqual(queue['uniqueIdCount'], 1956)
        short = {item['institutionId'] for item in queue['items']
                 if len(item['institutionId']) < 7}
        self.assertEqual(short, {'7121', '7177', '7269', '7417', '7451',
                                 '7555', '8905', '13651', '14294'})
        self.assertFalse(queue['publishable'])

    def test_real_old_manifest_passes_prior_run_batch_gate_without_writes(self):
        root = PROJECT / 'data/private/mca-institutions-2026-11-18'
        seed = root / 'national-area-tree-seeds-20261119.json'
        tree = root / 'area-tree-20261119'
        first = root / 'national-area-first-pages-20261119'
        output = root / 'national-incremental-details-20261119'
        prior_path = output / 'manifest.json'
        prior_bytes = prior_path.read_bytes()
        prior = json.loads(prior_bytes)
        self.assertEqual((prior['completedAreaCount'], prior['uniqueIdCount'],
                          prior['completedDetailCount']), (206, 1875, 60))
        old = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                             run_name='mca_v6_offline_legacy_gate_probe')
        calls = []

        def stop_before_request(*args, **kwargs):
            calls.append('reached detail phase')
            raise old['FETCHER']['BudgetExhausted']('offline test stop')

        globals_ = old['run_batch'].__globals__
        with patch.dict(globals_, {
                'build_partial_queue': self.module['build_partial_queue'],
                'CONTROLLER_LOCK': lambda *_: nullcontext()}), patch.dict(
                old['FETCHER'], {
                    'exclusive_run_lock': lambda *_: nullcontext(),
                    'enforce_site_cooldown': lambda *_: None,
                    'save_json': lambda *_, **__: None,
                    'collect_detail': stop_before_request}), patch.dict(
                old['DETAIL'], {'write_status': lambda *_, **__: None}):
            status = old['run_batch'](
                seed, tree, first, output, 'v6-offline-prior-gate',
                max_ids=1, max_requests=6, interval=60, jitter=10, timeout=1)

        self.assertIsNone(status['error'])
        self.assertEqual(status['exitCode'], 1)
        self.assertEqual(status['completedDetailCount'], 60)
        self.assertEqual(calls, ['reached detail phase'])
        self.assertEqual(prior_path.read_bytes(), prior_bytes)
        self.assertFalse((output / 'batch-runs' /
                          'v6-offline-prior-gate.status.json').exists())


if __name__ == '__main__':
    unittest.main()
