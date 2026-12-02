"""Offline behavior tests for versioned detail runs from sealed new area pages."""

from __future__ import annotations

import base64
from contextlib import contextmanager
import copy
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
SCRIPT = PROJECT / 'scripts/run-mca-newpage-detail-collection.py'


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False,
                                      sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


class NewPageDetailTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('offline test')).start()
        patch.object(socket, 'create_connection', side_effect=AssertionError('offline test')).start()
        self.module = runpy.run_path(str(SCRIPT), run_name='newpage_detail_test')
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'source'
        self.root.mkdir()
        self.now = datetime.now(timezone.utc) - timedelta(hours=6)
        self.page = (self.root / 'national-area-page-observations-v1/runs'
                     / 'area-20261120-test/pages/area-370500000000/00001.json')
        self.page.parent.mkdir(parents=True)
        page_response = {'code': 0, 'data': {'current': 1, 'size': 10,
                                            'total': 1,
                                            'records': [{'axbe0001': '00071'}]}}
        page_body = raw(page_response)
        area = self.module['AREA']
        self.page.write_bytes(raw({
            'schemaVersion': 1, 'httpStatus': 200,
            'request': {'url': area['FETCHER']['API_BASE']
                        + area['FETCHER']['LIST_PATH'], 'method': 'POST',
                        'params': area['FETCHER']['page_params'](
                            1, '370500000000', True)},
            'response': page_response,
            'rawBodyBase64': base64.b64encode(page_body).decode(),
            'responseSha256': hashlib.sha256(page_body).hexdigest(),
            'requestedAtUtc': self.now.isoformat(),
            'fetchedAtUtc': self.now.isoformat()}))
        self.source = {'runId': 'area-20261120-test', 'areaCode': '370500000000',
                       'pageNumber': 1, 'pagePath': str(self.page),
                       'storedFileSha256': hashlib.sha256(self.page.read_bytes()).hexdigest(),
                       'sourceResponseSha256': hashlib.sha256(page_body).hexdigest(),
                       'fetchedAtUtc': self.now.isoformat()}
        self.preview = {'schemaVersion': 1,
                        'scope': 'private-area-page-detail-candidate-preview-only',
                        'legacyQueue': {'sourceSeedSha256': 'a' * 64,
                                        'sourceFirstPageManifestSha256': 'c' * 64,
                                        'sourceInventorySha256': 'd' * 64,
                                        'items': [{'institutionId': 'OLD0001'}]},
                        'newCandidates': [{'institutionId': '00071',
                                           'observedPages': [self.source.copy()]}],
                        'summary': {'phase': 'preview', 'newCandidateIdCount': 1,
                                    'newCandidateInventorySha256': digest([
                                        {'institutionId': '00071',
                                         'observedPages': [self.source.copy()]}]),
                                    'legacySourceInventorySha256': 'd' * 64},
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False}
        self.calls, self.locks, self.runtime_checks = [], [], []
        self.ledger([])

    def ledger(self, starts):
        (self.root / 'hourly-request-budget.json').write_bytes(raw({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': starts}))

    def preview_builder(self, _root):
        for item in (self.preview['newCandidates']
                     + self.preview.get('overlapObservations', [])):
            for source in item['observedPages']:
                page = Path(source['pagePath'])
                if hashlib.sha256(page.read_bytes()).hexdigest() != source['storedFileSha256']:
                    raise RuntimeError('candidate source page drift')
        return copy.deepcopy(self.preview)

    def move_completed_id_to_legacy(self):
        moved = self.preview['newCandidates'].pop()
        self.preview['overlapObservations'] = [moved]
        self.preview['legacyQueue']['items'].append({
            'institutionId': '00071', 'sourcePages': [self.source.copy()]})
        self.preview['legacyQueue']['sourceInventorySha256'] = 'e' * 64
        self.preview['legacyQueue']['sourceFirstPageManifestSha256'] = 'f' * 64
        self.preview['summary']['legacySourceInventorySha256'] = 'e' * 64
        self.preview['summary']['newCandidateIdCount'] = 0
        self.preview['summary']['newCandidateInventorySha256'] = digest([])

    def legacy_checker(self, _root):
        return {'phase': 'ready', 'nationalComplete': False,
                'snapshotVerified': False, 'publishable': False}

    def observe_runtime(self):
        self.runtime_checks.append(list(self.locks))
        expected = (*self.module['CORE']['ATTEST']['V5']['PROBE']['TASK_NAMES'],
                    self.module['CORE']['ATTEST']['TASK_NAME'])
        return {'tasks': {name: 'Disabled' for name in expected},
                'processes': []}

    def lockers(self):
        def lock(name):
            @contextmanager
            def enter(_path):
                self.locks.append(name)
                try:
                    yield
                finally:
                    self.locks.pop()
            return enter
        return tuple(lock(name) for name in ('stage', 'tree', 'site'))

    def factory(self, interval, jitter, cap, path):
        owner = self
        class Limiter:
            requests_started = 0
            blocked = threading.Event()
            block_reason = None
            cooldown_until_utc = None
            def wait(self):
                owner.now += timedelta(seconds=61)
                state = json.loads(path.read_bytes())
                cutoff = owner.now - timedelta(hours=1)
                starts = [value for value in state['requestStartedAtUtc']
                          if datetime.fromisoformat(value) > cutoff]
                owner.ledger(starts + [owner.now.isoformat()])
                self.requests_started += 1
            def trip(self, reason, retry_after=None):
                self.block_reason = reason
                self.cooldown_until_utc = (owner.now + timedelta(hours=1)).isoformat()
                self.blocked.set()
        self.assertEqual((interval, jitter, cap), (60, 10, 6))
        return Limiter()

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw(value))

    def transport(self, identifier, folder, limiter, timeout, attempts, *, preserve_raw):
        self.assertEqual(self.locks, ['stage', 'tree', 'site'])
        self.assertEqual((timeout, attempts, preserve_raw), (30, 1, True))
        self.calls.append(identifier)
        limiter.wait()
        self.put(folder / 'clock-events/head.json', {
            'schemaVersion': 3, 'kind': 'clock-head', 'httpStatus': 200,
            'category': 'calibrated', 'requestedAtUtc': self.now.isoformat(),
            'endedAtUtc': self.now.isoformat(), 'responseSha256': hashlib.sha256(b'').hexdigest(),
            'rawBodyBase64': ''})
        endpoints = {}
        for name in ('orgBaseDetail', 'yangLaoOrgDetail'):
            limiter.wait()
            response = {'code': 0, 'data': {'axbe0001': identifier}
                        if name == 'orgBaseDetail' else {}}
            content = raw(response)
            wrapper = {'schemaVersion': 1, 'httpStatus': 200,
                       'request': {'url': self.module['CORE']['API_BASE'] + name,
                                   'method': 'POST', 'params': {'axbe0001': identifier}},
                       'response': response,
                       'rawBodyBase64': base64.b64encode(content).decode(),
                       'responseSha256': hashlib.sha256(content).hexdigest(),
                       'requestedAtUtc': self.now.isoformat(),
                       'fetchedAtUtc': self.now.isoformat()}
            self.put(folder / f'detail-checkpoints/{identifier}/{name}.json', wrapper)
            endpoints[name] = wrapper
        self.put(folder / f'details/{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': self.now.isoformat(), 'endpoints': endpoints})

    def run_batch(self, run_id='newpage-test1', **overrides):
        options = {'max_ids': 1, 'max_requests': 6,
                   'preview_builder': self.preview_builder,
                   'legacy_checker': self.legacy_checker,
                   'transport': self.transport, 'limiter_factory': self.factory,
                   'lockers': self.lockers(), 'clock': lambda: self.now,
                   'runtime_observer': self.observe_runtime}
        options.update(overrides)
        return self.module['run_batch'](self.root, run_id=run_id, **options)

    def test_freezes_new_candidates_without_changing_legacy_queue(self):
        original = json.dumps(self.preview['legacyQueue'], sort_keys=True)
        queue = self.module['candidate_queue'](self.preview)
        self.assertEqual(queue['items'][0]['institutionId'], '00071')
        self.assertEqual(queue['items'][0]['sourcePages'], [self.source])
        self.assertEqual(json.dumps(self.preview['legacyQueue'], sort_keys=True), original)
        self.assertEqual(queue['sourceSeedSha256'], 'a' * 64)

    def test_frozen_source_survives_additional_page_but_rejects_drift(self):
        queue = self.module['candidate_queue'](self.preview)
        frozen = queue['items'][0]
        growing = json.loads(json.dumps(self.preview))
        extra = {**self.source, 'runId': 'area-20261120-more',
                 'pagePath': str(self.root / 'another-page.json'),
                 'storedFileSha256': 'e' * 64}
        growing['newCandidates'][0]['observedPages'].append(extra)
        growing['summary']['newCandidateInventorySha256'] = digest(growing['newCandidates'])
        self.module['require_frozen_sources']([frozen],
                                              self.module['candidate_queue'](growing))
        growing['newCandidates'][0]['observedPages'][0]['storedFileSha256'] = 'f' * 64
        growing['summary']['newCandidateInventorySha256'] = digest(growing['newCandidates'])
        with self.assertRaisesRegex(RuntimeError, 'source'):
            self.module['require_frozen_sources']([frozen],
                                                  self.module['candidate_queue'](growing))

    def test_missing_source_adoption_must_match_the_frozen_run(self):
        frozen = self.module['candidate_queue'](self.preview)['items'][0]
        with self.assertRaisesRegex(RuntimeError, 'frozen candidate source'):
            self.module['require_frozen_sources'](
                [frozen], {'items': []}, {'00071': 'another-run'},
                run_id='newpage-test1')
        self.module['require_frozen_sources'](
            [frozen], {'items': []}, {'00071': 'newpage-test1'},
            run_id='newpage-test1')

    def test_serial_batch_verifies_real_core_item_under_three_locks(self):
        status = self.run_batch()
        self.assertEqual(status['phase'], 'finished')
        self.assertEqual(status['completedIds'], ['00071'])
        self.assertEqual(status['requestsThisRun'], 3)
        self.assertEqual(self.calls, ['00071'])
        self.assertEqual(self.locks, [])
        self.assertEqual(self.runtime_checks[0], [])
        self.assertTrue(all(value == ['stage', 'tree', 'site']
                            for value in self.runtime_checks[1:]))
        verified = self.module['verify_run'](
            self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.assertTrue(verified['verified'])
        self.assertTrue(verified['runCommitted'])
        self.assertEqual(verified['verifiedRequestSlots'], 3)

    def test_added_candidate_does_not_invalidate_prior_run(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        second_page = self.root / 'second-page.json'
        second_page.write_text('{"response":{"data":{"records":[{"axbe0001":"00072"}]}}}',
                               encoding='utf-8')
        source = {**self.source, 'runId': 'area-20261120-second',
                  'pagePath': str(second_page),
                  'storedFileSha256': hashlib.sha256(second_page.read_bytes()).hexdigest()}
        self.preview['newCandidates'].append({'institutionId': '00072',
                                              'observedPages': [source]})
        self.preview['summary']['newCandidateIdCount'] = 2
        self.preview['summary']['newCandidateInventorySha256'] = digest(
            self.preview['newCandidates'])
        prior = self.module['verify_run'](
            self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.assertEqual(prior['completedIds'], ['00071'])
        progress = self.module['check'](
            self.root, preview_builder=self.preview_builder,
            legacy_checker=self.legacy_checker, clock=lambda: self.now)
        self.assertEqual((progress['observedIds'], progress['completedIds'],
                          progress['pendingIds']), (2, 1, 1))

    def test_frozen_run_survives_candidate_moving_into_legacy_queue(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        self.move_completed_id_to_legacy()
        prior = self.module['verify_run'](
            self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.assertEqual(prior['completedIds'], ['00071'])
        progress = self.module['check'](
            self.root, preview_builder=self.preview_builder,
            legacy_checker=self.legacy_checker, clock=lambda: self.now)
        self.assertEqual((progress['observedIds'], progress['completedIds'],
                          progress['pendingIds'], progress['historicalCompletedIds']),
                         (0, 0, 0, 1))
        self.assertEqual(self.calls, ['00071'])

    def test_frozen_run_rejects_overlap_source_drift_or_disappearance(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        self.move_completed_id_to_legacy()
        self.preview['overlapObservations'][0]['observedPages'][0]['fetchedAtUtc'] = (
            self.now + timedelta(minutes=3)).isoformat()
        with self.assertRaisesRegex(RuntimeError, 'frozen candidate source'):
            self.module['verify_run'](
                self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.preview['overlapObservations'] = []
        with self.assertRaisesRegex(RuntimeError, 'frozen candidate source'):
            self.module['verify_run'](
                self.root, 'newpage-test1', preview_builder=self.preview_builder)

    def legacy_adoption_dependencies(self, completed=None, include_pending=False):
        queue = copy.deepcopy(self.preview['legacyQueue'])
        if include_pending:
            queue['items'].append({'institutionId': '00072',
                                   'sourcePages': [self.source.copy()]})
        queue.update(scope='partial-first-page-observed-ids-only',
                     uniqueIdCount=len(queue['items']),
                     nationalComplete=False, snapshotVerified=False,
                     publishable=False)
        return {'queue_builder': lambda _root: copy.deepcopy(queue),
                'history_loader': lambda _root, _queue:
                    set(completed if completed is not None else {'OLD0001'}),
                'clock': lambda: self.now}

    def test_cross_lane_receipt_counts_one_detail_without_legacy_request(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        self.move_completed_id_to_legacy()
        core = self.module['CORE']
        deps = self.legacy_adoption_dependencies(include_pending=True)
        result = core['adopt_newpage'](
            self.root, 'newpage-test1', '00071',
            lockers=self.lockers(), runtime_observer=self.observe_runtime,
            **deps)
        self.assertEqual(result['phase'], 'adopted')
        progress = core['check'](self.root, **deps)
        self.assertEqual((progress['observedIds'], progress['completedIds'],
                          progress['pendingIds'], progress['crossLaneAdoptedIds']),
                         (3, 2, 1, 1))
        self.assertEqual(self.calls, ['00071'])
        receipt = (self.root.parent / 'mca-detail-cross-lane-adoptions'
                   / '2f2bbd6ad4d7d7f70a3370b15889cf7c.json')
        self.assertFalse(receipt.exists())
        self.assertTrue((receipt.parent / '00071.json').is_file())
        self.assertFalse(json.loads((receipt.parent / '00071.json').read_bytes())
                         ['historicalLegacyManifestOriginalRehashed'])
        # A byte-pinned overlap now belongs to the legacy first-page map.
        # Handoff preview consequently omits it from both current lists.
        self.preview['overlapObservations'] = []
        frozen = self.module['verify_run'](
            self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.assertEqual(frozen['completedIds'], ['00071'])
        new_progress = self.module['check'](
            self.root, preview_builder=self.preview_builder,
            legacy_checker=self.legacy_checker, clock=lambda: self.now)
        self.assertEqual((new_progress['completedIds'],
                          new_progress['historicalCompletedIds']), (0, 1))

    def test_cross_lane_receipt_rejects_tamper_duplicate_and_extra_file(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        self.move_completed_id_to_legacy()
        core = self.module['CORE']
        deps = self.legacy_adoption_dependencies()
        core['adopt_newpage'](
            self.root, 'newpage-test1', '00071',
            lockers=self.lockers(), runtime_observer=self.observe_runtime,
            **deps)
        with self.assertRaisesRegex(RuntimeError, 'duplicate'):
            core['check'](self.root,
                          **self.legacy_adoption_dependencies({'OLD0001', '00071'}))
        directory = self.root.parent / 'mca-detail-cross-lane-adoptions'
        (directory / 'unexpected.json').write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'adoption'):
            core['check'](self.root, **deps)
        (directory / 'unexpected.json').unlink()
        detail = (self.root.parent / 'mca-newpage-detail-collection/runs'
                  / 'newpage-test1/items/00071/details/00071.json')
        detail.write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'SHA|detail'):
            core['check'](self.root, **deps)

    def test_prior_run_rejects_changed_source_metadata_even_with_new_inventory(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        changed = copy.deepcopy(self.preview)
        changed['newCandidates'][0]['observedPages'][0]['fetchedAtUtc'] = (
            self.now + timedelta(minutes=3)).isoformat()
        changed['summary']['newCandidateInventorySha256'] = digest(
            changed['newCandidates'])
        with self.assertRaisesRegex(RuntimeError, 'frozen candidate source'):
            self.module['verify_run'](
                self.root, 'newpage-test1',
                preview_builder=lambda _root: changed)

    def test_source_drift_and_unsealed_run_block_new_batch(self):
        self.assertEqual(self.run_batch()['phase'], 'finished')
        self.page.write_text('changed', encoding='utf-8')
        with self.assertRaisesRegex(RuntimeError, 'source'):
            self.module['check'](
                self.root, preview_builder=self.preview_builder,
                legacy_checker=self.legacy_checker, clock=lambda: self.now)
        with self.assertRaisesRegex(RuntimeError, 'source'):
            self.run_batch(run_id='newpage-test2')
        self.assertFalse((self.root.parent / 'mca-newpage-detail-collection'
                          / 'runs/newpage-test2').exists())

    def test_five_hourly_slots_yield_without_transport_or_partial_item(self):
        recent = [(self.now - timedelta(seconds=30 * i)).isoformat()
                  for i in reversed(range(55))]
        self.ledger(recent)
        status = self.run_batch()
        self.assertEqual(status['phase'], 'waiting_capacity')
        self.assertEqual(status['completedIds'], [])
        self.assertEqual(status['requestsThisRun'], 0)
        self.assertEqual(self.calls, [])
        checked = self.module['verify_run'](
            self.root, 'newpage-test1', preview_builder=self.preview_builder)
        self.assertTrue(checked['runCommitted'])
        self.assertEqual(list((self.root.parent / 'mca-newpage-detail-collection'
                               / 'runs/newpage-test1/items').iterdir()), [])

    def test_429_trips_shared_cooldown_and_blocks_further_runs(self):
        def throttle(_identifier, _folder, limiter, *_args, **_kwargs):
            limiter.wait()
            limiter.trip('HTTP 429')
            raise RuntimeError('HTTP 429')

        blocked = self.run_batch(transport=throttle)
        self.assertEqual(blocked['phase'], 'blocked')
        self.assertEqual(blocked['requestsThisRun'], 1)
        self.assertTrue((self.root / 'rate-limit.json').exists())
        with self.assertRaisesRegex(RuntimeError, 'blocked|incomplete'):
            self.run_batch(run_id='newpage-test2')
        self.assertFalse((self.root.parent / 'mca-newpage-detail-collection'
                          / 'runs/newpage-test2').exists())

    def test_production_rejects_dependency_replacement_before_request(self):
        with self.assertRaisesRegex(RuntimeError, 'production'):
            self.module['run_batch'](
                self.module['ROOT'], run_id='newpage-prod-test',
                preview_builder=self.preview_builder,
                legacy_checker=self.legacy_checker,
                transport=self.transport, limiter_factory=self.factory,
                lockers=self.lockers(), clock=lambda: self.now,
                runtime_observer=self.observe_runtime)
        self.assertEqual(self.calls, [])


if __name__ == '__main__':
    unittest.main()
