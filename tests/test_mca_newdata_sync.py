"""Offline behavioral tests for immutable MCA newdata synchronization."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))


class McaNewdataSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / 'source'
        self.target = self.root / 'newdata'
        self.source.mkdir()
        self.sync = MODULE['sync']

    def write(self, relative, data):
        path = self.source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def wrapper(self, data):
        raw = json.dumps({'data': data}, ensure_ascii=False).encode('utf-8')
        return {'response': json.loads(raw),
                'responseSha256': hashlib.sha256(raw).hexdigest(),
                'rawBodyBase64': base64.b64encode(raw).decode('ascii')}

    def snapshot(self):
        pointer = json.loads((self.target / 'latest.json').read_bytes())
        path = self.target / 'snapshots' / (pointer['snapshotSha256'] + '.json')
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), pointer['snapshotSha256'])
        return json.loads(raw)

    def test_first_sync_preserves_exact_bytes_categories_and_http_evidence(self):
        wrapped = self.wrapper([{'id': 'PRIVATE001', 'empty': None, 'count': 0}])
        list_bytes = ('\ufeff' + json.dumps(wrapped, ensure_ascii=False, indent=2)
                      + '\r\n').encode('utf-8')
        original = {
            'run/pages/page-0001.json': list_bytes,
            'run/details/PRIVATE001.json': json.dumps({'endpoints': {
                'orgBaseDetail': self.wrapper({'count': 0}),
                'yangLaoOrgDetail': self.wrapper({'care': []})}}).encode(),
            'run/detail-checkpoints/PRIVATE002.json': json.dumps(
                self.wrapper({'id': 'PRIVATE002'})).encode(),
            'run/responses/areas.json': json.dumps(self.wrapper([])).encode(),
            'static-js/app.js': b'/* official saved script */\r\nconst a = 1;\r\n',
            'run/manifest.json': b'{"nationalComplete": false}\n',
        }
        for relative, data in original.items():
            self.write(relative, data)
        self.write('ignored.log', b'not a selected evidence format')

        report = self.sync(self.source, self.target)
        snapshot = self.snapshot()
        self.assertEqual(report['fileCount'], 6)
        self.assertEqual(report['newObjects'], 6)
        self.assertEqual(snapshot['rawBodyCounts'], {
            'endpointCount': 5, 'rawBodiesVerified': 5,
            'rawBodiesMissing': 0, 'rawBodiesInvalid': 0})
        self.assertEqual(snapshot['countsByCategory'], {
            'institutionListPage': 1, 'institutionDetailPair': 1,
            'detailEndpointCheckpoint': 1, 'areaTreeResponse': 1,
            'officialSiteScript': 1, 'sourceManifest': 1})
        self.assertFalse(snapshot['publishable'])
        self.assertFalse(snapshot['nationalComplete'])
        for row in snapshot['files']:
            expected = original[row['sourceRelativePath']]
            self.assertEqual((self.target / row['objectRelativePath']).read_bytes(), expected)
            self.assertEqual((self.source / row['sourceRelativePath']).read_bytes(), expected)
            self.assertEqual(row['sha256'], hashlib.sha256(expected).hexdigest())

    def test_second_sync_is_a_noop_and_returns_existing_snapshot_sha(self):
        self.write('manifest.json', b'{}')
        first = self.sync(self.source, self.target)
        pointer_bytes = (self.target / 'latest.json').read_bytes()
        second = self.sync(self.source, self.target)
        self.assertTrue(second['unchanged'])
        self.assertEqual(second['snapshotSha256'], first['snapshotSha256'])
        self.assertEqual(second['newObjects'], 0)
        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer_bytes)
        self.assertEqual(len(list((self.target / 'snapshots').glob('*.json'))), 1)

    def test_changed_source_retains_old_objects_and_snapshots(self):
        path = self.write('pages/page.json', b'{"version": 1}')
        first = self.sync(self.source, self.target)
        old = self.snapshot()['files'][0]
        path.write_bytes(b'{"version": 2}')
        second = self.sync(self.source, self.target)
        self.assertNotEqual(first['snapshotSha256'], second['snapshotSha256'])
        self.assertEqual(second['changedSourcePaths'], 1)
        self.assertEqual(second['newObjects'], 1)
        self.assertEqual((self.target / old['objectRelativePath']).read_bytes(),
                         b'{"version": 1}')
        self.assertEqual(len(list((self.target / 'snapshots').glob('*.json'))), 2)

    def test_corrupted_existing_object_is_rejected_without_replacing_pointer(self):
        self.write('manifest.json', b'{}')
        self.sync(self.source, self.target)
        pointer_bytes = (self.target / 'latest.json').read_bytes()
        row = self.snapshot()['files'][0]
        (self.target / row['objectRelativePath']).write_bytes(b'CORRUPTED')
        with self.assertRaisesRegex(RuntimeError, 'corruption'):
            self.sync(self.source, self.target)
        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer_bytes)

    def test_invalid_new_json_does_not_replace_latest_pointer(self):
        self.write('manifest.json', b'{}')
        self.sync(self.source, self.target)
        pointer_bytes = (self.target / 'latest.json').read_bytes()
        self.write('pages/broken.json', b'{invalid')
        with self.assertRaises(json.JSONDecodeError):
            self.sync(self.source, self.target)
        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer_bytes)

    def test_uppercase_json_is_validated_like_lowercase_json(self):
        self.write('INVALID.JSON', b'{invalid')
        with self.assertRaises(json.JSONDecodeError):
            self.sync(self.source, self.target)
        self.assertFalse((self.target / 'latest.json').exists())

    def test_file_changed_during_read_is_rejected(self):
        path = self.write('manifest.json', b'{}')
        original_read = Path.read_bytes

        def changing_read(current):
            data = original_read(current)
            current.write_bytes(data + b' ')
            return data

        with patch.object(Path, 'read_bytes', changing_read):
            with self.assertRaisesRegex(RuntimeError, 'changed during'):
                MODULE['stable_read'](path)

    def test_file_added_mid_sync_retains_latest_and_installed_objects(self):
        path = self.write('manifest.json', b'{"version": 1}')
        self.sync(self.source, self.target)
        pointer_bytes = (self.target / 'latest.json').read_bytes()
        old_row = self.snapshot()['files'][0]
        updated = b'{"version": 2}'
        path.write_bytes(updated)
        original_inventory = self.sync.__globals__['inventory']
        calls = 0

        def changing_inventory(root):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.write('pages/added.json', b'{}')
            return original_inventory(root)

        with patch.dict(self.sync.__globals__, {'inventory': changing_inventory}):
            with self.assertRaisesRegex(RuntimeError, 'inventory changed'):
                self.sync(self.source, self.target)

        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer_bytes)
        self.assertEqual(len(list((self.target / 'snapshots').glob('*.json'))), 1)
        self.assertEqual((self.target / old_row['objectRelativePath']).read_bytes(),
                         b'{"version": 1}')
        new_sha = hashlib.sha256(updated).hexdigest()
        self.assertEqual((self.target / 'objects' / new_sha[:2] /
                          (new_sha + '.json')).read_bytes(), updated)

    def test_file_deleted_mid_sync_retains_latest_and_installed_objects(self):
        path = self.write('manifest.json', b'{"version": 1}')
        self.sync(self.source, self.target)
        pointer_bytes = (self.target / 'latest.json').read_bytes()
        updated = b'{"version": 2}'
        path.write_bytes(updated)
        original_inventory = self.sync.__globals__['inventory']
        calls = 0

        def changing_inventory(root):
            nonlocal calls
            calls += 1
            if calls == 2:
                path.unlink()
            return original_inventory(root)

        with patch.dict(self.sync.__globals__, {'inventory': changing_inventory}):
            with self.assertRaisesRegex(RuntimeError, 'inventory changed'):
                self.sync(self.source, self.target)

        self.assertEqual((self.target / 'latest.json').read_bytes(), pointer_bytes)
        self.assertEqual(len(list((self.target / 'snapshots').glob('*.json'))), 1)
        new_sha = hashlib.sha256(updated).hexdigest()
        self.assertEqual((self.target / 'objects' / new_sha[:2] /
                          (new_sha + '.json')).read_bytes(), updated)

    def test_symbolic_source_file_is_rejected(self):
        actual = self.root / 'outside.json'
        actual.write_bytes(b'{}')
        link = self.source / 'linked.json'
        try:
            link.symlink_to(actual)
        except (OSError, NotImplementedError) as error:
            self.skipTest('This Windows account cannot create symlinks: ' + str(error))
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.sync(self.source, self.target)

    def test_symbolic_source_root_is_rejected_before_resolving(self):
        self.write('manifest.json', b'{}')
        link = self.root / 'source-link'
        try:
            link.symlink_to(self.source, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest('This Windows account cannot create symlinks: ' + str(error))
        with self.assertRaisesRegex(ValueError, 'unsafe'):
            self.sync(link, self.target)


if __name__ == '__main__':
    unittest.main()
