"""Offline behavior tests for sealed new-area-page detail evidence mirroring."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newpage-details.py'))


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def digest(value):
    return hashlib.sha256(value).hexdigest()


class NewPageDetailMirrorTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(patch.stopall)
        patch.object(socket.socket, 'connect', side_effect=AssertionError('network forbidden')).start()
        patch.object(socket, 'create_connection', side_effect=AssertionError('network forbidden')).start()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = self.base / 'newdata'
        self.target.mkdir()
        (self.target / 'latest.json').write_bytes(b'{"legacy":true}\n')
        self.legacy_pointer = (self.target / 'latest.json').read_bytes()
        self.run_id = 'newpage-test1'
        self.run = (self.base / 'mca-newpage-detail-collection' / 'runs'
                    / self.run_id)
        self.item = self.run / 'items' / '00071'
        self.item.mkdir(parents=True)
        self.put(self.run / 'plan.json', {'selectedItems': [{'institutionId': '00071'}]})
        self.put(self.run / 'status.json', {'phase': 'finished',
                                          'completedIds': ['00071']})
        source_raw = self.put(self.item / 'source.json', {'institutionId': '00071'})
        self.put(self.item / 'receipt.json', {'kind': 'mca-detail-item-receipt',
                                             'institutionId': '00071',
                                             'filesSha256': {'source.json': digest(source_raw)}})
        self.seal()

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        content = raw(value)
        path.write_bytes(content)
        return content

    def seal(self):
        inventory = {path.relative_to(self.run).as_posix(): digest(path.read_bytes())
                     for path in self.run.rglob('*.json')
                     if path.name != 'receipt.json' or path.parent != self.run}
        self.put(self.run / 'receipt.json', {'kind': 'mca-newpage-detail-run-receipt',
                                            'runId': self.run_id,
                                            'filesSha256': inventory})

    def verifier(self, source, run_id):
        self.assertEqual((source, run_id), (self.source.resolve(), self.run_id))
        status = json.loads((self.run / 'status.json').read_bytes())
        return {'verified': True, 'runCommitted': status['phase'] == 'finished',
                'phase': status['phase'], 'runId': run_id,
                'completedIds': status['completedIds'], 'error': None,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False}

    def sidecar(self):
        return self.target / 'newpage-detail-collection'

    def test_roundtrip_preserves_all_sealed_bytes_and_legacy_pointer(self):
        report = SYNC['sync_newpage_details'](
            self.source, self.target, verifier=self.verifier)
        self.assertEqual(report['committedItems'], 1)
        self.assertEqual(report['sealedRuns'], 1)
        self.assertFalse(report['unchanged'])
        self.assertEqual((self.target / 'latest.json').read_bytes(), self.legacy_pointer)
        snapshot = SYNC['load_latest'](self.sidecar())
        self.assertEqual(snapshot['fileCount'], len(snapshot['files']))
        self.assertEqual(len(snapshot['files']), 5)
        for row in snapshot['files']:
            original = (self.base / 'mca-newpage-detail-collection' / 'runs'
                        / row['sourceRelativePath']).read_bytes()
            stored = (self.sidecar() / row['objectRelativePath']).read_bytes()
            self.assertEqual(stored, original)
            self.assertEqual(digest(stored), row['sha256'])
        self.assertTrue(SYNC['verify_newpage_details'](
            self.source, self.target, verifier=self.verifier)['verified'])
        again = SYNC['sync_newpage_details'](
            self.source, self.target, verifier=self.verifier)
        self.assertTrue(again['unchanged'])
        self.assertEqual(again['newObjects'], 0)
        self.assertEqual(again['snapshotSha256'], report['snapshotSha256'])

    def test_running_or_blocked_run_does_not_advance_pointer(self):
        for phase in ('running', 'blocked'):
            with self.subTest(phase=phase):
                self.put(self.run / 'status.json', {'phase': phase,
                                                  'completedIds': ['00071']})
                self.seal()
                with self.assertRaisesRegex(RuntimeError, 'sealed|committed'):
                    SYNC['sync_newpage_details'](
                        self.source, self.target, verifier=self.verifier)
                self.assertFalse((self.sidecar() / 'latest.json').exists())

    def test_source_drift_invalidates_snapshot_verification(self):
        SYNC['sync_newpage_details'](
            self.source, self.target, verifier=self.verifier)
        (self.item / 'source.json').write_bytes(b'{"changed":true}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|differs'):
            SYNC['verify_newpage_details'](
                self.source, self.target, verifier=self.verifier)

    def test_readonly_verify_rechecks_current_candidate_provenance(self):
        SYNC['sync_newpage_details'](
            self.source, self.target, verifier=self.verifier)
        def changed_candidate(_source, _run_id):
            raise RuntimeError('candidate source page drift')
        with self.assertRaisesRegex(RuntimeError, 'candidate source page drift'):
            SYNC['verify_newpage_details'](
                self.source, self.target, verifier=changed_candidate)

    def test_new_sealed_run_requires_resync_before_latest_verifies(self):
        SYNC['sync_newpage_details'](
            self.source, self.target, verifier=self.verifier)
        second = self.base / 'mca-newpage-detail-collection/runs/newpage-test2'
        second_item = second / 'items/00072'
        second_item.mkdir(parents=True)
        self.put(second / 'plan.json', {'selectedItems': [{'institutionId': '00072'}]})
        self.put(second / 'status.json', {'phase': 'finished',
                                        'completedIds': ['00072']})
        item_source = self.put(second_item / 'source.json', {'institutionId': '00072'})
        self.put(second_item / 'receipt.json', {'kind': 'mca-detail-item-receipt',
                                               'institutionId': '00072',
                                               'filesSha256': {'source.json': digest(item_source)}})
        hashes = {path.relative_to(second).as_posix(): digest(path.read_bytes())
                  for path in second.rglob('*.json')}
        self.put(second / 'receipt.json', {'kind': 'mca-newpage-detail-run-receipt',
                                          'runId': 'newpage-test2', 'filesSha256': hashes})
        def verifier(source, run_id):
            if run_id == self.run_id:
                return self.verifier(source, run_id)
            return {'verified': True, 'runCommitted': True, 'phase': 'finished',
                    'runId': run_id, 'completedIds': ['00072'], 'error': None,
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False}
        with self.assertRaisesRegex(RuntimeError, 'snapshot|sealed'):
            SYNC['verify_newpage_details'](
                self.source, self.target, verifier=verifier)

    def test_production_verifier_injection_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'production'):
            SYNC['sync_newpage_details'](
                SYNC['DEFAULT_SOURCE'], self.target, verifier=self.verifier)


if __name__ == '__main__':
    unittest.main()
