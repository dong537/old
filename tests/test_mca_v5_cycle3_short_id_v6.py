"""Offline tests for the frozen V5 cycle-3 short-ID incident proof."""

from __future__ import annotations

import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-v5-cycle3-short-id-v6.py'
SHORT_IDS = ('7451', '7417', '7555', '13651', '7177',
             '7269', '7121', '8905', '14294')


def incident_fixture(module):
    raw, sha = module['canonical'], module['sha']
    codes = ([f'{index:012d}' for index in range(206)]
             + list(module['NEW_CODES'])
             + [f'{100000000000 + index:012d}' for index in range(3073)])
    started = datetime(2026, 11, 20, 3, 13, tzinfo=timezone.utc)
    first = {'runId': module['FIRST_RUN'], 'phase': 'finished',
             'exitCode': 1, 'error': None, 'rateLimited': False,
             'sourceSeedSha256': 'f' * 64, 'seedCount': 3289,
             'reusedCache': 206, 'attemptedAreas': 10, 'newlySaved': 10,
             'pendingAreas': 3073, 'lastAreaCode': codes[215],
             'requestsThisRun': 11, 'requestBudgetReached': False,
             'startedAtUtc': (started + timedelta(seconds=1)).isoformat(),
             'endedAtUtc': (started + timedelta(minutes=13)).isoformat(),
             'publishable': False}
    blocked = {'schemaVersion': 1, 'kind': 'mca-v5-continuation',
               'phase': 'blocked', 'stage': 'first-page-controller',
               'completedCycles': 2, 'checkpointSha256': 'a' * 64,
               'activeFirstPageRunId': module['FIRST_RUN'],
               'activeDetailRunId': module['DETAIL_RUN'],
               'savedPageCount': 206, 'completedDetailCount': 60,
               'cumulativeRequestSlots': 107,
               'firstStatusSha256': None, 'ledgerAfterFirstSha256': None,
               'error': 'ValueError: 370200000000: unsafe or unsupported institution ID',
               'startedAtUtc': started.isoformat(),
               'endedAtUtc': (started + timedelta(minutes=13, seconds=1)).isoformat(),
               'nationalComplete': False, 'snapshotVerified': False,
               'publishable': False}
    stop = {'kind': 'mca-v5-continuation', 'phase': 'blocked',
            'reasonCode': 'controller_once_failed', 'error': blocked['error'],
            'recordedAtUtc': (started + timedelta(minutes=13, seconds=2)).isoformat(),
            'publishable': False}
    run = {'kind': 'mca-v5-scheduler-run', 'phase': 'blocked', 'cycle': 3,
           'reasonCode': 'controller_once_failed', 'stopErrorType': 'GateError',
           'startedAtUtc': (started - timedelta(minutes=1)).isoformat(),
           'endedAtUtc': (started + timedelta(minutes=13, seconds=3)).isoformat(),
           'publishable': False}
    first_raw, blocked_raw, stop_raw, run_raw = map(raw, (first, blocked, stop, run))
    first_manifest_old = raw({'completedAreaCount': 206})
    first_manifest = raw({'completedAreaCount': 216,
                          'pendingAreaCount': 3073, 'publishable': False})
    detail_manifest = raw({'completedAreaCount': 206,
                           'completedDetailCount': 60,
                           'sourceFirstPageManifestSha256': sha(first_manifest_old),
                           'publishable': False})
    before_slots = [(started - timedelta(minutes=20 - minute)).isoformat()
                    for minute in range(8)]
    new_slots = [(started + timedelta(minutes=minute, seconds=2)).isoformat()
                 for minute in range(1, 12)]
    ledger_before = raw({'requestStartedAtUtc': before_slots})
    ledger_after = raw({'requestStartedAtUtc': before_slots + new_slots})
    pages = {}
    page_sha = {}
    for position, code in enumerate(module['NEW_CODES']):
        count = 1 if code == '361200000000' else 10
        ids = (list(SHORT_IDS) + ['8f615e59f9c7068609b4d857c1e6f596']
               if code == '370200000000' else
               [f'ID{position:02d}{index:06d}' for index in range(count)])
        response = {'code': 0, 'data': {'records': [
            {'axbe0001': identifier} for identifier in ids],
            'total': count, 'size': 10, 'current': 1}}
        body = raw(response)
        wrapper = {'httpStatus': 200,
                   'request': {'method': 'POST', 'params': {
                       'current': 1, 'size': 10,
                       'areaCode': code, 'checkSort': 1}},
                   'response': response, 'responseSha256': sha(body),
                   'rawBodyBase64': base64.b64encode(body).decode('ascii')}
        pages[code] = (raw(wrapper), wrapper)
        page_sha[code] = sha(pages[code][0])
    cycle1 = {'checkpointSha256': 'c' * 64,
              'mirrorSnapshotSha256': 'd' * 64,
              'savedPageCount': 205, 'completedDetailCount': 59,
              'cumulativeRequestSlots': 102}
    cycle2 = {'checkpointSha256': 'a' * 64,
              'mirrorSnapshotSha256': 'b' * 64,
              'savedPageCount': 206, 'completedDetailCount': 60,
              'cumulativeRequestSlots': 107}
    acks = [{'kind': 'mca-v5-scheduler-reviewed-cycle', 'phase': 'ok',
             'source': 'manual-adoption', 'cycleNumber': n,
             'checkpointSha256': cycle['checkpointSha256'],
             'mirrorSnapshotSha256': cycle['mirrorSnapshotSha256'],
             'savedPageCount': cycle['savedPageCount'],
             'completedDetailCount': cycle['completedDetailCount'],
             'cumulativeRequestSlots': cycle['cumulativeRequestSlots'],
             'publishable': False}
            for n, cycle in enumerate((cycle1, cycle2), 1)]
    ack_raws = [raw(item) for item in acks]
    latest = {'snapshotSha256': cycle2['mirrorSnapshotSha256']}
    latest_raw = raw(latest)
    old = {module['V5']['STATUS_REL'].as_posix(): sha(b'old status'),
           (module['FIRST_REL'] / 'manifest.json').as_posix():
               sha(first_manifest_old),
           (module['DETAIL_REL'] / 'manifest.json').as_posix():
               sha(detail_manifest),
           'hourly-request-budget.json': sha(ledger_before),
           (module['DETAIL_REL'] / 'details/old.json').as_posix(): 'e' * 64}
    current = dict(old)
    current[module['V5']['STATUS_REL'].as_posix()] = sha(blocked_raw)
    current[(module['FIRST_REL'] / 'manifest.json').as_posix()] = sha(first_manifest)
    current['hourly-request-budget.json'] = sha(ledger_after)
    for code in module['NEW_CODES']:
        current[(module['FIRST_REL'] / f'area-{code}' /
                 'pages/00001.json').as_posix()] = page_sha[code]
    current[(module['FIRST_REL'] / 'batch-runs' /
             (module['FIRST_RUN'] + '.status.json')).as_posix()] = sha(first_raw)
    receipt_name = (module['V5']['cycle_paths'](module['ROOT'], 2)
                    ['mirrorReceipt'].relative_to(module['ROOT']).as_posix())
    current[receipt_name] = '9' * 64
    case = {'cycle2Checkpoint': cycle2['checkpointSha256'],
            'failedFirstStatus': sha(first_raw),
            'blockedStatus': sha(blocked_raw), 'stop': sha(stop_raw),
            'schedulerRun': sha(run_raw),
            'currentFirstManifest': sha(first_manifest),
            'currentDetailManifest': sha(detail_manifest),
            'currentLedger': sha(ledger_after),
            'cycle2FirstManifest': sha(first_manifest_old),
            'cycle2Receipt': current[receipt_name],
            'mirrorLatest': sha(latest_raw),
            'ack1': sha(ack_raws[0]), 'ack2': sha(ack_raws[1])}
    value = {'prior': {'proofSha256': 'f' * 64,
                       'implementationSha256': {'controller': 'f' * 64},
                       'cycles': [cycle1, cycle2],
                       'inventory': old,
                       'detailManifestRaw': detail_manifest,
                       'ledgerRaw': ledger_before},
             'seedCodes': codes, 'observedCodes': codes[:216],
             'seedSha256': 'f' * 64,
             'first': first, 'firstRaw': first_raw,
             'blocked': blocked, 'blockedRaw': blocked_raw,
             'stop': stop, 'stopRaw': stop_raw,
             'schedulerRun': run, 'schedulerRunRaw': run_raw,
             'acks': acks, 'ackRaws': ack_raws,
             'currentFirstManifestRaw': first_manifest,
             'currentDetailManifestRaw': detail_manifest,
             'currentLedgerRaw': ledger_after,
             'newPages': pages, 'currentInventory': current,
             'mirrorLatest': latest, 'mirrorLatestRaw': latest_raw,
             'cycle3CheckpointExists': False, 'detailRunExists': False,
             'ack3Exists': False,
             'taskStates': {name: 'Disabled' for name in
                            (*module['V5']['PROBE']['TASK_NAMES'],
                             module['TASK_NAME'])}}
    return value, case, page_sha


