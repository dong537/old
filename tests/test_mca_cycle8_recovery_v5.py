"""Offline regression tests for the one-time MCA cycle-8 recovery attestation."""

from __future__ import annotations

from copy import deepcopy
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/attest-mca-cycle8-recovery-v5.py'
FIRST_RUN = 'firstpage-20261119-auto-0022'
DETAIL_RUN = 'inc-20261119-0016'
FIRST = 'national-area-first-pages-20261119'
DETAIL = 'national-incremental-details-20261119'
STATUS = 'batch-runs/interleave-v4-continuation.status.json'
LEDGER = 'hourly-request-budget.json'
FIRST_MANIFEST = f'{FIRST}/manifest.json'
DETAIL_MANIFEST = f'{DETAIL}/manifest.json'


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(value):
    return hashlib.sha256(value).hexdigest()


def fixture():
    codes = [f'{index:012d}' for index in range(1, 3290)]
    first = {'runId': FIRST_RUN, 'phase': 'finished', 'exitCode': 1,
             'error': None, 'rateLimited': False, 'sourceSeedSha256': 'f' * 64,
             'seedCount': 3289, 'reusedCache': 195, 'attemptedAreas': 10,
             'newlySaved': 10, 'pendingAreas': 3084,
             'lastAreaCode': codes[204], 'requestsThisRun': 11,
             'requestBudgetReached': False,
             'startedAtUtc': '2026-11-19T22:49:30+00:00',
             'endedAtUtc': '2026-11-19T23:01:30+00:00',
             'publishable': False}
    old_time = datetime(2026, 11, 19, 22, 49, tzinfo=timezone.utc)
    old_ledger = {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
                  'requestStartedAtUtc': [old_time.isoformat()]}
    new_ledger = {**old_ledger, 'requestStartedAtUtc':
                  [old_time.isoformat()] + [
                      (old_time + timedelta(seconds=60 * i)).isoformat()
                      for i in range(1, 12)]}
    old_ledger_raw, new_ledger_raw = raw(old_ledger), raw(new_ledger)
    first_raw = raw(first)
    blocked = {'schemaVersion': 1, 'kind': 'mca-v4-continuation',
               'phase': 'blocked', 'stage': 'first-page-controller',
               'completedCycles': 7, 'checkpointName': 'cycle-0007.json',
               'checkpointSha256': 'a' * 64, 'activeFirstPageRunId': FIRST_RUN,
               'activeDetailRunId': None, 'ledgerBeforeSha256': sha(old_ledger_raw),
               'error': 'TimeoutExpired: powershell.exe runtime query',
               'startedAtUtc': '2026-11-19T22:49:20+00:00',
               'endedAtUtc': '2026-11-19T23:02:00+00:00',
               'nationalComplete': False, 'snapshotVerified': False,
               'publishable': False}
    stop = {'schemaVersion': 1,
            'kind': 'mca-v4-scheduler-emergency-stop',
            'reasonCode': 'controller_once_failed',
            'stoppedAtUtc': '2026-11-19T23:02:01+00:00',
            'publishable': False}
    old_page = f'{FIRST}/area-{codes[194]}/pages/00001.json'
    current_first_manifest_raw = b'current first manifest\n'
    detail_manifest_raw = b'prior detail manifest\n'
    prior_receipt_raw = b'cycle 7 receipt\n'
    old_inventory = {old_page: 'c' * 64,
                     STATUS: 'd' * 64, FIRST_MANIFEST: 'e' * 64,
                     DETAIL_MANIFEST: sha(detail_manifest_raw),
                     LEDGER: sha(old_ledger_raw)}
    page_paths = [f'{FIRST}/area-{code}/pages/00001.json'
                  for code in codes[195:205]]
    current_inventory = {**old_inventory,
                         STATUS: sha(raw(blocked)),
                         FIRST_MANIFEST: sha(current_first_manifest_raw),
                         LEDGER: sha(new_ledger_raw),
                         'batch-runs/interleave-v4-continuation-checkpoints/'
                         'cycle-0007.mirror-receipt.json': sha(prior_receipt_raw),
                         f'{FIRST}/batch-runs/{FIRST_RUN}.status.json':
                         sha(first_raw),
                         **{name: sha(name.encode()) for name in page_paths}}
    scheduler_run = {'cycle': 8, 'phase': 'blocked',
                     'reasonCode': 'controller_once_failed',
                     'publishable': False}
    return {'prior': {'phase': 'verified_waiting', 'completedCycles': 7,
                      'savedPageCount': 195, 'completedDetailCount': 58,
                      'requestSlots': 88, 'checkpointSha256': 'a' * 64,
                      'mirrorSnapshotSha256': 'b' * 64,
                      'publishable': False},
            'seedCodes': codes, 'observedCodes': codes[:205],
            'seedSha256': 'f' * 64,
            'first': first, 'firstRaw': first_raw,
            'blocked': blocked, 'blockedRaw': raw(blocked),
            'stop': stop, 'stopRaw': raw(stop),
            'schedulerRun': scheduler_run,
            'schedulerRunRaw': raw(scheduler_run),
            'priorInventory': old_inventory,
            'currentInventory': current_inventory,
            'priorLedgerRaw': old_ledger_raw,
            'currentLedgerRaw': new_ledger_raw,
            'currentFirstManifestRaw': current_first_manifest_raw,
            'priorDetailManifestRaw': detail_manifest_raw,
            'currentDetailManifestRaw': detail_manifest_raw,
            'latestSnapshotSha256': 'b' * 64,
            'cycle8CheckpointExists': False,
            'detailRunExists': False,
            'completedDetailCount': 58,
            'priorReceiptRaw': prior_receipt_raw}


