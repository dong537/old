"""Offline behavior tests for the current observed-catalog detail gap queue."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/build-mca-observed-detail-gap-queue.py'
M = runpy.run_path(str(SCRIPT), run_name='gap_queue_test')


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(M['canonical'](value))


def fixture(root):
    catalog, mirror, output = root / 'catalog', root / 'mirror', root / 'output'
    missing_id, detailed_id = '00123', 'ABC_123'
    records = [{'axbe0001': missing_id, 'axbe0003': '缺详情机构'},
               {'axbe0001': detailed_id, 'axbe0003': '有详情机构'}]
    wrapper = {'httpStatus': 200, 'responseSha256': 'b' * 64,
               'fetchedAtUtc': '2026-11-20T10:00:00+00:00',
               'response': {'code': 0, 'data': {'records': records}}}
    raw_object = M['canonical'](wrapper)
    sha = hashlib.sha256(raw_object).hexdigest()
    source_path = 'national-area-first-pages-20261119/area-110000000000/pages/00001.json'
    entry = {'category': 'institutionListPage', 'sourceRelativePath': source_path,
             'sha256': sha, 'bytes': len(raw_object),
             'objectRelativePath': f'objects/{sha[:2]}/{sha}.json'}
    object_path = mirror / entry['objectRelativePath']
    object_path.parent.mkdir(parents=True)
    object_path.write_bytes(raw_object)
    inputs = []
    for lane in M['LANES']:
        files = [entry] if lane == 'base' else []
        receipt = {'schemaVersion': 1, 'publishable': False,
                   'fileCount': len(files), 'files': files}
        receipt_raw = M['canonical'](receipt)
        receipt_sha = hashlib.sha256(receipt_raw).hexdigest()
        lane_root = mirror if lane == 'base' else mirror / lane
        path = lane_root / 'snapshots' / f'{receipt_sha}.json'
        path.parent.mkdir(parents=True)
        path.write_bytes(receipt_raw)
        inputs.append({'lane': lane, 'sha256': receipt_sha})
    fingerprint = hashlib.sha256(M['canonical']({'transformVersion': 4,
        'sources': inputs})).hexdigest()
    snapshot_id = 'observed-' + fingerprint[:24]
    folder = catalog / 'snapshots' / snapshot_id
    rows = []
    for number, identifier in enumerate((missing_id, detailed_id), 1):
        source = {'mirror': 'base', 'sourceRelativePath': source_path,
                  'fileSha256': sha, 'responseSha256': 'b' * 64,
                  'fetchedAtUtc': wrapper['fetchedAtUtc'], 'rowNumber': number}
        lists = [{'source': source, 'sourceFields': records[number - 1]}]
        details = [{}] if identifier == detailed_id else []
        detail_path = 'details/' + hashlib.sha256(identifier.encode()).hexdigest() + '.json'
        write_json(folder / detail_path,
                   {'mcaId': identifier, 'publishable': False,
                    'listObservations': lists, 'detailObservations': details})
        rows.append({'mcaId': identifier, 'name': records[number - 1]['axbe0003'],
                     'regionPath': '北京市/东城区', 'detailPath': detail_path,
                     'listObservationCount': 1,
                     'detailObservationCount': len(details), 'hasDetail': bool(details)})
    write_json(folder / 'index.json', {'schemaVersion': 1, 'snapshotId': snapshot_id,
                                     'publishable': False, 'records': rows})
    write_json(folder / 'manifest.json', {'schemaVersion': 1, 'snapshotId': snapshot_id,
        'recordCount': 2, 'withDetailCount': 1, 'listObservationCount': 2,
        'detailObservationCount': 1, 'sourceSnapshots': inputs, **M['FLAGS']})
    write_json(catalog / 'current.json', {'schemaVersion': 1, 'snapshotId': snapshot_id})
    return catalog, mirror, output, folder, object_path, snapshot_id


class ObservedDetailGapQueueTests(unittest.TestCase):
    def test_freezes_only_missing_id_with_source_and_immutable_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog, mirror, output, _, _, _ = fixture(Path(temp))
            queue = M['materialize'](catalog, mirror)
            self.assertEqual((queue['observedIdCount'], queue['alreadyDetailedIdCount'],
                              queue['pendingIdCount'], queue['verifiedListSourcePageCount']),
                             (2, 1, 1, 1))
            self.assertEqual(queue['items'][0]['institutionId'], '00123')
            self.assertEqual(queue['items'][0]['listObservations'][0]['source']['rowNumber'], 1)
            saved = M['build_snapshot']('gapqueue-20261121-0001', output, catalog, mirror)
            self.assertEqual(saved['pendingIdCount'], 1)
            self.assertEqual(M['verify_snapshot']('gapqueue-20261121-0001', output), queue)
            with self.assertRaisesRegex(ValueError, 'already exists'):
                M['build_snapshot']('gapqueue-20261121-0001', output, catalog, mirror)
            path = output / 'snapshots/gapqueue-20261121-0001/queue.json'
            path.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'queue items missing'):
                M['verify_snapshot']('gapqueue-20261121-0001', output)

    def test_rejects_corrupted_original_list_object(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog, mirror, _, _, object_path, _ = fixture(Path(temp))
            object_path.write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'source SHA/size differs'):
                M['materialize'](catalog, mirror)

    def test_rejects_duplicate_catalog_id(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog, mirror, _, folder, _, _ = fixture(Path(temp))
            path = folder / 'index.json'
            index = json.loads(path.read_text(encoding='utf-8'))
            index['records'].append(index['records'][0])
            write_json(path, index)
            manifest_path = folder / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest['recordCount'] = 3
            write_json(manifest_path, manifest)
            with self.assertRaisesRegex(ValueError, 'duplicate catalog ID'):
                M['materialize'](catalog, mirror)

    def test_rejects_pointer_to_wrong_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog, mirror, _, _, _, _ = fixture(Path(temp))
            write_json(catalog / 'current.json',
                       {'schemaVersion': 1, 'snapshotId': 'observed-' + '0' * 24})
            with self.assertRaisesRegex(ValueError, 'catalog snapshot missing'):
                M['materialize'](catalog, mirror)


if __name__ == '__main__':
    unittest.main()
