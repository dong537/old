"""Offline integrity checks for one blocked interleaved controller."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-interleaved-blocked-v1.py'
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    path.write_bytes(raw)
    return raw


class BlockedAttestationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = root / 'newdata'
        self.target.mkdir()
        self.old = root / 'mca-interleaved-controller/runs/cycle-20261120-live1'
        self.old.mkdir(parents=True)
        self.child_id = 'cycle-20261120-live1-f0001'
        child = self.source / 'national-area-page-observations-v1/runs' / self.child_id
        child.mkdir(parents=True)
        self.child = child
        start = datetime(2026, 11, 20, 7, 39, 51, tzinfo=timezone.utc)
        end = start + timedelta(minutes=7)
        tasks = []
        for number in range(1, 6):
            code = f'{number:012d}'
            tasks.append({'areaCode': code, 'pageNumber': 1,
                          'firstPageSha256': None})
            put(child / f'pages/area-{code}/00001.json', {'sample': number})
        put(child / 'plan.json', {'schemaVersion': 1, 'runId': self.child_id,
                                 'lane': 'first', 'selectedPages': tasks,
                                 'maxPages': 5, 'maxRequests': 12, **FLAGS})
        put(child / 'status.json', {'schemaVersion': 1, 'runId': self.child_id,
                                   'phase': 'finished',
                                   'startedAtUtc': start.isoformat(),
                                   'endedAtUtc': end.isoformat(),
                                   'completedPages': [f'{row["areaCode"]}:1'
                                                      for row in tasks],
                                   'requestsThisRun': 6, 'error': None,
                                   **FLAGS})
        inventory = {file.relative_to(child).as_posix(): sha(file.read_bytes())
                     for file in child.rglob('*.json')}
        receipt_raw = put(child / 'receipt.json', {
            'schemaVersion': 1, 'kind': 'mca-area-pages-run-receipt',
            'runId': self.child_id, 'filesSha256': inventory, **FLAGS})
        sidecar = self.target / 'area-page-observations'
        rows = []
        for file in sorted(child.rglob('*.json')):
            raw = file.read_bytes()
            digest = sha(raw)
            relative = f'{self.child_id}/{file.relative_to(child).as_posix()}'
            blob = f'objects/{digest[:2]}/{digest}.json'
            (sidecar / blob).parent.mkdir(parents=True, exist_ok=True)
            (sidecar / blob).write_bytes(raw)
            rows.append({'sourceRelativePath': relative, 'sha256': digest,
                         'bytes': len(raw), 'objectRelativePath': blob,
                         'category': SYNC['area_category'](relative)})
        snapshot_raw = put(sidecar / 'snapshots/draft.json', {
            'schemaVersion': 1, 'scope': SYNC['AREA_SCOPE'],
            'sourceRoot': str(self.source.resolve()),
            'fileCount': len(rows), 'sealedRuns': 1, 'observedPages': 5,
            'files': rows, **FLAGS})
        snapshot_sha = sha(snapshot_raw)
        (sidecar / 'snapshots/draft.json').rename(
            sidecar / 'snapshots' / f'{snapshot_sha}.json')
        put(sidecar / 'latest.json', {'schemaVersion': 1,
                                     'snapshotSha256': snapshot_sha})
        status_raw = put(self.old / 'status.json', {
            'schemaVersion': 1, 'controllerRunId': self.old.name,
            'phase': 'blocked', 'errorType': 'RuntimeProbeError',
            'startedAtUtc': start.isoformat(),
            'endedAtUtc': (end + timedelta(minutes=1)).isoformat(),
            'completedBatches': 1, 'cursor': 1,
            'counts': {'first': 5},
            'batches': [{'lane': 'first', 'runId': self.child_id,
                         'newlyCompleted': 5, 'requestSlots': 6,
                         'snapshotSha256': snapshot_sha,
                         'phase': 'finished'}], **FLAGS})
        self.ledger = put(self.source / 'hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': [
                (start + timedelta(minutes=i)).isoformat()
                for i in range(1, 7)]})
        self.expected = {
            'controllerRunId': self.old.name,
            'controllerStatusSha256': sha(status_raw),
            'childRunId': self.child_id,
            'childReceiptSha256': sha(receipt_raw),
            'mirrorSnapshotSha256': snapshot_sha,
            'ledgerSnapshotSha256': sha(self.ledger),
            'firstCountAfter': 5,
        }

    def load(self):
        self.assertTrue(SCRIPT.is_file(), 'attester implementation is missing')
        return runpy.run_path(str(SCRIPT))

    def test_seal_and_verify_once_without_mutating_originals_or_network(self):
        module = self.load()
        old_status = self.old.joinpath('status.json').read_bytes()
        child_receipt = self.child.joinpath('receipt.json').read_bytes()
        with patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
            result = module['seal_attestation'](
                self.source, self.target, self.old, expected=self.expected,
                semantic_checker=lambda source, target, snapshot: True)
            verified = module['verify_attestation'](
                self.source, self.target, self.old, expected=self.expected,
                semantic_checker=lambda source, target, snapshot: True)
        self.assertTrue(result['verified'])
        self.assertTrue(verified['verified'])
        self.assertEqual(verified['completedPages'], 5)
        self.assertEqual(verified['requestSlots'], 6)
        self.assertEqual(self.old.joinpath('status.json').read_bytes(), old_status)
        self.assertEqual(self.child.joinpath('receipt.json').read_bytes(), child_receipt)
        with self.assertRaisesRegex(RuntimeError, 'already exists'):
            module['seal_attestation'](
                self.source, self.target, self.old, expected=self.expected,
                semantic_checker=lambda source, target, snapshot: True)

    def test_tampered_source_or_mirror_cannot_pass(self):
        module = self.load()
        page = next(self.child.glob('pages/**/*.json'))
        page.write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|inventory'):
            module['audit_evidence'](
                self.source, self.target, self.old, self.expected,
                self.ledger)

    def test_tampered_mirror_object_cannot_pass(self):
        module = self.load()
        snapshot_sha = self.expected['mirrorSnapshotSha256']
        snapshot = json.loads((self.target / 'area-page-observations/snapshots' /
                               f'{snapshot_sha}.json').read_bytes())
        object_path = (self.target / 'area-page-observations' /
                       snapshot['files'][0]['objectRelativePath'])
        object_path.write_bytes(b'{}\n')
        with self.assertRaisesRegex(RuntimeError, 'SHA|source or object'):
            module['audit_evidence'](
                self.source, self.target, self.old, self.expected,
                self.ledger)

    def test_uncheckpointed_second_child_blocks_attestation(self):
        module = self.load()
        (self.child.parent / 'cycle-20261120-live1-p0002').mkdir()
        with self.assertRaisesRegex(RuntimeError, 'uncheckpointed child'):
            module['audit_evidence'](
                self.source, self.target, self.old, self.expected,
                self.ledger)

    def test_six_ledger_slots_must_match_child_window(self):
        module = self.load()
        ledger = json.loads(self.ledger)
        ledger['requestStartedAtUtc'].pop()
        shortened = (json.dumps(ledger, sort_keys=True) + '\n').encode()
        expected = {**self.expected, 'ledgerSnapshotSha256': sha(shortened)}
        with self.assertRaisesRegex(RuntimeError, 'six|6'):
            module['audit_evidence'](
                self.source, self.target, self.old, expected, shortened)

    def test_status_sha_pin_rejects_modified_blocked_original(self):
        module = self.load()
        with (self.old / 'status.json').open('ab') as stream:
            stream.write(b' ')
        with self.assertRaisesRegex(RuntimeError, 'status SHA'):
            module['audit_evidence'](
                self.source, self.target, self.old, self.expected,
                self.ledger)

    def test_ledger_is_pinned_at_seal_time_when_other_hashes_are_fixed(self):
        module = self.load()
        pins = {key: value for key, value in self.expected.items()
                if key != 'ledgerSnapshotSha256'}
        checked = module['with_ledger_pin'](pins, self.ledger)
        self.assertEqual(checked['ledgerSnapshotSha256'], sha(self.ledger))
        with self.assertRaisesRegex(RuntimeError, 'ledger SHA'):
            module['with_ledger_pin'](self.expected, b'{}')

    def test_live_ledger_drift_during_seal_prevents_proof(self):
        module = self.load()
        ledger_path = self.source / 'hourly-request-budget.json'

        def drift(source, target, snapshot):
            ledger_path.write_bytes(self.ledger + b' ')
            return True

        with self.assertRaisesRegex(RuntimeError, 'changed during'):
            module['seal_attestation'](
                self.source, self.target, self.old, expected=self.expected,
                semantic_checker=drift)
        self.assertFalse(module['evidence_folder'](self.old).exists())

    def test_changed_proof_cannot_be_verified(self):
        module = self.load()
        checker = lambda source, target, snapshot: True
        module['seal_attestation'](
            self.source, self.target, self.old, expected=self.expected,
            semantic_checker=checker)
        proof_path = module['evidence_folder'](self.old) / 'proof.json'
        proof = json.loads(proof_path.read_bytes())
        proof['requestSlots'] = 5
        put(proof_path, proof)
        with self.assertRaisesRegex(RuntimeError, 'proof differs'):
            module['verify_attestation'](
                self.source, self.target, self.old, expected=self.expected,
                semantic_checker=checker)

    def test_proof_byte_sha_pin_rejects_whitespace_tampering(self):
        module = self.load()
        checker = lambda source, target, snapshot: True
        module['seal_attestation'](
            self.source, self.target, self.old, expected=self.expected,
            semantic_checker=checker)
        proof_path = module['evidence_folder'](self.old) / 'proof.json'
        pinned = {**self.expected, 'proofSha256': sha(proof_path.read_bytes())}
        verified = module['verify_attestation'](
            self.source, self.target, self.old, expected=pinned,
            semantic_checker=checker)
        self.assertTrue(verified['verified'])
        with proof_path.open('ab') as stream:
            stream.write(b' ')
        with self.assertRaisesRegex(RuntimeError, 'proof SHA'):
            module['verify_attestation'](
                self.source, self.target, self.old, expected=pinned,
                semantic_checker=checker)


if __name__ == '__main__':
    unittest.main()
