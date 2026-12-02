"""Offline behavior tests for sealed MCA area-page mirrors."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))
AREA = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'))
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class AreaPageMirrorTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = self.root / 'newdata'
        self.target.mkdir()
        (self.target / 'latest.json').write_bytes(b'old-root-pointer\n')
        self.old_pointer = (self.target / 'latest.json').read_bytes()
        self.run_id = 'area-test-001'
        self.code = '110000000000'
        self.folder = (self.source / 'national-area-page-observations-v1'
                       / 'runs' / self.run_id)
        self.folder.mkdir(parents=True)
        self.make_finished_run()

    def seed_loader(self, _seed, _tree):
        return {'seedCount': 1,
                'seeds': [{'sbcode': self.code, 'sourceNodeId': 'beijing'}]}, 'a' * 64

    def checker(self, source):
        if hasattr(self, 'pinned_overlap'):
            return AREA['check'](source, seed_loader=self.seed_loader,
                                 overlap_attestation=self.pinned_overlap)
        return AREA['check'](source, seed_loader=self.seed_loader)

    def make_legacy_overlap(self):
        isolated = self.folder / f'pages/area-{self.code}/00001.json'
        old = self.source / f'national-area-first-pages-20261119/area-{self.code}/pages/00001.json'
        old.parent.mkdir(parents=True)
        wrapper = json.loads(isolated.read_bytes())
        wrapper['requestedAtUtc'] = '2026-11-21T00:00:00+00:00'
        wrapper['fetchedAtUtc'] = '2026-11-21T00:00:00+00:00'
        old.write_text(json.dumps(wrapper, sort_keys=True), encoding='utf-8')
        first = self.source / 'national-area-first-pages-20261119'
        seeds = self.seed_loader(None, None)[0]['seeds']
        observations = AREA['FIRST']['scan_cache'](first, seeds, 'a' * 64)
        manifest = AREA['FIRST']['progress_document'](
            self.source / 'national-area-tree-seeds-20261119.json',
            'a' * 64, seeds, observations)
        (first / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        isolated_wrapper = json.loads(isolated.read_bytes())
        self.pinned_overlap = {self.code: {
            'isolatedRunId': self.run_id,
            'legacyFileSha256': sha(old.read_bytes()),
            'isolatedFileSha256': sha(isolated.read_bytes()),
            'legacyResponseSha256': wrapper['responseSha256'],
            'isolatedResponseSha256': isolated_wrapper['responseSha256'],
            'rowOrderDrift': False}}
        return old

    def make_finished_run(self):
        payload = {'code': 0, 'data': {'current': 1, 'size': 10,
                                     'total': 1,
                                     'records': [{'axbe0001': 'ID-001'}]}}
        body = (json.dumps(payload, sort_keys=True) + '\n').encode()
        timestamp = datetime(2026, 11, 20, tzinfo=timezone.utc).isoformat()
        wrapper = {'schemaVersion': 1, 'fetchedAtUtc': timestamp,
                   'requestedAtUtc': timestamp,
                   'request': {'url': AREA['FETCHER']['API_BASE']
                               + AREA['FETCHER']['LIST_PATH'],
                               'method': 'POST',
                               'params': AREA['FETCHER']['page_params'](
                                   1, self.code, True)},
                   'httpStatus': 200, 'responseSha256': sha(body),
                   'rawBodyBase64': base64.b64encode(body).decode('ascii'),
                   'response': payload}
        page = self.folder / f'pages/area-{self.code}/00001.json'
        page.parent.mkdir(parents=True)
        page.write_text(json.dumps(wrapper, sort_keys=True), encoding='utf-8')
        plan = {'schemaVersion': 1, 'runId': self.run_id, 'lane': 'first',
                'sourceSeedSha256': 'a' * 64,
                'selectedPages': [{'areaCode': self.code,
                                   'pageNumber': 1,
                                   'firstPageSha256': None}],
                'maxPages': 1, 'maxRequests': 2, **FLAGS}
        status = {'schemaVersion': 1, 'runId': self.run_id,
                  'phase': 'finished', 'error': None,
                  'completedPages': [f'{self.code}:1'],
                  'requestsThisRun': 2, **FLAGS}
        (self.folder / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
        (self.folder / 'status.json').write_text(json.dumps(status), encoding='utf-8')
        receipt = {'schemaVersion': 1,
                   'kind': 'mca-area-pages-run-receipt',
                   'runId': self.run_id,
                   'filesSha256': AREA['CORE']['inventory'](self.folder),
                   **FLAGS}
        (self.folder / 'receipt.json').write_text(
            json.dumps(receipt), encoding='utf-8')

    def sync(self):
        with patch.object(socket.socket, 'connect',
                          side_effect=AssertionError('network forbidden')):
            return SYNC['sync_area_page_observations'](
                self.source, self.target, checker=self.checker)

    def sidecar(self):
        return self.target / 'area-page-observations'

    def test_mirrors_every_sealed_run_byte_and_preserves_root_pointer(self):
        self.assertEqual(self.checker(self.source)['observedFirstPages'], 1)
        report = self.sync()
        self.assertEqual(report['sealedRuns'], 1)
        self.assertEqual(report['observedPages'], 1)
        self.assertEqual(report['fileCount'], 4)
        self.assertEqual((self.target / 'latest.json').read_bytes(),
                         self.old_pointer)
        pointer = json.loads((self.sidecar() / 'latest.json').read_bytes())
        snapshot_raw = (self.sidecar() / 'snapshots'
                        / (pointer['snapshotSha256'] + '.json')).read_bytes()
        self.assertEqual(sha(snapshot_raw), pointer['snapshotSha256'])
        snapshot = json.loads(snapshot_raw)
        self.assertFalse(snapshot['publishable'])
        for row in snapshot['files']:
            source = self.source / 'national-area-page-observations-v1/runs' / row['sourceRelativePath']
            copied = self.sidecar() / row['objectRelativePath']
            self.assertEqual(copied.read_bytes(), source.read_bytes())
            self.assertEqual(sha(copied.read_bytes()), row['sha256'])
        self.assertTrue(SYNC['verify_area_page_observations'](
            self.source, self.target)['verified'])

    def test_second_sync_is_noop_and_source_drift_breaks_readonly_verify(self):
        first = self.sync()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        again = self.sync()
        self.assertTrue(again['unchanged'])
        self.assertEqual(first['snapshotSha256'], again['snapshotSha256'])
        self.assertEqual(pointer, (self.sidecar() / 'latest.json').read_bytes())
        page = self.folder / f'pages/area-{self.code}/00001.json'
        page.write_bytes(page.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'SHA|source|bytes'):
            SYNC['verify_area_page_observations'](self.source, self.target)

    def test_running_or_blocked_run_is_never_mirrored(self):
        for phase in ('running', 'blocked'):
            with self.subTest(phase=phase):
                status = json.loads((self.folder / 'status.json').read_bytes())
                status['phase'] = phase
                (self.folder / 'status.json').write_text(
                    json.dumps(status), encoding='utf-8')
                with self.assertRaises(RuntimeError):
                    self.sync()
                self.assertFalse((self.sidecar() / 'latest.json').exists())

    def test_receipt_drift_blocks_new_snapshot(self):
        receipt = self.folder / 'receipt.json'
        value = json.loads(receipt.read_bytes())
        value['filesSha256']['plan.json'] = '0' * 64
        receipt.write_text(json.dumps(value), encoding='utf-8')
        with self.assertRaises(RuntimeError):
            self.sync()
        self.assertFalse((self.sidecar() / 'latest.json').exists())

    def test_source_drift_during_copy_does_not_publish_snapshot(self):
        calls = 0
        page = self.folder / f'pages/area-{self.code}/00001.json'

        def drifting_checker(source):
            nonlocal calls
            report = self.checker(source)
            calls += 1
            if calls == 1:
                page.write_bytes(page.read_bytes() + b' ')
            return report

        with self.assertRaises(RuntimeError):
            SYNC['sync_area_page_observations'](
                self.source, self.target, checker=drifting_checker)
        self.assertEqual(calls, 1)
        self.assertFalse((self.sidecar() / 'latest.json').exists())
        self.assertEqual((self.target / 'latest.json').read_bytes(),
                         self.old_pointer)

    def test_corrupt_immutable_object_fails_readonly_verification(self):
        self.sync()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        snapshot_sha = json.loads(pointer)['snapshotSha256']
        snapshot = json.loads((self.sidecar() / 'snapshots'
                               / (snapshot_sha + '.json')).read_bytes())
        row = snapshot['files'][0]
        blob = self.sidecar() / row['objectRelativePath']
        blob.write_bytes(blob.read_bytes() + b' ')
        with self.assertRaises(RuntimeError):
            SYNC['verify_area_page_observations'](self.source, self.target)
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_attested_legacy_recapture_and_isolated_bytes_share_sidecar(self):
        old = self.make_legacy_overlap()
        self.assertEqual(self.checker(self.source)['observedFirstPages'], 1)
        result = self.sync()
        self.assertEqual(result['observedPages'], 1)
        self.assertEqual(result['attestedLegacyRecaptures'], 1)
        self.assertEqual(result['fileCount'], 5)
        self.assertEqual((self.target / 'latest.json').read_bytes(),
                         self.old_pointer)
        snapshot = SYNC['load_latest'](self.sidecar())
        rows = snapshot['files']
        recaptured = [row for row in rows
                      if row['category'] == 'attestedLegacyFirstPageRecapture']
        self.assertEqual(len(recaptured), 1)
        self.assertEqual((self.sidecar() / recaptured[0]['objectRelativePath']).read_bytes(),
                         old.read_bytes())
        isolated = self.folder / f'pages/area-{self.code}/00001.json'
        self.assertTrue(any((self.sidecar() / row['objectRelativePath']).read_bytes()
                            == isolated.read_bytes() for row in rows))
        self.assertTrue(SYNC['verify_area_page_observations'](
            self.source, self.target)['verified'])


if __name__ == '__main__':
    unittest.main()
