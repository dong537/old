"""Offline V4 locking, ledger and no-repeat behavior checks."""

from datetime import datetime, timedelta, timezone
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
V4 = runpy.run_path(str(PROJECT / 'scripts/run-mca-interleave-v4.py'),
                    run_name='test_mca_v4_controller')
LOCKED = V4['LOCKED']


class V4ControllerTests(unittest.TestCase):
    def test_ledger_delta_accepts_only_pruned_prefix_plus_child_slots(self):
        base = datetime(2026, 11, 20, tzinfo=timezone.utc)
        before = [base + timedelta(seconds=n) for n in (0, 60, 120)]
        after = [before[1], before[2], base + timedelta(seconds=180),
                 base + timedelta(seconds=240)]
        child = {'requestsThisRun': 2,
                 'startedAtUtc': (base + timedelta(seconds=150)).isoformat(),
                 'endedAtUtc': (base + timedelta(seconds=250)).isoformat()}
        self.assertEqual(V4['ledger_delta'](before, after, child, cap=2), after[-2:])
        after[0] = base + timedelta(seconds=30)
        with self.assertRaisesRegex(RuntimeError, 'ledger changed'):
            V4['ledger_delta'](before, after, child, cap=2)

    def test_locked_child_rejects_missing_or_wrong_stage_permit(self):
        permit = V4['Permit'](V4['ROOT'])
        with self.assertRaisesRegex(RuntimeError, 'permit missing'):
            LOCKED['first_page'](V4['ROOT'], 'firstpage-20261119-auto-0014',
                                 permit=permit)
        permit.active = True
        permit.stage = 'first-page-controller'
        with self.assertRaisesRegex(RuntimeError, 'permit missing'):
            LOCKED['detail'](V4['ROOT'], 'inc-20261119-0008', permit=permit)

    def test_failure_diagnostic_contains_types_not_url_or_exception_message(self):
        with tempfile.TemporaryDirectory() as folder:
            try:
                raise OSError('secret.example/path?token=private')
            except OSError as cause:
                try:
                    raise RuntimeError('cookie=secret') from cause
                except RuntimeError as error:
                    LOCKED['diagnostic'](Path(folder), 'run-1', 'first-page-controller',
                                         error)
            saved = list((Path(folder) / 'errors').glob('v4-*.json'))
            self.assertEqual(len(saved), 1)
            raw = saved[0].read_text(encoding='utf-8')
            item = json.loads(raw)
            self.assertEqual(item['causeType'], 'OSError')
            self.assertNotIn('secret.example', raw)
            self.assertNotIn('cookie=secret', raw)

    def test_nonreviewed_root_refuses_before_runner(self):
        with tempfile.TemporaryDirectory() as folder:
            called = []
            with self.assertRaisesRegex(RuntimeError, 'root differs'):
                V4['run_once'](Path(folder), first_runner=lambda *a, **k: called.append(1))
            self.assertEqual(called, [])

    def test_failed_first_child_blocks_without_starting_detail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            evidence = {'proofSha256': 'proof', 'proof': {
                'sourceSha256': {'hourlyLedger': hashlib.sha256(b'ledger').hexdigest()},
                'savedPageCount': 158, 'completedDetailCount': 40}}
            modules = {'fetcher': {'exclusive_run_lock': lambda _p: nullcontext()},
                       'tree': {'controller_lock': lambda _p: nullcontext()}}
            fake_v3 = {'modules': lambda: modules,
                       'verify_migration': lambda *_: ({}, 'old-proof'),
                       '_detail_cache': lambda *_: ({}, set(range(40))),
                       'FIRST_REL': Path('first')}
            fake_first = {'load_verified_seeds': lambda *_:
                          ({'seeds': []}, 'seed'),
                          'scan_cache': lambda *_:
                          {str(index): {} for index in range(158)}}
            statuses, children = [], []
            globals_ = V4['run_once'].__globals__
            replacement = {
                'ROOT': root, 'V3': fake_v3,
                'ATTEST': {'check': lambda *_: evidence,
                           'FIRST_SUCCESSOR': 'first-v4',
                           'DETAIL_SUCCESSOR': 'detail-v4',
                           'moment': lambda value: datetime.fromisoformat(value)},
                'FIRST': fake_first,
                'check': lambda *_a, **_k: {'proofSha256': 'proof'},
                'ledger_slots': lambda *_: (b'ledger', []),
                'safe_status': lambda _r, status, **_k:
                    statuses.append(dict(status)),
                'implementation': lambda: {'controller': 'same'},
            }
            def first(*_args, **_kwargs):
                children.append('first')
                return {'exitCode': 2, 'error': 'clock failed'}
            def detail(*_args, **_kwargs):
                children.append('detail')
                return {}
            with mock.patch.dict(globals_, replacement):
                result = V4['run_once'](root, first_runner=first,
                                        detail_runner=detail)
            self.assertEqual(result['phase'], 'blocked')
            self.assertEqual(children, ['first'])
            self.assertEqual(statuses[-1]['phase'], 'blocked')
            self.assertEqual(statuses[-1]['stage'], 'first-page-controller')

    def test_clean_grey_cycle_finishes_once_after_two_ledger_audits(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            base = datetime(2026, 11, 20, tzinfo=timezone.utc)
            first_slot = base + timedelta(seconds=60)
            detail_slot = base + timedelta(seconds=180)
            evidence = {'proofSha256': 'proof', 'proof': {
                'sourceSha256': {'hourlyLedger': hashlib.sha256(b'ledger').hexdigest()},
                'savedPageCount': 158, 'completedDetailCount': 40,
                'seedSha256': 'seed'}}
            first_status = {'runId': 'first-v4', 'phase': 'finished',
                            'exitCode': 1, 'error': None, 'requestsThisRun': 1,
                            'startedAtUtc': base.isoformat(),
                            'endedAtUtc': (base + timedelta(seconds=120)).isoformat(),
                            'newlySaved': 1}
            detail_status = {'runId': 'detail-v4', 'phase': 'finished',
                             'exitCode': 1, 'error': None, 'requestsThisRun': 1,
                             'rateLimited': False, 'newlySavedDetails': 1,
                             'startedAtUtc': (base + timedelta(seconds=120)).isoformat(),
                             'endedAtUtc': (base + timedelta(seconds=240)).isoformat()}
            modules = {'fetcher': {'exclusive_run_lock': lambda _p: nullcontext()},
                       'tree': {'controller_lock': lambda _p: nullcontext()}}
            fake_v3 = {'modules': lambda: modules,
                       'verify_migration': lambda *_: ({}, 'old-proof'),
                       '_detail_cache': lambda *_: ({}, set(range(40))),
                       'audit_detail_batch': lambda *_a, **_k: detail_status,
                       'FIRST_REL': Path('first'), 'DETAIL_REL': Path('detail')}
            fake_first = {'load_verified_seeds': lambda *_:
                          ({'seeds': []}, 'seed'),
                          'scan_cache': lambda *_:
                          {str(index): {} for index in range(158)},
                          'FETCHER': {'enforce_site_cooldown': lambda *_: None}}
            ledger = iter([(b'ledger', []), (b'ledger1', [first_slot]),
                           (b'ledger2', [first_slot, detail_slot])])
            stages = []
            def save_status(_root, status, *, first=False):
                path = root / 'batch-runs/interleave-v4.status.json'
                path.parent.mkdir(parents=True, exist_ok=True)
                if first and path.exists():
                    raise RuntimeError('status already exists')
                path.write_text(json.dumps(status), encoding='utf-8')
            def first(_root, _id, *, permit):
                stages.append(permit.stage)
                path = root / 'first/batch-runs/first-v4.status.json'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(first_status), encoding='utf-8')
                (root / 'first/manifest.json').write_bytes(b'first-manifest')
                return first_status
            def detail(_root, _id, *, permit):
                stages.append(permit.stage)
                path = root / 'detail/batch-runs/detail-v4.status.json'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(detail_status), encoding='utf-8')
                (root / 'detail/manifest.json').write_bytes(b'detail-manifest')
                return detail_status
            globals_ = V4['run_once'].__globals__
            replacement = {
                'ROOT': root, 'V3': fake_v3,
                'ATTEST': {'check': lambda *_: evidence,
                           'FIRST_SUCCESSOR': 'first-v4',
                           'DETAIL_SUCCESSOR': 'detail-v4',
                           'moment': lambda value: datetime.fromisoformat(value)},
                'FIRST': fake_first,
                'check': lambda *_a, **_k: {'proofSha256': 'proof'},
                'ledger_slots': lambda *_: next(ledger),
                'safe_status': save_status,
                'audit_first': lambda *_: (b'first-manifest', first_status),
                'old_sources_unchanged': lambda *_: None,
                'runtime_quiet': lambda *_: None,
                'require_stops_clear': lambda *_: None,
                'checkpoint': lambda *_: ('grey-0001.json', 'checkpoint-sha'),
                'implementation': lambda: {'controller': 'same'},
            }
            with mock.patch.dict(globals_, replacement):
                result = V4['run_once'](root, first_runner=first,
                                        detail_runner=detail)
                with self.assertRaisesRegex(RuntimeError, 'already started'):
                    V4['run_once'](root, first_runner=first, detail_runner=detail)
            self.assertEqual(result['phase'], 'finished', result)
            self.assertEqual(stages, ['first-page-controller',
                                      'incremental-detail-controller'])
            state = json.loads((root / 'batch-runs/interleave-v4.status.json').read_text())
            self.assertEqual(state['checkpointSha256'], 'checkpoint-sha')
            self.assertEqual(state['ledgerFinalSha256'], hashlib.sha256(b'ledger2').hexdigest())


if __name__ == '__main__':
    unittest.main()
