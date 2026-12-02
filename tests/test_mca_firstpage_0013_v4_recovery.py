"""Pure boundary checks plus a read-only integration check when private data exists."""

import copy
import json
from pathlib import Path
import runpy
import unittest


PROJECT = Path(__file__).resolve().parents[1]
AUDIT = runpy.run_path(str(PROJECT / 'scripts/attest-mca-firstpage-0013-clock-v4.py'),
                       run_name='test_mca_v4_attestation')
VERIFY_GREY = runpy.run_path(str(PROJECT / 'scripts/verify-mca-v4-grey.py'),
                             run_name='test_mca_v4_grey_after_attestation')
HANDOFF = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v4-grey-handoff.py'),
                         run_name='test_mca_v4_handoff_after_attestation')


class V4ClockBoundaryTests(unittest.TestCase):
    def test_only_later_audit_timestamp_is_allowed(self):
        frozen = {'auditedAtUtc': '2026-11-19T16:08:47+00:00',
                  'completedAreaCount': 158, 'observations': {'a': {'sha': 'x'}}}
        current = copy.deepcopy(frozen)
        current['auditedAtUtc'] = '2026-11-19T16:47:08+00:00'
        AUDIT['compare_manifest'](frozen, current)
        current['observations']['a']['sha'] = 'y'
        with self.assertRaisesRegex(RuntimeError, 'beyond auditedAtUtc'):
            AUDIT['compare_manifest'](frozen, current)

    def test_failed_boundary_requires_one_head_and_no_new_page(self):
        case = AUDIT['CASE']
        v3 = {'kind': 'mca-reviewed-interleave-v3', 'phase': 'blocked',
              'stage': 'first-page-controller',
              'activeFirstPageRunId': AUDIT['FAILED_ID'],
              'completedCycles': 2, 'checkpointName': 'cycle-0002.json',
              'checkpointSha256': case['checkpoint'],
              'error': 'RuntimeError: V3 first-page child failed; detail request not sent',
              'publishable': False}
        failed = {'runId': AUDIT['FAILED_ID'], 'phase': 'finished',
                  'exitCode': 2, 'error':
                  'FetchError: server clock calibration failed: URLError',
                  'rateLimited': False, 'requestBudgetReached': False,
                  'sourceSeedSha256': case['seed'], 'seedCount': 3289,
                  'reusedCache': 158, 'attemptedAreas': 1, 'newlySaved': 0,
                  'pendingAreas': 3131, 'requestsThisRun': 1,
                  'lastAreaCode': AUDIT['FAILED_CODE']}
        checkpoint = {'cycleNumber': 2, 'firstPageRunId':
                      'firstpage-20261119-auto-0012',
                      'detailRunId': 'inc-20261119-0007', 'pendingAreas': 3131,
                      'fileSha256': {'firstManifest': case['firstFrozen'],
                                     'detailManifest': case['detailFrozen']}}
        ordered = [f'{number:012d}' for number in range(3289)]
        ordered[158] = AUDIT['FAILED_CODE']
        AUDIT['validate_failed_boundary'](v3, failed, checkpoint, ordered)
        failed['requestsThisRun'] = 2
        with self.assertRaisesRegex(RuntimeError, 'differs'):
            AUDIT['validate_failed_boundary'](v3, failed, checkpoint, ordered)

    @unittest.skipUnless(AUDIT['ROOT'].is_dir(), 'private MCA evidence absent')
    def test_real_failure_is_read_only_and_attestable(self):
        root = AUDIT['ROOT']
        continuation_status = root / 'batch-runs/interleave-v4-continuation.status.json'
        grey_status = root / VERIFY_GREY['V4']['STATUS_REL']
        if continuation_status.exists():
            # Once live manifests advance again, only the frozen handoff can
            # verify the grey batch; the pre-grey and live-grey audits expire.
            value = HANDOFF['check']()
            self.assertEqual(value['proof']['kind'],
                             'mca-v4-grey-continuation-handoff')
        elif grey_status.exists():
            self.assertEqual(json.loads(grey_status.read_bytes())['phase'],
                             'finished')
            value = VERIFY_GREY['verify']()
            self.assertEqual(value['phase'], 'verified_finished')
            self.assertFalse(value['publishable'])
        else:
            value = AUDIT['audit']()
            self.assertEqual(value['savedPageCount'], 158)
            self.assertEqual(value['completedDetailCount'], 40)
            self.assertEqual(value['failedRequestSlots'], 1)
            self.assertFalse(value['publishable'])
        case = AUDIT['CASE']
        for relative, expected in (
                ('batch-runs/interleave-v3.status.json', case['v3Status']),
                ('national-area-first-pages-20261119/batch-runs/' +
                 AUDIT['FAILED_ID'] + '.status.json', case['failedStatus']),
                ('batch-runs/interleave-v3-checkpoints/cycle-0002.json',
                 case['checkpoint'])):
            self.assertEqual(AUDIT['digest']((root / relative).read_bytes()),
                             expected)


if __name__ == '__main__':
    unittest.main()
