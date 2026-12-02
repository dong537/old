"""Offline behavioral checks for independent V6 short-ID evidence verification."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/verify-mca-v6-short-id-recovery.py'


def payload(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


class VerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT), run_name='test_v6_readonly_verify')

    def test_ledger_delta_allows_expired_prefix_only_and_counts_detail_slots(self):
        now = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
        old = [now - timedelta(minutes=90), now - timedelta(minutes=89)]
        new = [now, now + timedelta(seconds=65)]
        before = payload({'schemaVersion': 1, 'limit': 60,
                          'windowSeconds': 3600,
                          'requestStartedAtUtc': [x.isoformat() for x in old]})
        after = payload({'schemaVersion': 1, 'limit': 60,
                         'windowSeconds': 3600,
                         'requestStartedAtUtc': [x.isoformat() for x in new]})
        child = {'requestsThisRun': 2,
                 'startedAtUtc': (now - timedelta(seconds=1)).isoformat(),
                 'endedAtUtc': (new[-1] + timedelta(seconds=1)).isoformat()}
        self.assertEqual(self.module['ledger_delta'](before, after, child), 2)
        with self.assertRaisesRegex(RuntimeError, 'ledger'):
            self.module['ledger_delta'](before, after, {**child, 'requestsThisRun': 1})

    def test_endpoint_requires_original_body_and_same_string_id(self):
        identifier = '7451'
        body = payload({'code': 0, 'data': {'axbe0001': identifier}})
        name = 'orgBaseDetail'
        base = 'https://example.invalid/'
        wrapper = {'request': {'method': 'POST', 'url': base + name,
                               'params': {'axbe0001': identifier}},
                   'httpStatus': 200, 'response': json.loads(body),
                   'requestedAtUtc': '2026-11-20T08:00:00+00:00',
                   'fetchedAtUtc': '2026-11-20T08:00:01+00:00',
                   'rawBodyBase64': base64.b64encode(body).decode('ascii'),
                   'responseSha256': hashlib.sha256(body).hexdigest()}
        self.module['check_endpoint'](name, identifier, wrapper, base)
        with self.assertRaisesRegex(RuntimeError, 'ID'):
            self.module['check_endpoint'](
                name, identifier, {**wrapper, 'response':
                                   {'code': 0, 'data': {'axbe0001': 7451}}}, base)
        with self.assertRaisesRegex(RuntimeError, 'raw'):
            self.module['check_endpoint'](name, identifier,
                                          {**wrapper, 'responseSha256': '0' * 64}, base)
        with self.assertRaisesRegex(RuntimeError, 'timestamp'):
            self.module['check_endpoint'](name, identifier,
                                          {**wrapper, 'fetchedAtUtc':
                                           '2026-11-20T07:59:59+00:00'}, base)

    def test_mirror_checks_unrequired_objects_and_allows_known_later_status(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source, mirror = base / 'source', base / 'mirror'
            source.mkdir()
            (mirror / 'snapshots').mkdir(parents=True)
            pinned = payload({'source': 1})
            extra = payload({'extra': 2})
            status = payload({'phase': 'running_detail'})
            originals = {'a.json': pinned, 'extra.json': extra,
                         'batch-runs/state.status.json': status}
            rows = []
            for name, raw in originals.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()
                object_name = f'objects/{digest[:2]}/{digest}.json'
                object_path = mirror / object_name
                object_path.parent.mkdir(parents=True, exist_ok=True)
                object_path.write_bytes(raw)
                rows.append({'sourceRelativePath': name,
                             'objectRelativePath': object_name,
                             'sha256': digest, 'bytes': len(raw)})
            snapshot = {'schemaVersion': 1, 'sourceRoot': str(source),
                        'sourceInventoryStable': True, 'fileCount': len(rows),
                        'nationalComplete': False, 'snapshotVerified': False,
                        'publishable': False, 'files': rows}
            raw_snapshot = payload(snapshot)
            digest = hashlib.sha256(raw_snapshot).hexdigest()
            (mirror / 'snapshots' / f'{digest}.json').write_bytes(raw_snapshot)
            (mirror / 'latest.json').write_bytes(payload(
                {'schemaVersion': 1, 'snapshotSha256': digest}))
            (source / 'batch-runs/state.status.json').write_bytes(
                payload({'phase': 'finished'}))
            inventory = self.module['snapshot_inventory'](
                source, mirror, digest, {'a.json': hashlib.sha256(pinned).hexdigest()},
                moved={'batch-runs/state.status.json'})
            self.assertEqual(len(inventory), 3)
            object_name = rows[1]['objectRelativePath']
            (mirror / object_name).write_bytes(b'corrupt')
            with self.assertRaisesRegex(RuntimeError, 'mirror'):
                self.module['snapshot_inventory'](
                    source, mirror, digest,
                    {'a.json': hashlib.sha256(pinned).hexdigest()},
                    moved={'batch-runs/state.status.json'})

    def test_classify_does_not_treat_partial_evidence_as_success(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(self.module['classify'](output), 'not_started')
            self.assertEqual(self.module['verify'](output=output)['phase'],
                             'not_started')
            (output / 'batch-runs').mkdir()
            (output / 'batch-runs/v6-short-id-controller.checkpoint.json').write_text('{}')
            self.assertEqual(self.module['classify'](output), 'blocked')
            (output / 'batch-runs/v6-short-id-controller.status.json').write_text(
                json.dumps({'phase': 'running_detail'}))
            self.assertEqual(self.module['classify'](output), 'in_progress')
            (output / 'batch-runs/v6-short-id-controller.stop').write_text('blocked')
            self.assertEqual(self.module['classify'](output), 'blocked')

    def test_blocked_run_reports_accounted_slot_without_success_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            (output / 'batch-runs').mkdir()
            now = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
            before = payload({'schemaVersion': 1, 'limit': 60,
                              'windowSeconds': 3600,
                              'requestStartedAtUtc': []})
            after = payload({'schemaVersion': 1, 'limit': 60,
                             'windowSeconds': 3600,
                             'requestStartedAtUtc': [now.isoformat()]})
            (output / 'batch-runs/ledger-before.json').write_bytes(before)
            (output / 'batch-runs/ledger-after.json').write_bytes(after)
            state = {'phase': 'blocked', 'runId': 'inc-v6-20261120-0001',
                     'institutionId': '7451', 'error': 'HTTP 429',
                     'startedAtUtc': (now - timedelta(seconds=1)).isoformat(),
                     'endedAtUtc': (now + timedelta(seconds=1)).isoformat(),
                     'ledgerBeforeSha256': hashlib.sha256(before).hexdigest(),
                     'ledgerAfterSha256': hashlib.sha256(after).hexdigest(),
                     'requestsThisRun': 1, 'partialRawSha256': {},
                     'ledgerAuditError': None, 'rawAuditError': None}
            (output / 'batch-runs/v6-short-id-controller.status.json').write_bytes(
                payload(state))
            (output / 'batch-runs/v6-short-id-controller.stop').write_bytes(
                payload(state))
            result = self.module['_blocked'](output)
            self.assertEqual(result['phase'], 'blocked')
            self.assertEqual(result['requestSlots'], 1)
            self.assertFalse(result['publishable'])
            (output / 'batch-runs/ledger-after.json').write_bytes(b'{}')
            self.assertIsNone(self.module['_blocked'](output)['requestSlots'])

    def test_mirror_rejects_drive_relative_escape(self):
        with self.assertRaisesRegex(RuntimeError, 'mirror relative path'):
            self.module['_safe_relative']('C:escape.json')


if __name__ == '__main__':
    unittest.main()
