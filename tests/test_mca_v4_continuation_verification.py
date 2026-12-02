"""Offline evidence tests; synthetic fixtures never contact the official site."""

import hashlib
import json
from pathlib import Path
import runpy
import unittest


PROJECT = Path(__file__).resolve().parents[1]
VERIFY = runpy.run_path(
    str(PROJECT / 'scripts/verify-mca-v4-continuation.py'),
    run_name='test_mca_v4_continuation_verification')


def raw(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(value):
    return hashlib.sha256(value).hexdigest()


def fixture():
    codes = [f'{index:012d}' for index in range(3289)]
    base = 'national-area-first-pages-20261119'
    detail_base = 'national-incremental-details-20261119'
    first_id, detail_id = 'firstpage-20261119-auto-0015', 'inc-20261119-0009'
    handoff_sha, prior_sha = 'a' * 64, 'b' * 64
    t0, t1, t2, t3 = (f'2026-11-19T18:{minute}:00+00:00'
                       for minute in ('10', '12', '13', '17'))
    first = {'runId': first_id, 'phase': 'finished', 'exitCode': 1,
             'error': None, 'rateLimited': False, 'startedAtUtc': t0,
             'endedAtUtc': t1, 'reusedCache': 159, 'attemptedAreas': 1,
             'newlySaved': 1, 'pendingAreas': 3129,
             'lastAreaCode': codes[159], 'requestsThisRun': 2,
             'sourceSeedSha256': 'c' * 64, 'seedCount': 3289}
    detail = {'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
              'error': None, 'rateLimited': False, 'startedAtUtc': t2,
              'endedAtUtc': t3, 'newlySavedDetails': 1,
              'completedDetailCount': 42, 'requestsThisRun': 3,
              'sourceInventorySha256': '3' * 64, 'uniqueIdCount': 1445}
    first_manifest = {'sourceSeedSha256': 'c' * 64, 'seedCount': 3289,
                      'completedAreaCount': 160,
                      'completedAreaCodes': codes[:160],
                      'observations': {code: {} for code in codes[:160]},
                      'pendingAreaCount': 3129, 'nationalComplete': False,
                      'snapshotVerified': False, 'publishable': False}
    grey_first_manifest = {**first_manifest,
                           'completedAreaCount': 159,
                           'completedAreaCodes': codes[:159],
                           'observations': {code: {} for code in codes[:159]},
                           'pendingAreaCount': 3130}
    first_manifest_raw = raw(first_manifest)
    detail_manifest = {'sourceSeedSha256': 'c' * 64,
                       'sourceInventorySha256': '3' * 64,
                       'sourceFirstPageManifestSha256': sha(first_manifest_raw),
                       'completedAreaCount': 160, 'pendingAreaCount': 3129,
                       'completedDetailCount': 42, 'uniqueIdCount': 1445,
                       'nationalComplete': False, 'snapshotVerified': False,
                       'publishable': False}
    old_raw = {f'{base}/area-{code}/pages/00001.json': sha(code.encode())
               for code in codes[:159]}
    old_raw.update({f'{detail_base}/details/ID{index:04d}.json':
                    sha(str(index).encode()) for index in range(41)})
    added = {f'{base}/area-{codes[159]}/pages/00001.json': sha(b'new page'),
             f'{detail_base}/sources/NEWID.json': sha(b'binding'),
             f'{detail_base}/detail-checkpoints/NEWID/orgBaseDetail.json':
             sha(b'endpoint A'),
             f'{detail_base}/detail-checkpoints/NEWID/yangLaoOrgDetail.json':
             sha(b'endpoint B'),
             f'{detail_base}/details/NEWID.json': sha(b'new pair')}
    ledger_meta = {'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60}
    ledger_before = raw({**ledger_meta, 'requestStartedAtUtc': [
        '2026-11-19T17:50:00+00:00', '2026-11-19T17:51:00+00:00']})
    ledger_first = raw({**ledger_meta, 'requestStartedAtUtc': [
        '2026-11-19T17:50:00+00:00', '2026-11-19T17:51:00+00:00',
        '2026-11-19T18:10:30+00:00', '2026-11-19T18:11:30+00:00']})
    ledger_final = raw({**ledger_meta, 'requestStartedAtUtc': [
        '2026-11-19T17:50:00+00:00', '2026-11-19T17:51:00+00:00',
        '2026-11-19T18:10:30+00:00', '2026-11-19T18:11:30+00:00',
        '2026-11-19T18:13:30+00:00', '2026-11-19T18:14:30+00:00',
        '2026-11-19T18:15:30+00:00']})
    frozen = {'firstStatus': raw(first), 'detailStatus': raw(detail),
              'firstManifest': first_manifest_raw,
              'detailManifest': raw(detail_manifest),
              'ledgerBefore': ledger_before, 'ledgerFirst': ledger_first,
              'ledgerFinal': ledger_final}
    cp = {'schemaVersion': 1, 'kind': 'mca-v4-continuation-cycle',
          'cycleNumber': 1, 'priorCheckpointSha256': prior_sha,
          'handoffProofSha256': handoff_sha,
          'implementationSha256': {'collector.py': 'd' * 64},
          'firstRunId': first_id, 'detailRunId': detail_id,
          'firstRequestCap': 2, 'detailRequestCap': 6,
          'firstOutcome': 'partial', 'savedPageCount': 160,
          'completedDetailCount': 42, 'newListPages': 1,
          'newCompleteDetails': 1,
          'fileSha256': {key: sha(value) for key, value in frozen.items()},
          'addedSourceSha256': added, 'nationalComplete': False,
          'snapshotVerified': False, 'publishable': False}
    cp_raw = raw(cp)
    state = {'schemaVersion': 1, 'kind': 'mca-v4-continuation',
             'phase': 'waiting', 'stage': 'first-page-controller',
             'startedAtUtc': t0, 'endedAtUtc': t3,
             'handoffProofSha256': handoff_sha,
             'implementationSha256': cp['implementationSha256'],
             'completedCycles': 1, 'checkpointName': 'cycle-0001.json',
             'checkpointSha256': sha(cp_raw),
             'mirrorReceiptName': 'cycle-0001.mirror-receipt.json',
             'activeFirstPageRunId': first_id,
             'activeDetailRunId': detail_id, 'savedPageCount': 160,
             'completedDetailCount': 42, 'newListPages': 1,
             'newCompleteDetails': 1,
             'ledgerBeforeSha256': sha(ledger_before),
             'ledgerAfterFirstSha256': sha(ledger_first),
             'ledgerFinalSha256': sha(ledger_final),
             'firstStatusSha256': sha(frozen['firstStatus']),
             'firstManifestSha256': sha(first_manifest_raw),
             'nationalComplete': False, 'snapshotVerified': False,
             'publishable': False}
    waiting_raw = raw(state)
    receipt = {'schemaVersion': 1,
               'kind': 'mca-v4-continuation-mirror-receipt',
               'cycleNumber': 1, 'checkpointSha256': sha(cp_raw),
               'waitingStatusSha256': sha(waiting_raw),
               'mirrorSnapshotSha256': 'e' * 64, 'publishable': False}
    grey_inventory = {**old_raw, f'{base}/manifest.json': 'f' * 64,
                      f'{detail_base}/manifest.json': '1' * 64,
                      'hourly-request-budget.json': sha(ledger_before)}
    current_inventory = {**grey_inventory, **added}
    current_inventory.update({
        f'{base}/manifest.json': sha(first_manifest_raw),
        f'{detail_base}/manifest.json': sha(frozen['detailManifest']),
        'hourly-request-budget.json': sha(ledger_final),
        'batch-runs/interleave-v4-continuation.status.json': sha(waiting_raw),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.json': sha(cp_raw),
        'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.waiting-status.json': sha(waiting_raw),
        f'{base}/batch-runs/{first_id}.status.json': sha(frozen['firstStatus']),
        f'{detail_base}/batch-runs/{detail_id}.status.json': sha(frozen['detailStatus']),
    })
    for key in ('firstManifest', 'detailManifest', 'ledgerBefore',
                'ledgerFirst', 'ledgerFinal'):
        current_inventory[f'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.{VERIFY["SUFFIXES"][key]}'] = sha(frozen[key])
    return {'handoff': {'proofSha256': handoff_sha, 'proof': {
                'greyCheckpointSha256': prior_sha, 'savedPageCount': 159,
                'completedDetailCount': 41, 'firstManifestSha256': 'f' * 64,
                'detailManifestSha256': '1' * 64,
                'ledgerSha256': sha(ledger_before),
                'nextFirstRunId': first_id, 'nextDetailRunId': detail_id,
                'mirrorSnapshotSha256': '2' * 64, 'publishable': False}},
            'state': state, 'stateRaw': waiting_raw,
            'checkpoint': cp, 'checkpointRaw': cp_raw,
            'greyFirstManifest': grey_first_manifest,
            'firstManifest': first_manifest, 'detailManifest': detail_manifest,
            'first': first, 'detail': detail, 'frozen': frozen,
            'waitingRaw': waiting_raw, 'receipt': receipt,
            'receiptRaw': raw(receipt), 'greyInventory': grey_inventory,
            'currentInventory': current_inventory,
            'rawSourceInventory': {**old_raw, **added},
            'firstObservedCodes': codes[:160],
            'completedDetailIds': {f'ID{index:04d}' for index in range(41)} | {'NEWID'},
            'seedCodes': codes, 'mirrorSnapshotSha': 'e' * 64,
            'latestSnapshotSha': 'e' * 64}


class ContinuationVerificationTests(unittest.TestCase):
    def test_first_cycle_accepts_one_page_one_pair_and_five_slots(self):
        result = VERIFY['verify_bundle'](fixture())
        self.assertEqual(result['phase'], 'verified_waiting')
        self.assertEqual((result['savedPageCount'], result['completedDetailCount']),
                         (160, 42))
        self.assertEqual(result['requestSlots'], 5)
        self.assertIs(result['publishable'], False)

    def test_rejects_changed_prior_page_even_if_new_checkpoint_is_consistent(self):
        value = fixture()
        key = next(iter(value['greyInventory']))
        value['rawSourceInventory'][key] = '0' * 64
        value['currentInventory'][key] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'historical|grey'):
            VERIFY['verify_bundle'](value)

    def test_rejects_changed_new_partial_endpoint_or_binding(self):
        for suffix in ('orgBaseDetail.json', 'sources/NEWID.json'):
            with self.subTest(suffix=suffix):
                value = fixture()
                key = next(name for name in value['rawSourceInventory']
                           if name.endswith(suffix))
                value['rawSourceInventory'][key] = '0' * 64
                with self.assertRaisesRegex(RuntimeError, 'source|partial'):
                    VERIFY['verify_bundle'](value)

    def test_rejects_ledger_slot_outside_detail_window(self):
        value = fixture()
        slots = json.loads(value['frozen']['ledgerFinal'])
        slots['requestStartedAtUtc'][-1] = '2026-11-19T18:18:00+00:00'
        value['frozen']['ledgerFinal'] = raw(slots)
        value['checkpoint']['fileSha256']['ledgerFinal'] = sha(value['frozen']['ledgerFinal'])
        value['checkpointRaw'] = raw(value['checkpoint'])
        value['state']['checkpointSha256'] = sha(value['checkpointRaw'])
        value['state']['ledgerFinalSha256'] = sha(value['frozen']['ledgerFinal'])
        value['stateRaw'] = value['waitingRaw'] = raw(value['state'])
        value['receipt']['checkpointSha256'] = sha(value['checkpointRaw'])
        value['receipt']['waitingStatusSha256'] = sha(value['waitingRaw'])
        value['receiptRaw'] = raw(value['receipt'])
        value['currentInventory']['hourly-request-budget.json'] = sha(value['frozen']['ledgerFinal'])
        value['currentInventory']['batch-runs/interleave-v4-continuation.status.json'] = sha(value['stateRaw'])
        for suffix, contents in (('json', value['checkpointRaw']),
                                 ('waiting-status.json', value['waitingRaw']),
                                 ('ledger-final.json', value['frozen']['ledgerFinal'])):
            value['currentInventory'][
                f'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.{suffix}'] = sha(contents)
        with self.assertRaisesRegex(RuntimeError, 'ledger|slot|time'):
            VERIFY['verify_bundle'](value)

    def test_rejects_mirror_pointer_drift(self):
        value = fixture()
        value['latestSnapshotSha'] = '0' * 64
        with self.assertRaisesRegex(RuntimeError, 'mirror|pointer'):
            VERIFY['verify_bundle'](value)

    def test_classifies_absent_running_and_blocked_without_success(self):
        classify = VERIFY['classify_state']
        self.assertEqual(classify(None, False), 'not_started')
        self.assertEqual(classify({'phase': 'running_first'}, False), 'running')
        self.assertEqual(classify({'phase': 'blocked'}, False), 'blocked')
        self.assertEqual(classify({'phase': 'waiting'}, False), 'blocked')
        self.assertEqual(classify(None, True), 'blocked')


if __name__ == '__main__':
    unittest.main()
