"""Offline tests for the isolated MCA area-page observation entry."""

from __future__ import annotations

import copy
from contextlib import contextmanager, redirect_stdout
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import io
import json
from pathlib import Path
import runpy
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-area-page-observations-v1.py'


class AreaPageObservationTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('offline test')).start()
        patch.object(socket, 'create_connection',
                     side_effect=AssertionError('offline test')).start()
        self.assertTrue(SCRIPT.is_file(), 'isolated area-page entry missing')
        self.module = runpy.run_path(str(SCRIPT), run_name='area_page_test')
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'source'
        self.root.mkdir()
        self.seeds = [
            {'sbcode': '110000000000', 'sourceNodeId': 'beijing'},
            {'sbcode': '440000000000', 'sourceNodeId': 'guangdong'},
        ]
        self.seed_doc = {'seedCount': len(self.seeds), 'seeds': self.seeds}
        self.calls = []
        self.lock_stack = []
        self.lock_order = []
        self.limiter_settings = []
        self.responses = {}
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [],
        }), encoding='utf-8')

    def seed_loader(self, _seed_path, _tree_dir):
        return copy.deepcopy(self.seed_doc), 'a' * 64

    def limiter_factory(self, interval, jitter, cap, ledger_path):
        self.limiter_settings.append((interval, jitter, cap, ledger_path))
        owner = self

        class FakeLimiter:
            requests_started = 0
            blocked = threading.Event()
            exhausted = threading.Event()
            block_reason = None
            cooldown_until_utc = None

            def wait(self):
                if self.requests_started >= cap:
                    self.exhausted.set()
                    raise owner.module['FETCHER']['BudgetExhausted']('test budget')
                value = json.loads(ledger_path.read_bytes())
                timestamp = (datetime.now(timezone.utc) - timedelta(minutes=10)
                             + timedelta(seconds=self.requests_started * 61))
                value['requestStartedAtUtc'].append(timestamp.isoformat())
                ledger_path.write_text(json.dumps(value), encoding='utf-8')
                self.requests_started += 1

        return FakeLimiter()

    def lockers(self):
        def make(name):
            @contextmanager
            def lock(_path):
                self.lock_stack.append(name)
                self.lock_order.append(name)
                try:
                    yield
                finally:
                    self.lock_stack.pop()
            return lock
        return tuple(make(name) for name in ('stage', 'tree', 'site'))

    def runtime_observer(self):
        core = self.module['CORE']
        attester = core['ATTEST']
        names = set(attester['V5']['PROBE']['TASK_NAMES']) | {
            attester['TASK_NAME']}
        return {'tasks': {name: 'Disabled' for name in names},
                'processes': []}

    def transport(self, page, code, limiter):
        self.assertEqual(self.lock_stack, ['stage', 'tree', 'site'])
        self.calls.append((code, page))
        limiter.wait()
        return self.wrapper(page, code)

    def wrapper(self, page, code):
        total, ids = self.responses[(code, page)]
        payload = {'code': 0, 'data': {'current': page, 'size': 10,
                                     'total': total,
                                     'records': [{'axbe0001': identifier}
                                                 for identifier in ids]}}
        raw = json.dumps(payload, ensure_ascii=False).encode('utf-8') + bytes([10])
        now = datetime.now(timezone.utc).isoformat()
        return {'schemaVersion': 1, 'fetchedAtUtc': now,
                'requestedAtUtc': now,
                'request': {'url': self.module['FETCHER']['API_BASE']
                            + self.module['FETCHER']['LIST_PATH'],
                            'method': 'POST',
                            'params': self.module['FETCHER']['page_params'](
                                page, code, True)},
                'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
                'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
                'response': payload}

    def legacy_first(self, code):
        first = self.root / self.module['FIRST_REL']
        page = first / f'area-{code}/pages/00001.json'
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(json.dumps(self.wrapper(1, code)), encoding='utf-8')
        observations = self.module['FIRST']['scan_cache'](
            first, self.seeds, 'a' * 64)
        manifest = self.module['FIRST']['progress_document'](
            self.root / 'national-area-tree-seeds-20261119.json',
            'a' * 64, self.seeds, observations)
        (first / 'manifest.json').write_text(
            json.dumps(manifest), encoding='utf-8')
        return page

    def legacy_queue(self, code):
        page = self.root / self.module['FIRST_REL'] / f'area-{code}/pages/00001.json'
        wrapper = json.loads(page.read_text(encoding='utf-8'))
        item = {'institutionId': 'OLD000001', 'sourcePages': [{
            'areaCode': code, 'pageNumber': 1, 'pagePath': str(page),
            'storedFileSha256': hashlib.sha256(page.read_bytes()).hexdigest(),
            'sourceResponseSha256': wrapper['responseSha256'],
            'fetchedAtUtc': wrapper['fetchedAtUtc']}],
            'listCoverageVerified': False}
        items = [item]
        inventory = json.dumps(items, ensure_ascii=False, sort_keys=True,
                               separators=(',', ':')).encode('utf-8')
        manifest = self.root / self.module['FIRST_REL'] / 'manifest.json'
        return {'schemaVersion': 1,
                'scope': 'partial-first-page-observed-ids-only',
                'sourceSeedSha256': 'a' * 64,
                'sourceFirstPageManifestSha256': hashlib.sha256(
                    manifest.read_bytes()).hexdigest(),
                'sourceInventorySha256': hashlib.sha256(inventory).hexdigest(),
                'completedAreaCount': 1, 'uniqueIdCount': 1,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'items': items}

    def run_batch(self, run_id, lane, *, max_pages=1, max_requests=12,
                  transport=None):
        return self.module['run_batch'](
            self.root, run_id=run_id, lane=lane, max_pages=max_pages,
            max_requests=max_requests, seed_loader=self.seed_loader,
            transport=transport or self.transport,
            limiter_factory=self.limiter_factory,
            lockers=self.lockers(), runtime_observer=self.runtime_observer)

    def test_readonly_check_reports_missing_first_pages(self):
        result = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual(result['observedFirstPages'], 0)
        self.assertEqual(result['pendingFirstPages'], 2)
        self.assertEqual(result['pendingFollowupPages'], 0)
        self.assertFalse(result['snapshotVerified'])
        self.assertFalse((self.root / 'national-area-page-observations-v1').exists())

    def test_isolated_first_and_followup_runs_keep_raw_and_resume(self):
        code = '110000000000'
        self.responses[(code, 1)] = (22, [f'id-{i}' for i in range(10)])
        self.responses[(code, 2)] = (22, [f'id-{i}' for i in range(10, 20)])
        self.responses[(code, 3)] = (22, ['id-20', 'id-21'])
        first = self.run_batch('pages-001', 'first')
        self.assertEqual(first['phase'], 'finished')
        self.assertEqual(first['completedPages'], [f'{code}:1'])
        self.assertEqual(self.calls, [(code, 1)])
        progress = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual((progress['observedFirstPages'],
                          progress['pendingFollowupPages']), (1, 2))
        followup = self.run_batch('pages-002', 'followup', max_pages=2)
        self.assertEqual(followup['phase'], 'finished')
        self.assertEqual(self.calls, [(code, 1), (code, 2), (code, 3)])
        progress = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual(progress['observedFollowupPages'], 2)
        self.assertEqual(progress['pendingFollowupPages'], 0)
        self.assertFalse(progress['snapshotVerified'])
        self.assertFalse((self.root / 'national-area-first-pages-20261119').exists())
        page = (self.root / 'national-area-page-observations-v1/runs/pages-002'
                / f'pages/area-{code}/00002.json')
        wrapper = json.loads(page.read_bytes())
        self.assertEqual(hashlib.sha256(base64.b64decode(
            wrapper['rawBodyBase64'])).hexdigest(), wrapper['responseSha256'])
        self.assertEqual(self.limiter_settings[0][:3], (60, 10, 12))

    def test_partial_legacy_first_page_anchors_followup(self):
        code = '110000000000'
        self.responses[(code, 1)] = (11, [f'id-{i}' for i in range(10)])
        self.responses[(code, 2)] = (11, ['id-10'])
        first = self.legacy_first(code)
        before = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual((before['observedFirstPages'],
                          before['pendingFirstPages'],
                          before['pendingFollowupPages']), (1, 1, 1))
        result = self.run_batch('pages-001', 'followup')
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(self.calls, [(code, 2)])
        plan = json.loads((self.root / self.module['RUNS_REL']
                           / 'pages-001/plan.json').read_text(encoding='utf-8'))
        self.assertEqual(plan['selectedPages'][0]['firstPageSha256'],
                         hashlib.sha256(first.read_bytes()).hexdigest())

    def test_request_budget_yields_sealed_prefix_for_next_batch(self):
        first, second = '110000000000', '440000000000'
        self.responses[(first, 1)] = (0, [])
        self.responses[(second, 1)] = (0, [])
        result = self.run_batch('pages-001', 'first', max_pages=2,
                                max_requests=2)
        self.assertEqual(result['phase'], 'yielded')
        self.assertEqual(result['completedPages'], [f'{first}:1'])
        self.assertTrue((self.root / self.module['RUNS_REL']
                         / 'pages-001/receipt.json').is_file())
        checked = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual((checked['observedFirstPages'],
                          checked['pendingFirstPages']), (1, 1))
        resumed = self.run_batch('pages-002', 'first')
        self.assertEqual(resumed['phase'], 'finished')
        self.assertEqual(self.calls, [(first, 1), (second, 1)])

    def test_duplicate_legacy_and_isolated_first_page_blocks_scan(self):
        code = '110000000000'
        self.responses[(code, 1)] = (1, ['id-1'])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        self.legacy_first(code)
        with self.assertRaisesRegex(RuntimeError,
                                    'duplicate isolated page observation'):
            self.module['check'](self.root, seed_loader=self.seed_loader)
        with self.assertRaisesRegex(RuntimeError,
                                    'duplicate isolated page observation'):
            self.run_batch('pages-002', 'followup')
        self.assertEqual(self.calls, [(code, 1)])

    def overlap_attestation(self, code, run_id):
        legacy = (self.root / self.module['FIRST_REL']
                  / f'area-{code}/pages/00001.json')
        isolated = (self.root / self.module['RUNS_REL'] / run_id
                    / f'pages/area-{code}/00001.json')
        old = json.loads(legacy.read_bytes())
        new = json.loads(isolated.read_bytes())
        return {code: {
            'isolatedRunId': run_id,
            'legacyFileSha256': hashlib.sha256(legacy.read_bytes()).hexdigest(),
            'isolatedFileSha256': hashlib.sha256(isolated.read_bytes()).hexdigest(),
            'legacyResponseSha256': old['responseSha256'],
            'isolatedResponseSha256': new['responseSha256'],
            'rowOrderDrift': (old['response']['data']['records']
                              != new['response']['data']['records']),
        }}

    def test_attested_order_only_overlap_counts_one_covering_page(self):
        code = '110000000000'
        self.responses[(code, 1)] = (2, ['id-1', 'id-2'])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        self.responses[(code, 1)] = (2, ['id-2', 'id-1'])
        self.legacy_first(code)
        pinned = self.overlap_attestation(code, 'pages-001')
        report = self.module['check'](self.root, seed_loader=self.seed_loader,
                                      overlap_attestation=pinned)
        self.assertEqual(report['observedFirstPages'], 1)
        self.assertEqual(report['pendingFirstPages'], 1)
        self.assertEqual(len(report['attestedOverlaps']), 1)
        overlap = report['attestedOverlaps'][0]
        self.assertEqual(overlap['areaCode'], code)
        self.assertTrue(overlap['rowOrderDrift'])
        self.assertEqual(overlap['legacyFileSha256'],
                         pinned[code]['legacyFileSha256'])
        self.assertEqual(overlap['isolatedFileSha256'],
                         pinned[code]['isolatedFileSha256'])

    def test_whitelisted_hashes_do_not_override_field_mismatch(self):
        code = '110000000000'
        self.responses[(code, 1)] = (1, ['id-1'])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        legacy = self.legacy_first(code)
        wrapper = json.loads(legacy.read_bytes())
        wrapper['response']['data']['records'][0]['name'] = 'changed'
        raw = json.dumps(wrapper['response'], ensure_ascii=False).encode('utf-8')
        wrapper['rawBodyBase64'] = base64.b64encode(raw).decode('ascii')
        wrapper['responseSha256'] = hashlib.sha256(raw).hexdigest()
        legacy.write_text(json.dumps(wrapper), encoding='utf-8')
        first = self.root / self.module['FIRST_REL']
        (first / 'manifest.json').unlink()
        observations = self.module['FIRST']['scan_cache'](first, self.seeds, 'a' * 64)
        manifest = self.module['FIRST']['progress_document'](
            self.root / 'national-area-tree-seeds-20261119.json',
            'a' * 64, self.seeds, observations)
        (first / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        pinned = self.overlap_attestation(code, 'pages-001')
        with self.assertRaisesRegex(RuntimeError, 'field|mapping'):
            self.module['check'](self.root, seed_loader=self.seed_loader,
                                 overlap_attestation=pinned)

    def test_attested_hash_drift_still_blocks_scan(self):
        code = '110000000000'
        self.responses[(code, 1)] = (1, ['id-1'])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        self.legacy_first(code)
        pinned = self.overlap_attestation(code, 'pages-001')
        pinned[code]['legacyFileSha256'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'attestation|SHA'):
            self.module['check'](self.root, seed_loader=self.seed_loader,
                                 overlap_attestation=pinned)

    def test_total_drift_and_offset_duplicate_remain_observations(self):
        code = '110000000000'
        self.responses[(code, 1)] = (20, [f'id-{i}' for i in range(10)])
        self.responses[(code, 2)] = (21, [f'id-{i}' for i in range(9, 19)])
        self.run_batch('pages-001', 'first')
        result = self.run_batch('pages-002', 'followup')
        self.assertEqual(result['phase'], 'finished')
        checked = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual(checked['totalOrSizeDriftAreas'], 1)
        self.assertEqual(checked['duplicateIdAreas'], 1)
        self.assertEqual(checked['pendingFollowupPages'], 1)
        self.assertFalse(checked['nationalComplete'])
        self.assertFalse(checked['snapshotVerified'])

    def test_network_failure_blocks_next_run_without_refetch(self):
        first, second = '110000000000', '440000000000'
        self.responses[(first, 1)] = (1, ['old-id'])

        def fail_second(page, code, limiter):
            if code == second:
                self.calls.append((code, page))
                limiter.wait()
                raise self.module['FETCHER']['FetchError']('HTTP 500')
            return self.transport(page, code, limiter)

        result = self.run_batch('pages-001', 'first', max_pages=2,
                                transport=fail_second)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['completedPages'], [f'{first}:1'])
        self.assertEqual(result['requestsThisRun'], 2)
        self.assertEqual(self.calls, [(first, 1), (second, 1)])
        folder = (self.root / 'national-area-page-observations-v1/runs'
                  / 'pages-001')
        self.assertFalse((folder / 'receipt.json').exists())
        with self.assertRaises((FileNotFoundError, RuntimeError)):
            self.module['check'](self.root, seed_loader=self.seed_loader)
        with self.assertRaises((FileNotFoundError, RuntimeError)):
            self.run_batch('pages-002', 'first')
        self.assertEqual(self.calls, [(first, 1), (second, 1)])

    def test_429_cooldown_blocks_site_and_leaves_run_unsealed(self):
        code = '110000000000'
        resume = (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat()

        def rate_limited(page, area, limiter):
            self.calls.append((area, page))
            limiter.wait()
            limiter.block_reason = 'HTTP 429'
            limiter.cooldown_until_utc = resume
            limiter.blocked.set()
            raise self.module['FETCHER']['FetchError']('HTTP 429')

        result = self.run_batch('pages-001', 'first', transport=rate_limited)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['requestsThisRun'], 1)
        self.assertFalse((self.root / self.module['RUNS_REL']
                          / 'pages-001/receipt.json').exists())
        cooldown = json.loads((self.root / 'rate-limit.json').read_text(
            encoding='utf-8'))
        self.assertEqual(cooldown['cooldownUntilUtc'], resume)
        with self.assertRaisesRegex(self.module['FETCHER']['FetchError'],
                                    'cooldown active'):
            self.module['FETCHER']['enforce_site_cooldown'](self.root)
        with self.assertRaises((FileNotFoundError, RuntimeError)):
            self.run_batch('pages-002', 'first')
        self.assertEqual(self.calls, [(code, 1)])

    def test_invalid_raw_body_blocks_run_and_followup_scan(self):
        code = '110000000000'
        self.responses[(code, 1)] = (1, ['id-1'])

        def invalid_body(page, area, limiter):
            wrapper = self.transport(page, area, limiter)
            wrapper['rawBodyBase64'] = base64.b64encode(b'{}').decode('ascii')
            return wrapper

        result = self.run_batch('pages-001', 'first', transport=invalid_body)
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('original response bytes differ', result['error'])
        self.assertFalse((self.root / self.module['RUNS_REL']
                          / 'pages-001/receipt.json').exists())
        with self.assertRaises((FileNotFoundError, RuntimeError)):
            self.module['check'](self.root, seed_loader=self.seed_loader)

    def test_over_limit_area_is_reported_without_followup_request(self):
        code = '110000000000'
        self.responses[(code, 1)] = (50001, [f'id-{i}' for i in range(10)])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        checked = self.module['check'](self.root, seed_loader=self.seed_loader)
        self.assertEqual(checked['overLimitAreaCodes'], [code])
        self.assertEqual(checked['pendingFollowupPages'], 4999)
        result = self.run_batch('pages-002', 'followup')
        self.assertEqual(result['phase'], 'idle')
        self.assertEqual(self.calls, [(code, 1)])

    def test_no_tasks_returns_idle_without_creating_run(self):
        for code in ('110000000000', '440000000000'):
            self.responses[(code, 1)] = (0, [])
        self.assertEqual(self.run_batch(
            'pages-001', 'first', max_pages=2)['phase'], 'finished')
        result = self.run_batch('pages-002', 'first')
        self.assertEqual(result['phase'], 'idle')
        self.assertEqual(result['pendingFirstPages'], 0)
        self.assertFalse((self.root / self.module['RUNS_REL']
                          / 'pages-002').exists())
        now = datetime.now(timezone.utc)
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [
                (now - timedelta(minutes=2) + timedelta(seconds=i))
                .isoformat() for i in range(59)]}), encoding='utf-8')
        self.assertEqual(self.run_batch('pages-003', 'first')['phase'], 'idle')
        self.assertFalse((self.root / self.module['RUNS_REL']
                          / 'pages-003').exists())

    def test_cli_exit_codes_distinguish_pause_from_failure(self):
        main = self.module['main']
        for phase, expected in [('finished', 0), ('idle', 0),
                                ('waiting_capacity', 3), ('yielded', 3),
                                ('blocked', 2)]:
            with self.subTest(phase=phase), patch.dict(
                    main.__globals__, {'run_batch': lambda **_kwargs: {
                        'phase': phase}}), redirect_stdout(io.StringIO()):
                self.assertEqual(main([
                    '--run', '--run-id', 'pages-001', '--lane', 'first']),
                    expected)

    def test_handoff_preview_preserves_legacy_queue_and_binds_new_sources(self):
        first, second = '110000000000', '440000000000'
        self.responses[(first, 1)] = (1, ['OLD000001'])
        self.legacy_first(first)
        self.responses[(second, 1)] = (2, ['OLD000001', '00071'])
        self.assertEqual(self.run_batch('pages-001', 'first')['phase'], 'finished')
        queue = self.legacy_queue(first)
        before = {path.relative_to(self.root).as_posix(): path.read_bytes()
                  for path in self.root.rglob('*') if path.is_file()}
        preview = self.module['handoff_preview'](
            self.root, seed_loader=self.seed_loader,
            legacy_queue_builder=lambda _root: copy.deepcopy(queue))
        self.assertEqual(preview['legacyQueue'], queue)
        self.assertEqual([item['institutionId'] for item in
                          preview['newCandidates']], ['00071'])
        self.assertEqual([item['institutionId'] for item in
                          preview['overlapObservations']], ['OLD000001'])
        source = preview['newCandidates'][0]['observedPages'][0]
        page = self.root / self.module['RUNS_REL'] / (
            f'pages-001/pages/area-{second}/00001.json')
        wrapper = json.loads(page.read_text(encoding='utf-8'))
        self.assertEqual(source, {
            'runId': 'pages-001', 'areaCode': second, 'pageNumber': 1,
            'pagePath': str(page),
            'storedFileSha256': hashlib.sha256(page.read_bytes()).hexdigest(),
            'sourceResponseSha256': wrapper['responseSha256'],
            'fetchedAtUtc': wrapper['fetchedAtUtc']})
        summary = preview['summary']
        self.assertEqual((summary['legacyUniqueIdCount'],
                          summary['newObservedPageCount'],
                          summary['newObservationRows'],
                          summary['newCandidateIdCount'],
                          summary['overlapIdCount']), (1, 1, 2, 1, 1))
        self.assertEqual(summary['legacySourceInventorySha256'],
                         queue['sourceInventorySha256'])
        candidate_bytes = json.dumps(preview['newCandidates'],
                                     ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')
        self.assertEqual(summary['newCandidateInventorySha256'],
                         hashlib.sha256(candidate_bytes).hexdigest())
        self.assertEqual(before, {
            path.relative_to(self.root).as_posix(): path.read_bytes()
            for path in self.root.rglob('*') if path.is_file()})

    def test_handoff_preview_rejects_legacy_manifest_and_receipt_drift(self):
        first, second = '110000000000', '440000000000'
        self.responses[(first, 1)] = (1, ['OLD000001'])
        self.legacy_first(first)
        self.responses[(second, 1)] = (1, ['00071'])
        self.run_batch('pages-001', 'first')
        queue = self.legacy_queue(first)
        preview = lambda: self.module['handoff_preview'](
            self.root, seed_loader=self.seed_loader,
            legacy_queue_builder=lambda _root: copy.deepcopy(queue))
        self.assertEqual(preview()['summary']['newCandidateIdCount'], 1)
        manifest = self.root / self.module['FIRST_REL'] / 'manifest.json'
        original = manifest.read_bytes()
        manifest.write_bytes(original + b' ')
        with self.assertRaisesRegex(RuntimeError, 'manifest SHA'):
            preview()
        manifest.write_bytes(original)
        receipt = self.root / self.module['RUNS_REL'] / 'pages-001/receipt.json'
        value = json.loads(receipt.read_text(encoding='utf-8'))
        value['filesSha256']['plan.json'] = '0' * 64
        receipt.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            preview()

    def test_handoff_preview_cli_prints_only_counts_and_hashes(self):
        main = self.module['main']
        result = {'legacyQueue': {'items': [{'institutionId': 'OLD000001'}]},
                  'newCandidates': [{'institutionId': '00071'}],
                  'summary': {'phase': 'preview', 'newCandidateIdCount': 1,
                              'newCandidateInventorySha256': 'a' * 64}}
        output = io.StringIO()
        with patch.dict(main.__globals__, {'handoff_preview': lambda: result}), redirect_stdout(output):
            self.assertEqual(main(['--handoff-preview']), 0)
        self.assertEqual(json.loads(output.getvalue()), result['summary'])
        self.assertNotIn('OLD000001', output.getvalue())
        self.assertNotIn('00071', output.getvalue())

    def test_handoff_preview_cli_redacts_private_error_details(self):
        main = self.module['main']
        output = io.StringIO()

        def fail():
            raise RuntimeError('OLD000001 private source path')

        with patch.dict(main.__globals__, {'handoff_preview': fail}), redirect_stdout(output):
            self.assertEqual(main(['--handoff-preview']), 2)
        self.assertEqual(json.loads(output.getvalue()), {
            'phase': 'blocked', 'errorType': 'RuntimeError',
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False})

    def test_tamper_and_duplicate_run_id_fail_closed(self):
        code = '110000000000'
        self.responses[(code, 1)] = (1, ['id-1'])
        self.run_batch('pages-001', 'first')
        with self.assertRaises(FileExistsError):
            self.run_batch('pages-001', 'first')
        self.assertEqual(self.calls, [(code, 1)])
        path = (self.root / 'national-area-page-observations-v1/runs/pages-001'
                / f'pages/area-{code}/00001.json')
        wrapper = json.loads(path.read_bytes())
        wrapper['rawBodyBase64'] = base64.b64encode(b'{}').decode('ascii')
        path.write_text(json.dumps(wrapper), encoding='utf-8')
        with self.assertRaises(RuntimeError):
            self.module['check'](self.root, seed_loader=self.seed_loader)

    def test_capacity_and_production_injection_prevent_request(self):
        now = datetime.now(timezone.utc)
        ledger = self.root / 'hourly-request-budget.json'
        ledger.write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [
                (now - timedelta(minutes=2) + timedelta(seconds=i))
                .isoformat() for i in range(59)]}), encoding='utf-8')
        result = self.run_batch('pages-001', 'first')
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / 'national-area-page-observations-v1').exists())
        with self.assertRaisesRegex(RuntimeError, 'production'):
            self.module['run_batch'](
                self.module['ROOT'], run_id='unsafe', lane='first',
                seed_loader=self.seed_loader, transport=self.transport)


if __name__ == '__main__':
    unittest.main()
