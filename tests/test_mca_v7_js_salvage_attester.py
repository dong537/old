"""V7 offline salvage tests. No test opens the official website."""

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-v6-js-mirror-salvage-v7.py'


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class V7SalvageAttesterTests(unittest.TestCase):
    def setUp(self):
        if SCRIPT.is_file():
            self.module = runpy.run_path(str(SCRIPT),
                                         run_name='v7_salvage_test_import')

    def test_exports_offline_audit_and_one_shot_seal(self):
        self.assertTrue(SCRIPT.is_file(), 'V7 salvage attester missing')
        for name in ('audit', 'verify_snapshot', 'audit_slots', 'seal', 'main'):
            self.assertIn(name, self.module)

    def test_mirror_audit_validates_actual_json_and_js_suffixes(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, mirror = base / 'source', base / 'mirror'
            source.mkdir()
            (source / 'static-js').mkdir()
            files = {'evidence.json': b'{"ok":true}\n',
                     'static-js/chunk.js': b'const ok = true;\n'}
            rows = []
            for name, raw in files.items():
                path = source / name
                path.write_bytes(raw)
                digest = sha(raw)
                object_name = f'objects/{digest[:2]}/{digest}{path.suffix}'
                object_path = mirror / object_name
                object_path.parent.mkdir(parents=True, exist_ok=True)
                object_path.write_bytes(raw)
                rows.append({'sourceRelativePath': name,
                             'objectRelativePath': object_name,
                             'sha256': digest, 'bytes': len(raw)})
            snapshot = {
                'schemaVersion': 1, 'sourceRoot': str(source.resolve()),
                'fileCount': 2, 'sourceInventoryStable': True,
                'rawBodyCounts': {'rawBodiesInvalid': 0},
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'files': rows,
            }
            digest = sha(canonical(snapshot))
            path = mirror / 'snapshots' / f'{digest}.json'
            path.parent.mkdir()
            path.write_bytes(canonical(snapshot))
            (mirror / 'latest.json').write_bytes(canonical({
                'schemaVersion': 1, 'snapshotSha256': digest}))
            result = self.module['verify_snapshot'](
                source, mirror, digest, expected_count=2)
            self.assertEqual(result['fileCount'], 2)
            self.assertEqual(result['inventory']['static-js/chunk.js'],
                             sha(files['static-js/chunk.js']))
            for flag in ('nationalComplete', 'snapshotVerified', 'publishable'):
                bad_flag = {**snapshot, flag: True}
                bad_flag_digest = sha(canonical(bad_flag))
                (mirror / 'snapshots' / f'{bad_flag_digest}.json').write_bytes(
                    canonical(bad_flag))
                (mirror / 'latest.json').write_bytes(canonical({
                    'schemaVersion': 1, 'snapshotSha256': bad_flag_digest}))
                with self.subTest(flag=flag):
                    with self.assertRaisesRegex(RuntimeError, 'envelope'):
                        self.module['verify_snapshot'](
                            source, mirror, bad_flag_digest, expected_count=2)
            rows[1]['objectRelativePath'] = rows[1]['objectRelativePath'][:-3] + '.json'
            bad = {**snapshot, 'files': rows}
            bad_digest = sha(canonical(bad))
            (mirror / 'snapshots' / f'{bad_digest}.json').write_bytes(canonical(bad))
            (mirror / 'latest.json').write_bytes(canonical({
                'schemaVersion': 1, 'snapshotSha256': bad_digest}))
            with self.assertRaisesRegex(RuntimeError, 'object path|suffix'):
                self.module['verify_snapshot'](
                    source, mirror, bad_digest, expected_count=2)
            duplicate = {**snapshot, 'files': [rows[0], dict(rows[0])]}
            duplicate_digest = sha(canonical(duplicate))
            (mirror / 'snapshots' / f'{duplicate_digest}.json').write_bytes(
                canonical(duplicate))
            (mirror / 'latest.json').write_bytes(canonical({
                'schemaVersion': 1, 'snapshotSha256': duplicate_digest}))
            with self.assertRaisesRegex(RuntimeError, 'duplicate'):
                self.module['verify_snapshot'](
                    source, mirror, duplicate_digest, expected_count=2)
            (mirror / 'latest.json').write_bytes(canonical({
                'schemaVersion': 1, 'snapshotSha256': digest}))
            (mirror / rows[0]['objectRelativePath']).write_bytes(b'corrupt')
            with self.assertRaisesRegex(RuntimeError, 'SHA or length'):
                self.module['verify_snapshot'](
                    source, mirror, digest, expected_count=2)

    def test_snapshot_rejects_root_symlinks_before_resolving_them(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, mirror = base / 'source', base / 'mirror'
            source.mkdir()
            mirror.mkdir()
            try:
                os.symlink(source, base / 'source-link', target_is_directory=True)
                os.symlink(mirror, base / 'mirror-link', target_is_directory=True)
            except OSError as error:
                self.skipTest(f'directory symlinks unavailable: {error.winerror}')
            snapshot = {
                'schemaVersion': 1, 'sourceRoot': str(source.resolve()),
                'fileCount': 0, 'sourceInventoryStable': True,
                'rawBodyCounts': {'rawBodiesInvalid': 0},
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'files': [],
            }
            digest = sha(canonical(snapshot))
            (mirror / 'snapshots').mkdir()
            (mirror / 'snapshots' / f'{digest}.json').write_bytes(canonical(snapshot))
            (mirror / 'latest.json').write_bytes(canonical({
                'schemaVersion': 1, 'snapshotSha256': digest}))
            for source_arg, mirror_arg in ((base / 'source-link', mirror),
                                           (source, base / 'mirror-link')):
                with self.subTest(source=source_arg, mirror=mirror_arg):
                    with self.assertRaisesRegex(RuntimeError, 'symlink'):
                        self.module['verify_snapshot'](
                            source_arg, mirror_arg, digest, expected_count=0)

    def test_ledger_audit_accepts_pruning_then_exactly_three_new_slots(self):
        now = datetime.now(timezone.utc)
        before = [(now - timedelta(hours=2, minutes=x)).isoformat()
                  for x in range(19)]
        before.sort()
        after = [(now + timedelta(seconds=x)).isoformat()
                 for x in (1, 62, 123)]
        child = {'startedAtUtc': (now - timedelta(seconds=1)).isoformat(),
                 'endedAtUtc': (now + timedelta(seconds=125)).isoformat(),
                 'requestsThisRun': 3}
        self.assertEqual(self.module['audit_slots'](
            {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
             'requestStartedAtUtc': before},
            {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
             'requestStartedAtUtc': after}, child), 3)
        with self.assertRaisesRegex(RuntimeError, 'three|slot'):
            self.module['audit_slots'](
                {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                 'requestStartedAtUtc': before},
                {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                 'requestStartedAtUtc': after[:2]}, child)

    def test_ledger_rejects_short_intervals_and_pruning_unexpired_slots(self):
        now = datetime.now(timezone.utc)
        def ledger(times):
            return {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                    'requestStartedAtUtc': [time.isoformat() for time in times]}
        child = {'startedAtUtc': now.isoformat(),
                 'endedAtUtc': (now + timedelta(minutes=5)).isoformat(),
                 'requestsThisRun': 3}
        with self.assertRaisesRegex(RuntimeError, 'interval|slot'):
            self.module['audit_slots'](
                ledger([]), ledger([now + timedelta(seconds=x)
                                    for x in (1, 2, 3)]), child)
        with self.assertRaisesRegex(RuntimeError, 'pruning|slot'):
            self.module['audit_slots'](
                ledger([now - timedelta(minutes=20)]),
                ledger([now + timedelta(seconds=x)
                        for x in (1, 62, 123)]), child)

    def endpoint(self, name='orgBaseDetail', identifier='7451'):
        response = {'code': 0, 'data': {'axbe0001': identifier}}
        raw = canonical(response)
        return {'httpStatus': 200,
                'request': {'method': 'POST', 'params': {'axbe0001': '7451'},
                            'url': 'https://yanglao.mca.gov.cn/ylxxptapi/ylfwpt/ylfw/' + name},
                'rawBodyBase64': base64.b64encode(raw).decode(),
                'responseSha256': sha(raw), 'response': response,
                'requestedAtUtc': '2026-11-20T04:32:54+00:00',
                'fetchedAtUtc': '2026-11-20T04:32:55+00:00'}

    def test_endpoint_rejects_explicit_null_numeric_and_mismatched_id(self):
        for name in ('orgBaseDetail', 'yangLaoOrgDetail'):
            for identifier in (None, 7451, '07451'):
                with self.subTest(name=name, identifier=identifier):
                    with self.assertRaisesRegex(RuntimeError, 'opaque ID'):
                        self.module['checked_endpoint'](
                            name, '7451', self.endpoint(name, identifier=identifier))

    def test_base_requires_id_while_supplement_allows_only_absent_id(self):
        for name in ('orgBaseDetail', 'yangLaoOrgDetail'):
            endpoint = self.endpoint(name)
            endpoint['response']['data'].pop('axbe0001')
            raw = canonical(endpoint['response'])
            endpoint['rawBodyBase64'] = base64.b64encode(raw).decode()
            endpoint['responseSha256'] = sha(raw)
            if name == 'orgBaseDetail':
                with self.assertRaisesRegex(RuntimeError, 'opaque ID'):
                    self.module['checked_endpoint'](name, '7451', endpoint)
            else:
                self.module['checked_endpoint'](name, '7451', endpoint)

    def test_endpoint_rejects_wrong_origin_and_tampered_raw_body(self):
        endpoint = self.endpoint()
        endpoint['request']['url'] = 'https://example.invalid/orgBaseDetail'
        with self.assertRaisesRegex(RuntimeError, 'provenance'):
            self.module['checked_endpoint']('orgBaseDetail', '7451', endpoint)
        endpoint = self.endpoint()
        endpoint['responseSha256'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'raw detail'):
            self.module['checked_endpoint']('orgBaseDetail', '7451', endpoint)

    def test_seal_success_and_prewrite_or_midwrite_drift_fail_closed(self):
        proof = {
            'sourceMirrorSnapshotSha256': 'a' * 64,
            'detailMirrorSnapshotSha256': 'b' * 64,
            'sourceMirrorObjectCount': 1275, 'detailMirrorObjectCount': 11,
            'requestSlots': 3, 'httpRequestsThisV7': 0,
            'privateDetailComplete': True, 'nationalComplete': False,
            'snapshotVerified': False, 'publishable': False,
        }
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / 'success'
            receipt = self.module['seal'](proof, destination, refresh=lambda: proof)
            attestation_raw = (destination / 'attestation.json').read_bytes()
            self.assertEqual(receipt['attestationSha256'], sha(attestation_raw))
            self.assertEqual(json.loads((destination / 'receipt.json').read_bytes()), receipt)
            self.assertFalse(receipt['publishable'])
            self.assertEqual(receipt['httpRequestsThisV7'], 0)
            destination = Path(folder) / 'prewrite'
            with self.assertRaisesRegex(RuntimeError, 'before offline seal'):
                self.module['seal'](proof, destination, refresh=lambda: {})
            self.assertFalse(destination.exists())
            destination = Path(folder) / 'midwrite'
            results = iter([proof, {}])
            with self.assertRaisesRegex(RuntimeError, 'before receipt'):
                self.module['seal'](proof, destination, refresh=lambda: next(results))
            self.assertTrue((destination / 'attestation.json').is_file())
            self.assertFalse((destination / 'receipt.json').exists())

    def test_half_written_seal_is_never_accepted_or_retried(self):
        proof = {
            'schemaVersion': 1,
            'kind': 'mca-v7-v6-js-mirror-salvage-attestation',
            'sourceMirrorSnapshotSha256': 'a' * 64,
            'detailMirrorSnapshotSha256': 'b' * 64,
            'sourceMirrorObjectCount': 1275,
            'detailMirrorObjectCount': 11,
            'institutionId': '7451', 'requestSlots': 3,
            'httpRequestsThisV7': 0, 'privateDetailComplete': True,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder)
            original = self.module['seal'].__globals__['write_exclusive']
            def fail_receipt(path, value):
                if path.name == 'receipt.json':
                    raise OSError('receipt disk error')
                return original(path, value)
            self.module['seal'].__globals__['write_exclusive'] = fail_receipt
            with self.assertRaisesRegex(OSError, 'receipt disk error'):
                self.module['seal'](proof, destination, refresh=lambda: proof)
            self.assertTrue((destination / 'attestation.json').exists())
            self.assertFalse((destination / 'receipt.json').exists())
            self.module['seal'].__globals__['write_exclusive'] = original
            with self.assertRaisesRegex((FileExistsError, RuntimeError),
                                        'already|exists|partial'):
                self.module['seal'](proof, destination, refresh=lambda: proof)

    def test_real_v6_failure_audit_is_read_only(self):
        self.assertTrue(SCRIPT.is_file())
        output = PROJECT / 'data/private/mca-v6-short-id-recovery-20261120'
        paths = [output / 'batch-runs/v6-short-id-controller.status.json',
                 output / 'batch-runs/v6-short-id-controller.stop',
                 output / 'batch-runs/ledger-before.json',
                 output / 'batch-runs/ledger-after.json']
        before = [sha(path.read_bytes()) for path in paths]
        proof = self.module['audit']()
        self.assertEqual(proof['requestSlots'], 3)
        self.assertEqual(proof['institutionId'], '7451')
        self.assertTrue(proof['privateDetailComplete'])
        self.assertFalse(proof['publishable'])
        self.assertEqual([sha(path.read_bytes()) for path in paths], before)

    def test_live_ledger_may_roll_without_rewriting_frozen_v6_slot_evidence(self):
        live_path = self.module['ROOT'] / 'hourly-request-budget.json'
        original_read = Path.read_bytes
        observed = canonical({'schemaVersion': 1, 'windowSeconds': 3600,
                              'limit': 60, 'requestStartedAtUtc': []})
        def read_with_later_live_ledger(path):
            return observed if path == live_path else original_read(path)
        with patch.object(Path, 'read_bytes', new=read_with_later_live_ledger):
            proof = self.module['audit']()
        self.assertEqual(proof['observedLiveLedgerSha256'], sha(observed))
        self.assertEqual(proof['ledgerBeforeSha256'], self.module['PINS']['ledgerBefore'])
        self.assertEqual(proof['ledgerAfterSha256'], self.module['PINS']['ledgerAfter'])
        self.assertNotEqual(proof['ledgerAfterSha256'], sha(observed))


if __name__ == '__main__':
    unittest.main()
