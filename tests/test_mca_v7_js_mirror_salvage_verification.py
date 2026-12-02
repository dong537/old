"""Offline behavior checks for independent V7 private evidence verification."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] / 'scripts' /
          'verify-mca-v7-js-mirror-salvage.py')


class VerificationTests(unittest.TestCase):
    def test_read_only_verifier_exists(self):
        self.assertTrue(SCRIPT.is_file())

    def module(self):
        return runpy.run_path(str(SCRIPT), run_name='test_v7_independent_verify')

    def test_partial_v7_files_never_imply_private_complete(self):
        m = self.module()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(m['verify'](output=root)['phase'], 'not_started')
            (root / 'attestation.json').write_text('{}')
            result = m['verify'](output=root)
            self.assertEqual(result['phase'], 'blocked')
            self.assertFalse(result['privateDetailComplete'])

    def test_ledger_requires_three_spaced_slots_and_real_expiry(self):
        m = self.module()
        now = datetime(2026, 11, 20, 8, 0, tzinfo=timezone.utc)
        old = [now - timedelta(minutes=90), now - timedelta(minutes=89)]
        new = [now + timedelta(seconds=n) for n in (0, 65, 130)]
        def raw(values):
            return json.dumps({'schemaVersion': 1, 'limit': 60,
                               'windowSeconds': 3600,
                               'requestStartedAtUtc': [x.isoformat() for x in values]}).encode()
        child = {'requestsThisRun': 3,
                 'startedAtUtc': (now - timedelta(seconds=1)).isoformat(),
                 'endedAtUtc': (new[-1] + timedelta(seconds=1)).isoformat()}
        self.assertEqual(m['audit_slots'](raw(old), raw(new), child), 3)
        for bad in (new[:2], [now, now + timedelta(seconds=1), new[-1]]):
            with self.assertRaises(RuntimeError):
                m['audit_slots'](raw(old), raw(bad), child)
        with self.assertRaisesRegex(RuntimeError, 'expired'):
            m['audit_slots'](raw([now - timedelta(seconds=120)]), raw(new), child)

    def test_endpoint_requires_nonempty_same_string_id_and_raw_body(self):
        m = self.module()
        body = json.dumps({'code': 0, 'data': {'axbe0001': '7451'}}).encode()
        wrapper = {'request': {'method': 'POST',
                               'url': m['API_BASE'] + 'orgBaseDetail',
                               'params': {'axbe0001': '7451'}},
                   'httpStatus': 200, 'response': json.loads(body),
                   'rawBodyBase64': base64.b64encode(body).decode(),
                   'responseSha256': hashlib.sha256(body).hexdigest(),
                   'requestedAtUtc': '2026-11-20T08:00:00+00:00',
                   'fetchedAtUtc': '2026-11-20T08:00:01+00:00'}
        m['audit_endpoint']('orgBaseDetail', wrapper)
        for identifier in (None, 7451, '7452'):
            modified = json.loads(json.dumps(wrapper))
            modified['response']['data']['axbe0001'] = identifier
            with self.assertRaises(RuntimeError):
                m['audit_endpoint']('orgBaseDetail', modified)

    def test_supplement_allows_absent_id_but_rejects_null_number_or_other_id(self):
        m = self.module()
        def wrapper(data):
            response = {'code': 0, 'data': data}
            body = json.dumps(response).encode()
            return {'request': {'method': 'POST',
                                'url': m['API_BASE'] + 'yangLaoOrgDetail',
                                'params': {'axbe0001': '7451'}},
                    'httpStatus': 200, 'response': response,
                    'rawBodyBase64': base64.b64encode(body).decode(),
                    'responseSha256': hashlib.sha256(body).hexdigest(),
                    'requestedAtUtc': '2026-11-20T08:00:00+00:00',
                    'fetchedAtUtc': '2026-11-20T08:00:01+00:00'}
        m['audit_endpoint']('yangLaoOrgDetail', wrapper({'ahae0019': 100}))
        for value in (None, 7451, '7452'):
            with self.assertRaises(RuntimeError):
                m['audit_endpoint']('yangLaoOrgDetail', wrapper({'axbe0001': value}))

    def test_mirror_handles_js_and_detects_mutated_unrequired_object(self):
        m = self.module()
        canonical = m['canonical']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, mirror = root / 'source', root / 'mirror'
            source.mkdir()
            (mirror / 'snapshots').mkdir(parents=True)
            files = []
            for name, raw in [('a.json', b'{}'), ('static-js/a.js', b'const a=1;')]:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                digest = hashlib.sha256(raw).hexdigest()
                object_name = f'objects/{digest[:2]}/{digest}{path.suffix}'
                obj = mirror / object_name
                obj.parent.mkdir(parents=True, exist_ok=True)
                obj.write_bytes(raw)
                files.append({'sourceRelativePath': name,
                              'objectRelativePath': object_name,
                              'sha256': digest, 'bytes': len(raw)})
            def snapshot(rows):
                raw = canonical({'schemaVersion': 1, 'sourceRoot': str(source),
                                 'sourceInventoryStable': True,
                                 'nationalComplete': False, 'snapshotVerified': False,
                                 'publishable': False, 'fileCount': len(rows),
                                 'files': rows})
                digest = hashlib.sha256(raw).hexdigest()
                (mirror / 'snapshots' / f'{digest}.json').write_bytes(raw)
                (mirror / 'latest.json').write_bytes(canonical(
                    {'schemaVersion': 1, 'snapshotSha256': digest}))
                return digest
            digest = snapshot(files)
            inventory = m['audit_mirror'](source, mirror, digest)
            self.assertEqual(set(inventory), {'a.json', 'static-js/a.js'})
            (mirror / files[1]['objectRelativePath']).write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError, 'object'):
                m['audit_mirror'](source, mirror, digest)
            (mirror / files[1]['objectRelativePath']).write_bytes(b'const a=1;')
            duplicate_digest = snapshot(files + [files[0]])
            with self.assertRaisesRegex(RuntimeError, 'duplicate'):
                m['audit_mirror'](source, mirror, duplicate_digest)

    def test_paths_reject_escape_and_drive_relative(self):
        m = self.module()
        for name in ('../a.json', '/a.json', 'C:escape.json', 'a\\b.json'):
            with self.assertRaises(RuntimeError):
                m['relative_path'](name)

    def test_commit_checks_receipt_and_both_private_complete_claims(self):
        m = self.module()
        expected = {'institutionId': '7451', 'requestSlots': 3,
                    'sourceMirrorSnapshotSha256': 'a' * 64,
                    'detailMirrorSnapshotSha256': 'b' * 64,
                    'sourceMirrorObjectCount': 1275, 'detailMirrorObjectCount': 11,
                    'httpRequestsThisV7': 0, 'privateDetailComplete': True,
                    'nationalComplete': False, 'snapshotVerified': False,
                    'publishable': False}
        attestation = {**expected, 'schemaVersion': 1,
                       'kind': 'mca-v7-v6-js-mirror-salvage-attestation',
                       'attestedAtUtc': '2026-11-20T08:00:00+00:00'}
        raw = m['canonical'](attestation)
        receipt = {**expected, 'schemaVersion': 1,
                   'kind': 'mca-v7-v6-js-mirror-salvage-receipt',
                   'attestationSha256': hashlib.sha256(raw).hexdigest(),
                   'recordedAtUtc': '2026-11-20T08:00:01+00:00'}
        m['audit_commit'](raw, attestation, receipt, expected)
        for change in ({'privateDetailComplete': False}, {'publishable': True},
                       {'publishable': 0}, {'privateDetailComplete': 1},
                       {'sourceMirrorObjectCount': 1274}, {'attestationSha256': '0' * 64}):
            with self.assertRaises(RuntimeError):
                m['audit_commit'](raw, attestation, {**receipt, **change}, expected)
        changed = {**attestation, 'privateDetailComplete': False}
        with self.assertRaises(RuntimeError):
            m['audit_commit'](m['canonical'](changed), changed, receipt, expected)


if __name__ == '__main__':
    unittest.main()
