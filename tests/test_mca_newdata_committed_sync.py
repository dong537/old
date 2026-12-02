"""Offline tests for mirroring only committed MCA detail item evidence."""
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
MODULE = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class CommittedDetailSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        (self.source / 'manifest.json').write_bytes(b'{}\n')
        self.target = self.root / 'newdata'
        MODULE['sync'](self.source, self.target)
        self.old_pointer = (self.target / 'latest.json').read_bytes()
        self.run_id = 'detail-20261120-1322'
        self.run = self.root / 'mca-detail-collection' / 'runs' / self.run_id
        self.run.mkdir(parents=True)
        (self.run / 'status.json').write_text(json.dumps({
            'runId': self.run_id, 'phase': 'running', 'completedIds': ['13651'],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False}), encoding='utf-8')
        self.original = {}
        self.add_item('13651')
        self.write('items/14294/source.json', b'{"pending":true}\n')
        self.sync = MODULE['sync_committed_details']

    def write(self, relative, raw):
        path = self.run / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return path

    def add_item(self, identifier):
        files = {
            'source.json': b'{"source":"list"}\r\n',
            'ledger-before.json': b'{"used":0}\n',
            'detail-checkpoints/' + identifier + '/orgBaseDetail.json':
                b'{"response":{"count":0}}\n',
            'detail-checkpoints/' + identifier + '/yangLaoOrgDetail.json':
                b'{"response":{"items":[]}}\n',
            'details/' + identifier + '.json': b'{"endpoints":{}}\n',
            'ledger-after.json': b'{"used":2}\n',
        }
        for relative, raw in files.items():
            self.write(f'items/{identifier}/{relative}', raw)
            self.original[f'{self.run_id}/items/{identifier}/{relative}'] = raw
        receipt = {'kind': 'mca-detail-item-receipt',
                   'institutionId': identifier,
                   'filesSha256': {name: sha(raw) for name, raw in files.items()}}
        receipt_raw = (json.dumps(receipt, sort_keys=True) + '\n').encode()
        self.write(f'items/{identifier}/receipt.json', receipt_raw)
        self.original[f'{self.run_id}/items/{identifier}/receipt.json'] = receipt_raw

    def add_salvage(self):
        identifier = '14294'
        files = {
            'source.json': b'{"source":"list"}\n',
            'ledger-before.json': b'{"used":2}\n',
            'detail-checkpoints/' + identifier + '/orgBaseDetail.json':
                b'{"response":{"count":1}}\n',
            'detail-checkpoints/' + identifier + '/yangLaoOrgDetail.json':
                b'{"response":{"items":[1]}}\n',
            'details/' + identifier + '.json': b'{"endpoints":{"complete":true}}\n',
            'ledger-after.json': b'{"used":3}\n',
            'clock-events/event.json': b'{"status":200}\n',
        }
        for relative, raw in files.items():
            self.write(f'items/{identifier}/{relative}', raw)
            self.original[f'{self.run_id}/items/{identifier}/{relative}'] = raw
        status = json.loads((self.run / 'status.json').read_bytes())
        status['phase'] = 'blocked'
        (self.run / 'status.json').write_text(json.dumps(status), encoding='utf-8')
        self.proof = {'kind': 'mca-detail-blocked-run-salvage',
                      'runId': self.run_id, 'verifiedIds': ['13651', identifier],
                      'candidateReceipt': {'institutionId': identifier,
                                           'filesSha256': {name: sha(raw)
                                                           for name, raw in files.items()}}}
        self.proof_path = (self.root / 'mca-detail-collection' / 'salvages' /
                           (self.run_id + '.json'))
        self.proof_path.parent.mkdir(parents=True)
        self.proof_path.write_bytes((json.dumps(self.proof, sort_keys=True) + '\n').encode())

    def salvage_verifier(self, root, run_id):
        self.assertEqual(Path(root), self.source.resolve())
        self.assertEqual(run_id, self.run_id)
        return {'phase': 'salvaged', 'runId': self.run_id,
                'verifiedIds': ['13651', '14294'],
                'attestationSha256': sha(self.proof_path.read_bytes())}

    def verifier(self, root, run_id):
        self.assertEqual(Path(root), self.source.resolve())
        self.assertEqual(run_id, self.run_id)
        return json.loads((self.run / 'status.json').read_bytes())

    def sidecar(self):
        return self.target / 'detail-collection'

    def snapshot(self):
        pointer = json.loads((self.sidecar() / 'latest.json').read_bytes())
        raw = (self.sidecar() / 'snapshots' /
               (pointer['snapshotSha256'] + '.json')).read_bytes()
        self.assertEqual(sha(raw), pointer['snapshotSha256'])
        return json.loads(raw)

    def run_offline(self, **kwargs):
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            return self.sync(self.source, self.target, verifier=self.verifier, **kwargs)

    def test_mirrors_exact_committed_bytes_and_excludes_incomplete_item(self):
        result = self.run_offline()
        snapshot = self.snapshot()
        self.assertEqual(result['committedItems'], 1)
        self.assertEqual(result['fileCount'], 7)
        self.assertEqual(result['excludedUncommittedItems'], 1)
        self.assertEqual(snapshot['fileCount'], 7)
        self.assertEqual(len(snapshot['files']), 7)
        self.assertFalse(snapshot['publishable'])
        self.assertEqual((self.target / 'latest.json').read_bytes(), self.old_pointer)
        for row in snapshot['files']:
            original = self.original[row['sourceRelativePath']]
            self.assertEqual((self.sidecar() / row['objectRelativePath']).read_bytes(), original)
            self.assertEqual((self.root / 'mca-detail-collection' / 'runs' /
                              row['sourceRelativePath']).read_bytes(), original)
            self.assertEqual(row['sha256'], sha(original))
        self.assertNotIn('14294', json.dumps(snapshot))
        self.assertNotIn('status.json', json.dumps(snapshot))

    def test_second_sync_is_noop_and_readonly_verifier_checks_bytes(self):
        first = self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        second = self.run_offline()
        self.assertTrue(second['unchanged'])
        self.assertEqual(first['snapshotSha256'], second['snapshotSha256'])
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            report = MODULE['verify_committed_details'](self.source, self.target)
        self.assertEqual(report['fileCount'], 7)

    def test_source_receipt_drift_blocks_pointer(self):
        self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        self.write('items/13651/ledger-after.json', b'{"used":3}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|receipt'):
            self.run_offline()
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_corrupt_existing_object_blocks_pointer(self):
        self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        row = self.snapshot()['files'][0]
        (self.sidecar() / row['objectRelativePath']).write_bytes(b'CORRUPTED')
        with self.assertRaisesRegex(RuntimeError, 'corruption|SHA'):
            self.run_offline()
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_new_commit_during_sync_blocks_pointer(self):
        self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        calls = 0

        def changing_verifier(root, run_id):
            nonlocal calls
            calls += 1
            result = self.verifier(root, run_id)
            if calls == 2:
                result['completedIds'] = ['13651', '14294']
            return result

        with self.assertRaisesRegex(RuntimeError, 'changed|drift'):
            self.sync(self.source, self.target, verifier=changing_verifier)
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_rejects_dependency_replacement_for_production_source(self):
        with patch.dict(self.sync.__globals__, {'DEFAULT_SOURCE': self.source}):
            with self.assertRaisesRegex(ValueError, 'production|verifier'):
                self.run_offline()

    def test_salvage_adds_seven_files_and_proof_in_separate_namespace(self):
        first = self.run_offline()
        self.add_salvage()
        second = self.run_offline(salvage_verifier=self.salvage_verifier)
        snapshot = self.snapshot()
        self.assertNotEqual(second['snapshotSha256'], first['snapshotSha256'])
        self.assertEqual(second['committedItems'], 1)
        self.assertEqual(second['salvagedItems'], 1)
        self.assertEqual(second['excludedUncommittedItems'], 0)
        self.assertEqual(second['fileCount'], 15)
        salvaged = [row for row in snapshot['files']
                    if row['category'] == 'salvagedDetailItemEvidence']
        proof = [row for row in snapshot['files']
                 if row['category'] == 'salvageAttestation']
        self.assertEqual(len(salvaged), 7)
        self.assertEqual(len(proof), 1)
        self.assertEqual(snapshot['salvages'][0]['attestationSha256'],
                         sha(self.proof_path.read_bytes()))
        for row in salvaged:
            self.assertTrue(row['objectRelativePath'].startswith('salvaged/'))
            self.assertEqual((self.sidecar() / row['objectRelativePath']).read_bytes(),
                             self.original[row['sourceRelativePath']])
        self.assertTrue(proof[0]['objectRelativePath'].startswith('salvaged/'))
        self.assertEqual((self.sidecar() / proof[0]['objectRelativePath']).read_bytes(),
                         self.proof_path.read_bytes())
        self.assertEqual((self.target / 'latest.json').read_bytes(), self.old_pointer)
        self.assertTrue((self.sidecar() / 'snapshots' /
                         (first['snapshotSha256'] + '.json')).exists())
        self.assertFalse((self.run / 'items/14294/receipt.json').exists())

    def test_salvage_source_drift_blocks_pointer(self):
        self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        self.add_salvage()
        self.write('items/14294/ledger-after.json', b'{"used":4}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|salvage'):
            self.run_offline(salvage_verifier=self.salvage_verifier)
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_salvage_attestation_drift_during_sync_blocks_pointer(self):
        self.run_offline()
        pointer = (self.sidecar() / 'latest.json').read_bytes()
        self.add_salvage()
        calls = 0

        def changing_salvage(root, run_id):
            nonlocal calls
            calls += 1
            result = self.salvage_verifier(root, run_id)
            if calls == 2:
                result['attestationSha256'] = '0' * 64
            return result

        with self.assertRaisesRegex(RuntimeError, 'changed|drift|SHA'):
            self.run_offline(salvage_verifier=changing_salvage)
        self.assertEqual((self.sidecar() / 'latest.json').read_bytes(), pointer)

    def test_readonly_verifier_rechecks_salvage_attestation(self):
        self.add_salvage()
        self.run_offline(salvage_verifier=self.salvage_verifier)
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            report = MODULE['verify_committed_details'](
                self.source, self.target, salvage_verifier=self.salvage_verifier)
        self.assertEqual(report['salvagedItems'], 1)

        def wrong_verifier(root, run_id):
            result = self.salvage_verifier(root, run_id)
            result['attestationSha256'] = '0' * 64
            return result

        with self.assertRaisesRegex(RuntimeError, 'salvage|SHA'):
            MODULE['verify_committed_details'](
                self.source, self.target, salvage_verifier=wrong_verifier)

    def test_rejects_salvage_verifier_replacement_for_production_source(self):
        self.add_salvage()
        with patch.dict(self.sync.__globals__, {'DEFAULT_SOURCE': self.source}):
            with self.assertRaisesRegex(ValueError, 'production|verifier'):
                self.run_offline(salvage_verifier=self.salvage_verifier)


if __name__ == '__main__':
    unittest.main()
