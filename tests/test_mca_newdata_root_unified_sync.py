"""Offline checks for mirroring sealed root pages and committed unified details."""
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
SYNC = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encoded(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + '\n').encode()


class RootAndUnifiedSyncTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / 'mca-institutions-2026-11-18'
        self.source.mkdir()
        self.target = self.base / 'newdata'

    def write(self, relative, raw):
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return path

    def snapshot(self, sidecar_name):
        sidecar = self.target / sidecar_name
        latest = json.loads((sidecar / 'latest.json').read_bytes())
        raw = (sidecar / 'snapshots' /
               (latest['snapshotSha256'] + '.json')).read_bytes()
        self.assertEqual(sha(raw), latest['snapshotSha256'])
        return json.loads(raw)

    def root_run(self, number, *, phase='finished', recovery=False):
        run_id = f'rootraw-20261120-{number:04d}'
        base = f'mca-institutions-2026-11-18/national-root-page-raw-v1/runs/{run_id}'
        code = f'{number:02d}0000000000'
        key = f'{code}:2'
        page = f'pages/area-{code}/00002.json'
        files = {
            'plan.json': encoded({'runId': run_id, 'selectedPages': [key]}),
            'status.json': encoded({'runId': run_id, 'phase': phase,
                                    'completedPages': [key], 'errorType':
                                    'RuntimeProbeError' if recovery else None}),
            page: encoded({'rawBodyBase64': 'e30=', 'value': number}),
        }
        for relative, raw in files.items():
            self.write(f'{base}/{relative}', raw)
        if recovery:
            receipt = {'kind': 'mca-province-root-runtime-probe-recovery-receipt',
                       'runId': run_id, 'completedPages': [key],
                       'filesSha256': {name: sha(raw)
                                       for name, raw in files.items()}}
            self.write('mca-institutions-2026-11-18/'
                       f'national-root-page-raw-v1/recoveries/{run_id}/receipt.json',
                       encoded(receipt))
        elif phase == 'finished':
            self.write(f'{base}/receipt.json', encoded({
                'kind': 'mca-province-root-raw-run-receipt',
                'runId': run_id,
                'filesSha256': {name: sha(raw) for name, raw in files.items()}}))
        return self.base / base

    def item(self, run_id, identifier, *, sealed=True):
        relative = f'mca-unified-detail-raw-v1/runs/{run_id}/items/{identifier}'
        files = {
            'source.json': encoded({'institutionId': identifier,
                                    'sourceFamilies': [{'lane': 'root'}]}),
            'ledger-before.json': encoded({'used': 1}),
            f'detail-checkpoints/{identifier}/orgBaseDetail.json':
                encoded({'institutionId': identifier, 'name': '原名'}),
            f'detail-checkpoints/{identifier}/yangLaoOrgDetail.json':
                encoded({'institutionId': identifier, 'beds': 0}),
            f'details/{identifier}.json': encoded({'institutionId': identifier,
                                                   'endpoints': ['both']}),
            'ledger-after.json': encoded({'used': 4}),
        }
        if not sealed:
            self.write(f'{relative}/source.json', files['source.json'])
            return
        for name, raw in files.items():
            self.write(f'{relative}/{name}', raw)
        self.write(f'{relative}/receipt.json', encoded({
            'kind': 'mca-detail-item-receipt', 'institutionId': identifier,
            'filesSha256': {name: sha(raw) for name, raw in files.items()}}))

    def unified_run(self):
        run_id = 'unifieddetail-20261120-0001'
        base = f'mca-unified-detail-raw-v1/runs/{run_id}'
        self.write(f'{base}/plan.json', encoded({
            'runId': run_id,
            'selectedItems': [{'institutionId': 'ID-A'},
                              {'institutionId': 'ID-B'}]}))
        self.write(f'{base}/status.json', encoded({
            'runId': run_id, 'phase': 'running', 'completedIds': ['ID-A']}))
        self.item(run_id, 'ID-A')
        self.item(run_id, 'ID-B', sealed=False)
        return self.base / base

    def offline(self, func, *args):
        with patch.object(socket.socket, 'connect',
                          side_effect=AssertionError('network forbidden')):
            return SYNC[func](*args)

    def test_root_pages_include_recovery_and_skip_unsealed_run(self):
        self.root_run(1, phase='blocked', recovery=True)
        self.root_run(2)
        self.root_run(3, phase='running')
        result = self.offline('sync_province_root_pages', self.source, self.target)
        self.assertEqual((result['sealedRuns'], result['observedPages'],
                          result['recoveredRuns'], result['fileCount']),
                         (2, 2, 1, 8))
        snapshot = self.snapshot('province-root-pages')
        self.assertNotIn('rootraw-20261120-0003', json.dumps(snapshot))
        for row in snapshot['files']:
            source = self.source / row['sourceRelativePath']
            target = self.target / 'province-root-pages' / row['objectRelativePath']
            self.assertEqual(source.read_bytes(), target.read_bytes())
            self.assertEqual(sha(source.read_bytes()), row['sha256'])
        verified = self.offline('verify_province_root_pages',
                                self.source, self.target)
        self.assertTrue(verified['verified'])
        self.assertTrue(self.offline('sync_province_root_pages',
                                     self.source, self.target)['unchanged'])

    def test_root_source_corruption_does_not_replace_pointer(self):
        self.root_run(2)
        self.offline('sync_province_root_pages', self.source, self.target)
        pointer = (self.target / 'province-root-pages/latest.json').read_bytes()
        page = next((self.source / 'national-root-page-raw-v1/runs').rglob('00002.json'))
        page.write_bytes(b'corrupted')
        with self.assertRaisesRegex(RuntimeError, 'SHA'):
            self.offline('sync_province_root_pages', self.source, self.target)
        self.assertEqual((self.target / 'province-root-pages/latest.json').read_bytes(),
                         pointer)

    def test_second_approved_recovery_is_mirrored_without_unsealed_runs(self):
        self.root_run(1, phase='blocked', recovery=True)
        self.root_run(10, phase='blocked', recovery=True)
        self.root_run(11, phase='blocked')
        self.root_run(12, phase='running')
        self.root_run(13)
        result = self.offline('sync_province_root_pages', self.source, self.target)
        self.assertEqual((result['sealedRuns'], result['observedPages'],
                          result['recoveredRuns'], result['excludedUnsealedRuns'],
                          result['fileCount']), (3, 3, 2, 2, 12))
        snapshot = self.snapshot('province-root-pages')
        paths = {row['sourceRelativePath'] for row in snapshot['files']}
        for number in (1, 10):
            receipt = ('national-root-page-raw-v1/recoveries/'
                       f'rootraw-20261120-{number:04d}/receipt.json')
            self.assertIn(receipt, paths)
            self.assertNotIn(
                f'national-root-page-raw-v1/runs/rootraw-20261120-{number:04d}/receipt.json',
                paths)
        self.assertFalse(any('rootraw-20261120-0011/' in path or
                             'rootraw-20261120-0012/' in path
                             for path in paths))
        self.assertTrue(self.offline('verify_province_root_pages',
                                     self.source, self.target)['verified'])

    def test_unapproved_recovery_receipt_is_rejected(self):
        self.root_run(2)
        self.offline('sync_province_root_pages', self.source, self.target)
        pointer = (self.target / 'province-root-pages/latest.json').read_bytes()
        self.root_run(11, phase='blocked', recovery=True)
        with self.assertRaisesRegex(RuntimeError, 'not approved'):
            self.offline('sync_province_root_pages', self.source, self.target)
        self.assertEqual((self.target / 'province-root-pages/latest.json').read_bytes(),
                         pointer)

    def test_unified_sync_mirrors_only_completed_item_receipts(self):
        folder = self.unified_run()
        result = self.offline('sync_unified_details', self.source, self.target)
        self.assertEqual((result['committedItems'], result['fileCount'],
                          result['excludedUncommittedItems']), (1, 7, 1))
        snapshot = self.snapshot('unified-detail-collection')
        self.assertNotIn('ID-B', json.dumps(snapshot))
        for row in snapshot['files']:
            source = folder.parent / row['sourceRelativePath']
            target = (self.target / 'unified-detail-collection' /
                      row['objectRelativePath'])
            self.assertEqual(source.read_bytes(), target.read_bytes())
            self.assertEqual(sha(source.read_bytes()), row['sha256'])
        self.assertTrue(self.offline('verify_unified_details',
                                     self.source, self.target)['verified'])
        self.assertTrue(self.offline('sync_unified_details',
                                     self.source, self.target)['unchanged'])

        self.item(folder.name, 'ID-B')
        self.write('mca-unified-detail-raw-v1/runs/' + folder.name + '/status.json',
                   encoded({'runId': folder.name, 'phase': 'running',
                            'completedIds': ['ID-A', 'ID-B']}))
        second = self.offline('sync_unified_details', self.source, self.target)
        self.assertEqual((second['committedItems'], second['fileCount']), (2, 14))

    def test_unified_receipt_corruption_does_not_replace_pointer(self):
        folder = self.unified_run()
        self.offline('sync_unified_details', self.source, self.target)
        pointer = (self.target / 'unified-detail-collection/latest.json').read_bytes()
        (folder / 'items/ID-A/ledger-after.json').write_bytes(b'corrupted')
        with self.assertRaisesRegex(RuntimeError, 'SHA'):
            self.offline('sync_unified_details', self.source, self.target)
        self.assertEqual((self.target / 'unified-detail-collection/latest.json').read_bytes(),
                         pointer)

    def test_watch_runs_both_local_mirrors_and_stop_marker(self):
        self.root_run(2)
        self.unified_run()
        with patch.object(socket.socket, 'connect',
                          side_effect=AssertionError('network forbidden')):
            result = SYNC['watch_national_raw'](
                self.source, self.target, interval_seconds=60,
                max_cycles=1, sleeper=lambda _seconds: self.fail('slept'))
        self.assertEqual(result['phase'], 'cycle_limit_reached')
        self.assertEqual(result['lastCycle']['provinceRootPages']['observedPages'], 1)
        self.assertEqual(result['lastCycle']['unifiedDetails']['committedItems'], 1)
        (self.target / 'mca-national-raw-sync.stop').write_text('stop\n')
        stopped = SYNC['watch_national_raw'](
            self.source, self.target, interval_seconds=60,
            max_cycles=1, sleeper=lambda _seconds: self.fail('slept'))
        self.assertEqual((stopped['phase'], stopped['completedCycles']),
                         ('stopped', 0))

    def test_watch_retries_only_source_advance_race(self):
        self.root_run(2)
        self.unified_run()
        watch = SYNC['watch_national_raw']

        def advance(_source, _target):
            raise RuntimeError('unified detail committed set changed during sync')

        with patch.dict(watch.__globals__, {'sync_unified_details': advance}):
            report = watch(self.source, self.target, interval_seconds=60,
                           max_cycles=1)
        self.assertEqual(report['lastCycle']['unifiedDetails']['phase'],
                         'source_advanced_retry_next_cycle')

        def corrupt(_source, _target):
            raise RuntimeError('unified detail source or object SHA differs')

        with patch.dict(watch.__globals__, {'sync_unified_details': corrupt}):
            with self.assertRaisesRegex(RuntimeError, 'SHA'):
                watch(self.source, self.target, interval_seconds=60,
                      max_cycles=1)


if __name__ == '__main__':
    unittest.main()