class Cycle8RecoveryV5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT), run_name='test_cycle8_recovery')

    def test_attestation_accepts_exact_partial_first_page_delta(self):
        candidate = self.module['validate_cycle8'](fixture())
        self.assertEqual(candidate['savedPageCount'], 205)
        self.assertEqual(candidate['completedDetailCount'], 58)
        self.assertEqual(candidate['priorRequestSlots'] +
                         candidate['firstRequestSlots'], 99)
        self.assertEqual(len(candidate['addedPageSha256']), 10)
        self.assertEqual(base64.b64decode(candidate['v4BlockedStatusRawBase64']),
                         fixture()['blockedRaw'])
        self.assertEqual(base64.b64decode(candidate['schedulerStopRawBase64']),
                         fixture()['stopRaw'])
        self.assertEqual(base64.b64decode(candidate['firstManifestRawBase64']),
                         fixture()['currentFirstManifestRaw'])
        self.assertEqual(base64.b64decode(candidate['recoveryLedgerRawBase64']),
                         fixture()['currentLedgerRaw'])
        self.assertEqual(base64.b64decode(candidate['schedulerRunRawBase64']),
                         fixture()['schedulerRunRaw'])
        self.assertIs(candidate['publishable'], False)

    def test_rejects_unexpected_detail_or_old_source_drift(self):
        for change in ('new_detail', 'old_page', 'detail_run'):
            with self.subTest(change=change):
                value = fixture()
                if change == 'new_detail':
                    value['currentInventory'][f'{DETAIL}/details/EXTRA.json'] = '4' * 64
                elif change == 'old_page':
                    old_page = next(name for name in value['priorInventory']
                                    if '/area-' in name)
                    value['currentInventory'][old_page] = '5' * 64
                else:
                    value['detailRunExists'] = True
                with self.assertRaises(RuntimeError):
                    self.module['validate_cycle8'](value)

    def test_rejects_ledger_gap_and_first_page_status_drift(self):
        for change in ('ledger', 'status', 'missing_page'):
            with self.subTest(change=change):
                value = fixture()
                if change == 'ledger':
                    value['currentLedgerRaw'] = value['priorLedgerRaw']
                    value['currentInventory'][LEDGER] = sha(value['currentLedgerRaw'])
                elif change == 'status':
                    value['first']['newlySaved'] = 9
                    value['firstRaw'] = raw(value['first'])
                    value['currentInventory'][f'{FIRST}/batch-runs/{FIRST_RUN}.status.json'] = sha(value['firstRaw'])
                else:
                    name = next(name for name in value['currentInventory']
                                if '/area-' in name and name not in value['priorInventory'])
                    del value['currentInventory'][name]
                with self.assertRaises(RuntimeError):
                    self.module['validate_cycle8'](value)

    def test_rejects_missing_stop_and_changed_detail_manifest(self):
        for change in ('stop', 'manifest', 'wrong_mirror'):
            with self.subTest(change=change):
                value = fixture()
                if change == 'stop':
                    value['stop']['reasonCode'] = 'unknown'
                    value['stopRaw'] = raw(value['stop'])
                elif change == 'manifest':
                    value['currentDetailManifestRaw'] = b'drift\n'
                else:
                    value['latestSnapshotSha256'] = '6' * 64
                with self.assertRaises(RuntimeError):
                    self.module['validate_cycle8'](value)

    def test_rejects_changed_scheduler_receipt_and_missing_task(self):
        value = fixture()
        value['schedulerRunRaw'] = b'changed\n'
        with self.assertRaises(RuntimeError):
            self.module['validate_cycle8'](value)
        value = fixture()
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'attestation.json'
            names = self.module['TASK_NAMES']
            observation = {'tasks': {name: 'Disabled' for name in names[:-1]},
                           'processes': []}
            with self.assertRaises(RuntimeError):
                self.module['attest_bundle'](
                    value, destination, runtime=lambda: observation)
            observation['tasks'][names[-1]] = 'Disabled'
            observation['processes'] = [{'pid': 123, 'name': 'python.exe'}]
            with self.assertRaises(RuntimeError):
                self.module['attest_bundle'](
                    value, destination, runtime=lambda: observation)
            self.assertFalse(destination.exists())

    def test_attest_is_exclusive_and_refuses_nonquiet_runtime(self):
        value = fixture()
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'attestation.json'
            with self.assertRaises(RuntimeError):
                self.module['attest_bundle'](
                    value, destination,
                    runtime=lambda: {'tasks': {'one': 'Ready'}, 'processes': []})
            self.assertFalse(destination.exists())
            names = self.module['TASK_NAMES']
            observation = {'tasks': {name: 'Disabled' for name in names},
                           'processes': []}
            proof = self.module['attest_bundle'](
                value, destination, runtime=lambda: observation)
            self.assertEqual(proof['savedPageCount'], 205)
            stored = json.loads(destination.read_bytes())
            self.assertEqual(stored['kind'], 'mca-v5-cycle8-recovery-attestation')
            with self.assertRaises(FileExistsError):
                self.module['attest_bundle'](
                    value, destination, runtime=lambda: observation)


if __name__ == '__main__':
    unittest.main()
