"""Synthetic two-cycle post-checks. No official network access."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import runpy
import unittest

PROJECT = Path(__file__).resolve().parents[1]
HISTORY = runpy.run_path(
    str(PROJECT / 'scripts/verify-mca-v4-continuation-history.py'),
    run_name='test_mca_v4_continuation_history')
FIRST_TEST = runpy.run_path(
    str(PROJECT / 'tests/test_mca_v4_continuation_verification.py'),
    run_name='synthetic_first_cycle_fixture')


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(value):
    return hashlib.sha256(value).hexdigest()


def history_fixture():
    one = FIRST_TEST['fixture']()
    one['queueSummary'] = {'sourceInventorySha256': '3' * 64,
                           'uniqueIdCount': 1445}
    one['newPageObservations'] = {one['seedCodes'][159]: {}}
    one['snapshotInventory'] = one['currentInventory']
    one['snapshotSha'] = one['receipt']['mirrorSnapshotSha256']
    two = deepcopy(one)
    code = one['seedCodes'][160]
    base = 'national-area-first-pages-20261119'
    detail_base = 'national-incremental-details-20261119'
    t0, t1, t2, t3 = (f'2026-11-19T18:{minute}:00+00:00'
                       for minute in ('24', '27', '28', '31'))
    two['first'].update(runId='firstpage-20261119-auto-0016',
                        startedAtUtc=t0, endedAtUtc=t1, reusedCache=160,
                        pendingAreas=3128, lastAreaCode=code)
    two['detail'].update(runId='inc-20261119-0010',
                         startedAtUtc=t2, endedAtUtc=t3,
                         completedDetailCount=43, uniqueIdCount=1446,
                         sourceInventorySha256='4' * 64)
    two['firstManifest']['completedAreaCount'] = 161
    two['firstManifest']['completedAreaCodes'].append(code)
    two['firstManifest']['observations'][code] = {}
    two['firstManifest']['pendingAreaCount'] = 3128
    two['detailManifest'].update(completedAreaCount=161, pendingAreaCount=3128,
                                 completedDetailCount=43, uniqueIdCount=1446,
                                 sourceInventorySha256='4' * 64)
    two['detailManifest']['sourceFirstPageManifestSha256'] = sha(raw(two['firstManifest']))
    old_slots = json.loads(one['frozen']['ledgerFinal'])
    first_slots = {**old_slots, 'requestStartedAtUtc':
                   old_slots['requestStartedAtUtc'] + [
                       '2026-11-19T18:24:30+00:00',
                       '2026-11-19T18:25:30+00:00']}
    final_slots = {**first_slots, 'requestStartedAtUtc':
                   first_slots['requestStartedAtUtc'] + [
                       '2026-11-19T18:28:30+00:00',
                       '2026-11-19T18:29:30+00:00',
                       '2026-11-19T18:30:30+00:00']}
    two['frozen'] = {'firstStatus': raw(two['first']),
                     'detailStatus': raw(two['detail']),
                     'firstManifest': raw(two['firstManifest']),
                     'detailManifest': raw(two['detailManifest']),
                     'ledgerBefore': one['frozen']['ledgerFinal'],
                     'ledgerFirst': raw(first_slots),
                     'ledgerFinal': raw(final_slots)}
    added = {f'{base}/area-{code}/pages/00001.json': sha(b'cycle 2 page'),
             f'{detail_base}/sources/NEWID2.json': sha(b'cycle 2 binding'),
             f'{detail_base}/detail-checkpoints/NEWID2/orgBaseDetail.json':
                 sha(b'cycle 2 endpoint A'),
             f'{detail_base}/detail-checkpoints/NEWID2/yangLaoOrgDetail.json':
                 sha(b'cycle 2 endpoint B'),
             f'{detail_base}/details/NEWID2.json': sha(b'cycle 2 pair')}
    two['checkpoint'].update(cycleNumber=2,
                             priorCheckpointSha256=sha(one['checkpointRaw']),
                             firstRunId=two['first']['runId'],
                             detailRunId=two['detail']['runId'],
                             savedPageCount=161, completedDetailCount=43,
                             addedSourceSha256=added,
                             fileSha256={key: sha(contents)
                                         for key, contents in two['frozen'].items()})
    two['checkpointRaw'] = raw(two['checkpoint'])
    two['state'].update(startedAtUtc=t0, endedAtUtc=t3, completedCycles=2,
                        checkpointName='cycle-0002.json',
                        checkpointSha256=sha(two['checkpointRaw']),
                        mirrorReceiptName='cycle-0002.mirror-receipt.json',
                        activeFirstPageRunId=two['first']['runId'],
                        activeDetailRunId=two['detail']['runId'],
                        savedPageCount=161, completedDetailCount=43,
                        ledgerBeforeSha256=sha(two['frozen']['ledgerBefore']),
                        ledgerAfterFirstSha256=sha(two['frozen']['ledgerFirst']),
                        ledgerFinalSha256=sha(two['frozen']['ledgerFinal']),
                        firstStatusSha256=sha(two['frozen']['firstStatus']),
                        firstManifestSha256=sha(two['frozen']['firstManifest']))
    two['stateRaw'] = two['waitingRaw'] = raw(two['state'])
    two['receipt'].update(cycleNumber=2,
                          checkpointSha256=sha(two['checkpointRaw']),
                          waitingStatusSha256=sha(two['waitingRaw']),
                          mirrorSnapshotSha256='5' * 64)
    two['receiptRaw'] = raw(two['receipt'])
    two['snapshotSha'] = '5' * 64
    two['queueSummary'] = {'sourceInventorySha256': '4' * 64,
                           'uniqueIdCount': 1446}
    two['newPageObservations'] = {code: {}}
    prior = one['snapshotInventory']
    two['snapshotInventory'] = {**prior, **added,
        'batch-runs/interleave-v4-continuation.status.json': sha(two['stateRaw']),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.mirror-receipt.json':
            sha(one['receiptRaw']),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.json':
            sha(two['checkpointRaw']),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.waiting-status.json':
            sha(two['waitingRaw']),
        f'{base}/manifest.json': sha(two['frozen']['firstManifest']),
        f'{detail_base}/manifest.json': sha(two['frozen']['detailManifest']),
        'hourly-request-budget.json': sha(two['frozen']['ledgerFinal']),
        f'{base}/batch-runs/{two["first"]["runId"]}.status.json':
            sha(two['frozen']['firstStatus']),
        f'{detail_base}/batch-runs/{two["detail"]["runId"]}.status.json':
            sha(two['frozen']['detailStatus'])}
    for key, suffix in HISTORY['SUFFIXES'].items():
        name = f'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.{suffix}'
        two['snapshotInventory'][name] = sha(two['frozen'][key])
    two['rawSourceInventory'] = {**one['rawSourceInventory'], **added}
    final_inventory = {**two['snapshotInventory'],
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.mirror-receipt.json':
            sha(two['receiptRaw'])}
    return {'handoff': one['handoff'],
            'greyFirstManifest': one['greyFirstManifest'],
            'greyInventory': one['greyInventory'],
            'seedCodes': one['seedCodes'],
            'cycles': [one, two],
            'finalStateRaw': two['stateRaw'],
            'finalFirstManifestRaw': two['frozen']['firstManifest'],
            'finalDetailManifestRaw': two['frozen']['detailManifest'],
            'finalLedgerRaw': two['frozen']['ledgerFinal'],
            'finalSourceInventory': final_inventory,
            'finalRawSourceInventory': two['rawSourceInventory'],
            'finalObservedCodes': one['seedCodes'][:161],
            'finalCompletedDetailIds':
                {f'ID{index:04d}' for index in range(41)} | {'NEWID', 'NEWID2'},
            'finalQueueSummary': two['queueSummary'],
            'latestSnapshotSha': two['snapshotSha']}


def rebind_cycle_two(value):
    """Keep the tampered second cycle internally self-consistent."""
    two = value['cycles'][1]
    two['checkpoint']['fileSha256'] = {key: sha(contents)
                                      for key, contents in two['frozen'].items()}
    two['checkpointRaw'] = raw(two['checkpoint'])
    two['state'].update(checkpointSha256=sha(two['checkpointRaw']),
                        ledgerBeforeSha256=sha(two['frozen']['ledgerBefore']),
                        ledgerAfterFirstSha256=sha(two['frozen']['ledgerFirst']),
                        ledgerFinalSha256=sha(two['frozen']['ledgerFinal']))
    two['stateRaw'] = two['waitingRaw'] = raw(two['state'])
    two['receipt'].update(checkpointSha256=sha(two['checkpointRaw']),
                          waitingStatusSha256=sha(two['waitingRaw']))
    two['receiptRaw'] = raw(two['receipt'])
    entries = {
        'batch-runs/interleave-v4-continuation.status.json': sha(two['stateRaw']),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.json':
            sha(two['checkpointRaw']),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.waiting-status.json':
            sha(two['waitingRaw']),
        'hourly-request-budget.json': sha(two['frozen']['ledgerFinal']),
    }
    for key, suffix in HISTORY['SUFFIXES'].items():
        entries[f'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.{suffix}'] = sha(two['frozen'][key])
    two['snapshotInventory'].update(entries)
    value['finalSourceInventory'].update(entries)
    value['finalSourceInventory'][
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0002.mirror-receipt.json'] = sha(two['receiptRaw'])
    value['finalStateRaw'] = two['stateRaw']
    value['finalLedgerRaw'] = two['frozen']['ledgerFinal']


class HistoryVerificationTests(unittest.TestCase):
    def test_two_cycles_verify_chain_and_ten_slots(self):
        result = HISTORY['verify_history_bundle'](history_fixture())
        self.assertEqual(result['phase'], 'verified_waiting')
        self.assertEqual((result['completedCycles'], result['savedPageCount'],
                          result['completedDetailCount'], result['requestSlots']),
                         (2, 161, 43, 10))
        self.assertIs(result['publishable'], False)

    def test_history_accepts_streamed_cycles_without_retaining_all_snapshots(self):
        value = history_fixture()
        value['cycleCount'] = len(value['cycles'])
        value['cycles'] = iter(value['cycles'])
        result = HISTORY['verify_history_bundle'](value)
        self.assertEqual(result['completedCycles'], 2)

    def test_changed_old_page_is_rejected_even_if_final_mirror_agrees(self):
        value = history_fixture()
        key = next(iter(value['greyInventory']))
        value['cycles'][1]['snapshotInventory'][key] = '0' * 64
        value['finalSourceInventory'][key] = '0' * 64
        value['finalRawSourceInventory'][key] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'historical|grey|immutable'):
            HISTORY['verify_history_bundle'](value)

    def test_changed_prior_partial_endpoint_is_rejected(self):
        value = history_fixture()
        key = next(name for name in value['cycles'][0]['checkpoint']['addedSourceSha256']
                   if name.endswith('orgBaseDetail.json'))
        value['cycles'][1]['snapshotInventory'][key] = '0' * 64
        value['finalSourceInventory'][key] = '0' * 64
        value['finalRawSourceInventory'][key] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'historical|immutable|partial'):
            HISTORY['verify_history_bundle'](value)

    def test_changed_cross_cycle_ledger_is_rejected(self):
        value = history_fixture()
        two = value['cycles'][1]
        for key in ('ledgerBefore', 'ledgerFirst', 'ledgerFinal'):
            ledger = json.loads(two['frozen'][key])
            ledger['requestStartedAtUtc'].insert(7,
                '2026-11-19T18:16:30+00:00')
            two['frozen'][key] = raw(ledger)
        rebind_cycle_two(value)
        with self.assertRaisesRegex(RuntimeError, 'cross-cycle rolling ledger'):
            HISTORY['verify_history_bundle'](value)

    def test_changed_receipt_or_final_mirror_pointer_is_rejected(self):
        value = history_fixture()
        value['cycles'][1]['receipt']['checkpointSha256'] = '0' * 64
        value['cycles'][1]['receiptRaw'] = raw(value['cycles'][1]['receipt'])
        with self.assertRaisesRegex(RuntimeError, 'receipt'):
            HISTORY['verify_history_bundle'](value)
        value = history_fixture()
        value['latestSnapshotSha'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'mirror|pointer'):
            HISTORY['verify_history_bundle'](value)


if __name__ == '__main__':
    unittest.main()