class Cycle3ShortIdV6Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT), run_name='test_cycle3_short_id_v6')

    def test_exact_nine_short_numeric_ids_are_list_evidence_only(self):
        rows = {'370200000000': [
            {'axbe0001': identifier} for identifier in SHORT_IDS] +
            [{'axbe0001': '8f615e59f9c7068609b4d857c1e6f596'}]}
        result = self.module['validate_short_ids'](rows)
        self.assertEqual(result, {'370200000000': list(SHORT_IDS)})
        for bad in ('7451/../../bad', '0001', 7451, 'ABC123'):
            changed = {'370200000000': [dict(item) for item in rows['370200000000']]}
            changed['370200000000'][0]['axbe0001'] = bad
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                self.module['validate_short_ids'](changed)

    def test_every_historical_mirror_object_is_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            mirror = Path(folder) / 'mirror'
            entries = []
            paths = []
            for name, body in (
                ('batch-runs/required.json', b'{"required":true}\n'),
                ('pages/non-required.json', b'{"extra":true}\n'),
            ):
                digest = self.module['sha'](body)
                object_name = f'objects/{digest[:2]}/{digest}.json'
                object_path = mirror / object_name
                object_path.parent.mkdir(parents=True, exist_ok=True)
                object_path.write_bytes(body)
                entries.append({'sourceRelativePath': name, 'sha256': digest,
                                'objectRelativePath': object_name,
                                'bytes': len(body)})
                paths.append(object_path)
            snapshot = {'fileCount': 2, 'files': entries}
            verified = self.module['verify_snapshot_objects'](snapshot, mirror)
            self.assertEqual(verified['pages/non-required.json'],
                             entries[1]['sha256'])

            paths[1].write_bytes(b'{"extra":false}\n')
            with self.assertRaisesRegex(RuntimeError, 'object.*changed'):
                self.module['verify_snapshot_objects'](snapshot, mirror)
            paths[1].write_bytes(b'{"extra":true}\n')
            bad_size = deepcopy(snapshot)
            bad_size['files'][1]['bytes'] += 1
            with self.assertRaisesRegex(RuntimeError, 'object.*changed'):
                self.module['verify_snapshot_objects'](bad_size, mirror)
            paths[1].unlink()
            with self.assertRaisesRegex(RuntimeError, 'object.*missing'):
                self.module['verify_snapshot_objects'](snapshot, mirror)

            bad_path = deepcopy(snapshot)
            bad_path['files'][1]['objectRelativePath'] = '../escape.json'
            with self.assertRaisesRegex(RuntimeError, 'object path'):
                self.module['verify_snapshot_objects'](bad_path, mirror)

    def test_exact_cycle3_incident_yields_inert_proof(self):
        incident, case, pages = incident_fixture(self.module)
        proof = self.module['validate_cycle3'](incident, case=case, page_sha=pages)
        self.assertEqual(proof['savedPageCount'], 216)
        self.assertEqual(proof['completedDetailCount'], 60)
        self.assertEqual(proof['firstRequestSlots'], 11)
        self.assertEqual(proof['cumulativeRequestSlots'], 118)
        self.assertEqual(proof['shortNumericIds'], list(SHORT_IDS))
        self.assertEqual(len(proof['addedPageSha256']), 10)
        self.assertIs(proof['resumeAuthorized'], False)
        self.assertIs(proof['publishable'], False)

    def test_incident_drift_fails_closed(self):
        incident, case, pages = incident_fixture(self.module)
        code = self.module['NEW_CODES'][0]
        old_detail = (self.module['DETAIL_REL'] /
                      'details/old.json').as_posix()

        def missing_page(value):
            value['newPages'].pop(code)

        def ledger_changed(value):
            value['currentLedgerRaw'] += b' '

        def old_original_changed(value):
            value['prior']['inventory'][old_detail] = '0' * 64

        def detail_started(value):
            value['detailRunExists'] = True

        def task_enabled(value):
            value['taskStates'][self.module['TASK_NAME']] = 'Ready'

        def mirror_pointer_changed(value):
            value['mirrorLatestRaw'] += b' '

        for label, change, expected in (
            ('missing page', missing_page, 'ten saved first-page files'),
            ('ledger drift', ledger_changed, 'manifest or ledger changed'),
            ('old original drift', old_original_changed, 'source inventory changed'),
            ('detail already started', detail_started, 'downstream evidence'),
            ('scheduler enabled', task_enabled, 'must be Disabled'),
            ('mirror pointer drift', mirror_pointer_changed, 'pointer changed'),
        ):
            with self.subTest(label=label):
                altered = deepcopy(incident)
                change(altered)
                with self.assertRaisesRegex(RuntimeError, expected):
                    self.module['validate_cycle3'](
                        altered, case=case, page_sha=pages)

    def test_attestation_write_is_exclusive_and_read_back_verified(self):
        self.assertTrue(callable(self.module.get('attest_bundle')))
        proof = {'schemaVersion': 1, 'kind': 'mca-v6-cycle3-short-id-attestation',
                 'requestSlots': 11, 'shortNumericIds': list(SHORT_IDS),
                 'resumeAuthorized': False, 'publishable': False}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'evidence/attestation.json'
            checks = []
            def refresh():
                checks.append('verified')
                return proof
            written = self.module['attest_bundle'](proof, path,
                                                   refresh=refresh)
            self.assertEqual(written['requestSlots'], 11)
            self.assertEqual(checks, ['verified', 'verified'])
            self.assertEqual(json.loads(path.read_bytes()), written)
            self.assertEqual(path.read_bytes(), self.module['canonical'](written))
            published = path.read_bytes()
            with self.assertRaises(FileExistsError):
                self.module['attest_bundle'](proof, path, refresh=refresh)
            self.assertEqual(path.read_bytes(), published)
            self.assertEqual(list(Path(folder).glob('*.stage')), [])

    def test_crash_just_before_link_leaves_only_external_staging(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'evidence/attestation.json'
            code = (
                "import os, pathlib, runpy, sys\n"
                "module = runpy.run_path(sys.argv[1], run_name='fault_injection')\n"
                "module['os'].link = lambda *_: os._exit(73)\n"
                "proof = {'kind': 'mca-v6-cycle3-short-id-attestation', "
                "'publishable': False, 'resumeAuthorized': False}\n"
                "module['attest_bundle'](proof, pathlib.Path(sys.argv[2]), "
                "refresh=lambda: proof)\n")
            result = subprocess.run(
                [sys.executable, '-c', code, str(SCRIPT), str(path)],
                cwd=PROJECT, capture_output=True, text=True, timeout=30,
                check=False)
            self.assertEqual(result.returncode, 73, result.stderr)
            self.assertFalse(path.exists())
            self.assertEqual(list(path.parent.iterdir()), [])
            staged = list(Path(folder).glob('*.stage'))
            self.assertEqual(len(staged), 1)
            self.assertIs(json.loads(staged[0].read_bytes())['publishable'], False)

    def test_failed_fsync_never_publishes_partial_attestation(self):
        proof = {'kind': 'mca-v6-cycle3-short-id-attestation',
                 'resumeAuthorized': False, 'publishable': False}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'evidence/attestation.json'
            with patch.object(self.module['os'], 'fsync',
                              side_effect=OSError('simulated disk failure')):
                with self.assertRaisesRegex(OSError, 'simulated disk failure'):
                    self.module['attest_bundle'](
                        proof, path, refresh=lambda: proof)
            self.assertFalse(path.exists())
            self.assertEqual(list(Path(folder).glob('*.stage')), [])

    def test_attestation_rechecks_before_and_after_write(self):
        proof = {'kind': 'mca-v6-cycle3-short-id-attestation',
                 'resumeAuthorized': False, 'publishable': False}
        moved = {**proof, 'sourceInventorySha256': 'changed'}
        with tempfile.TemporaryDirectory() as folder:
            before = Path(folder) / 'before.json'
            with self.assertRaisesRegex(RuntimeError, 'before V6 attestation'):
                self.module['attest_bundle'](
                    proof, before, refresh=lambda: moved)
            self.assertFalse(before.exists())

            after = Path(folder) / 'after.json'
            observations = iter((proof, moved))
            with self.assertRaisesRegex(RuntimeError, 'after V6 attestation'):
                self.module['attest_bundle'](
                    proof, after, refresh=lambda: next(observations))
            self.assertTrue(after.exists())
            self.assertEqual(json.loads(after.read_bytes())['publishable'], False)


if __name__ == '__main__':
    unittest.main()
