"""Offline boundary tests: no government requests or private-state writes."""

from pathlib import Path
import runpy
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] / 'scripts' /
          'assess-mca-v3-terminal-boundary.py')
M = runpy.run_path(str(SCRIPT), run_name='mca_terminal_boundary_test')
SEED = 'a' * 64


def state(**overrides):
    return {
        'kind': 'mca-reviewed-interleave-v3', 'phase': 'waiting',
        'stage': 'first-page-controller', 'completedCycles': 157,
        'publishable': False, 'nationalComplete': False, **overrides,
    }


def manifest(pending=20, **overrides):
    return {
        'seedCount': 3289, 'completedAreaCount': 3289 - pending,
        'pendingAreaCount': pending, 'sourceSeedSha256': SEED,
        'allFirstPagesCached': False, 'publishable': False,
        'nationalComplete': False, 'snapshotVerified': False, **overrides,
    }


def assess(s=None, m=None, *, first=False, detail=False):
    return M['evaluate_boundary'](s or state(), m or manifest(), seed_sha=SEED,
                                  next_first_exists=first,
                                  next_detail_exists=detail)


class TerminalBoundaryTests(unittest.TestCase):
    def test_final_partial_batch_is_only_a_handoff_candidate(self):
        result = assess()
        self.assertEqual(result['state'], 'candidate')
        self.assertEqual(result['pendingAreas'], 20)
        self.assertTrue(result['requiresSchedulerStopped'])
        self.assertTrue(result['requiresProcessLivenessCheck'])

    def test_pending_above_batch_limit_is_not_due(self):
        result = assess(m=manifest(21))
        self.assertEqual(result['state'], 'not_due')
        self.assertEqual(result['pendingAreas'], 21)

    def test_running_v3_is_not_quiescent(self):
        self.assertEqual(assess(s=state(phase='running'))['state'],
                         'not_quiescent')

    def test_initial_detail_cycle_is_not_due(self):
        self.assertEqual(assess(s=state(completedCycles=0))['state'],
                         'not_due')

    def test_zero_pending_cannot_be_mistaken_for_clean_waiting_boundary(self):
        with self.assertRaisesRegex(ValueError, 'terminal coverage'):
            assess(m=manifest(0))

    def test_existing_successor_requires_review(self):
        for first, detail in ((True, False), (False, True)):
            with self.subTest(first=first, detail=detail):
                with self.assertRaisesRegex(ValueError, 'successor batch'):
                    assess(first=first, detail=detail)

    def test_manifest_drift_and_publication_flags_fail_closed(self):
        for changed in (manifest(20, completedAreaCount=3000),
                        manifest(20, sourceSeedSha256='b' * 64),
                        manifest(20, allFirstPagesCached=True),
                        manifest(20, snapshotVerified=True),
                        manifest(20, publishable=True)):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    assess(m=changed)
        with self.assertRaises(ValueError):
            assess(s=state(publishable=True))


if __name__ == '__main__':
    unittest.main()
