"""Offline V5 continuation contract; never sends official site requests."""

import base64
from contextlib import redirect_stdout
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-interleave-v5-continuation.py'


class V5ContinuationTests(unittest.TestCase):
    def module(self):
        self.assertTrue(SCRIPT.exists(), 'independent V5 continuation is missing')
        return runpy.run_path(str(SCRIPT), run_name='mca_v5_continuation_test')

    def test_cycle_one_only_recovers_details_and_never_reuses_0022(self):
        module = self.module()
        self.assertEqual(module['run_ids'](1),
                         (None, 'inc-20261119-0016'))
        self.assertEqual(module['run_ids'](2),
                         ('firstpage-20261119-auto-0023',
                          'inc-20261119-0017'))
        self.assertNotIn('firstpage-20261119-auto-0022',
                         str(module['run_ids'](2)))

    def test_capacity_requires_entire_serial_detail_reservation(self):
        module = self.module()
        now = datetime(2026, 11, 20, 1, 0, tzinfo=timezone.utc)
        recent = [now - timedelta(minutes=minute) for minute in range(59, 0, -1)]
        self.assertIsNone(module['capacity_plan'](
            recent, now, pending=3084, max_areas=1, max_ids=1,
            detail_only=True))
        self.assertEqual(module['capacity_plan'](
            [], now, pending=3084, max_areas=1, max_ids=1,
            detail_only=True)['detailRequestCap'], 6)
        later = module['capacity_plan'](
            [], now, pending=3084, max_areas=1, max_ids=1,
            detail_only=False)
        self.assertEqual(later['firstRequestCap'], 2)
        self.assertEqual(later['detailRequestCap'], 6)
        self.assertEqual(module['capacity_plan'](
            [], now, pending=3084, max_areas=19, max_ids=5,
            detail_only=False)['firstRequestCap'], 20)
        self.assertEqual(module['capacity_plan'](
            [], now, pending=3084, max_areas=19, max_ids=5,
            detail_only=False)['detailRequestCap'], 26)
        for areas, ids in ((20, 1), (1, 6)):
            with self.subTest(areas=areas, ids=ids):
                with self.assertRaises(ValueError):
                    module['capacity_plan'](
                        [], now, pending=3084, max_areas=areas,
                        max_ids=ids, detail_only=False)

    def test_runtime_requires_nine_disabled_tasks_and_no_collectors(self):
        module = self.module()
        tasks = {name: 'Disabled' for name in module['PROBE']['TASK_NAMES']}
        module['quiet_runtime']({'tasks': tasks, 'processes': []})
        with self.assertRaisesRegex(RuntimeError, 'task'):
            module['quiet_runtime']({'tasks': {**tasks, 'unknown': 'Disabled'},
                                     'processes': []})
        tasks[next(iter(tasks))] = 'Running'
        with self.assertRaisesRegex(RuntimeError, 'task'):
            module['quiet_runtime']({'tasks': tasks, 'processes': []})
        tasks[next(iter(tasks))] = 'Disabled'
        with self.assertRaisesRegex(RuntimeError, 'process'):
            module['quiet_runtime']({'tasks': tasks, 'processes': [{'pid': 42}]})

    def test_initial_check_starts_from_205_and_58_without_replaying_first_page(self):
        module = self.module()
        self.assertTrue('check' in module, 'read-only admission check missing')
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            proof = {'savedPageCount': 205, 'completedDetailCount': 58,
                     'seedSha256': 'seed', 'recoveryLedgerSha256':
                     hashlib.sha256(b'{}').hexdigest(),
                     'cycle7CheckpointSha256': 'prior',
                     'cycle7MirrorSnapshotSha256': 'snapshot',
                     'priorRequestSlots': 88, 'firstRequestSlots': 11,
                     'publishable': False}
            codes = [f'{i:04d}' for i in range(3289)]
            observations = dict.fromkeys(codes[:205], {'ok': True})
            v4 = dict(module['V4'])
            v4['source_audit'] = lambda _root: ({}, observations, 'seed', codes)
            v4['detail_audit'] = lambda *_args: ({}, set(range(58)), None)
            v4['ledger'] = lambda _root: (b'{}', [])
            v4['require_mirror_pointer'] = lambda *_args: None
            v3 = dict(v4['V3'])
            v3['modules'] = lambda: {}
            v4['V3'] = v3
            globals_ = module['check'].__globals__
            replacements = {
                'ROOT': root.resolve(), 'MIRROR': mirror.resolve(),
                'V4': v4,
                'load_proof': lambda *_args, **_kwargs: (proof, 'proof-sha'),
                'require_stop_and_cooldown': lambda *_args: None,
            }
            runtime = lambda: {'tasks': {name: 'Disabled' for name in
                                          module['PROBE']['TASK_NAMES']},
                               'processes': []}
            with mock.patch.dict(globals_, replacements):
                ready = module['check'](root, mirror=mirror, runtime=runtime,
                                        max_areas=1, max_ids=1)
            self.assertEqual(ready['phase'], 'ready')
            self.assertEqual((ready['priorSavedPageCount'],
                              ready['priorCompletedDetailCount']), (205, 58))
            self.assertIsNone(ready['firstRunId'])
            self.assertEqual(ready['detailRunId'], 'inc-20261119-0016')
            self.assertEqual(ready['firstRequestCap'], 0)
            self.assertEqual(ready['requestsSent'], 0)
            self.assertEqual(ready['cumulativeRequestSlots'], 99)

    def test_first_checkpoint_counts_old_ten_pages_only_once(self):
        module = self.module()
        self.assertTrue('freeze_cycle' in module,
                        'versioned checkpoint writer missing')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source_name = ('national-incremental-details-20261119/'
                           'details/x.json')
            source_file = root / source_name
            source_file.parent.mkdir(parents=True)
            source_file.write_bytes(b'raw detail')
            sources = {source_name: hashlib.sha256(b'raw detail').hexdigest()}
            ready = {'cycle': 1, 'attestationSha256': 'a' * 64,
                     'priorCheckpointSha256': 'b' * 64,
                     'priorSavedPageCount': 205,
                     'priorCompletedDetailCount': 58,
                     'firstRunId': None, 'detailRunId': 'inc-20261119-0016',
                     'firstRequestCap': 0, 'detailIdCap': 1,
                     'detailRequestCap': 6}
            detail = {'runId': ready['detailRunId'], 'phase': 'finished',
                      'exitCode': 1, 'error': None, 'rateLimited': False,
                      'newlySavedDetails': 1, 'completedDetailCount': 59,
                      'requestsThisRun': 3}
            raw = lambda value: module['canonical'](value)
            cp, digest = module['freeze_cycle'](
                root, ready, raw({'runId': 'firstpage-20261119-auto-0022'}),
                raw(detail), b'first', b'detail', b'ledger-before',
                b'ledger-before', b'ledger-after',
                sources, completed_detail_count=59,
                first_outcome='detail_recovery',
                implementation_sha={'new-controller': 'd' * 64})
            self.assertEqual(cp['savedPageCount'], 205)
            self.assertEqual(cp['newListPages'], 0)
            self.assertEqual(cp['newCompleteDetails'], 1)
            self.assertEqual(cp['requestSlots'], 3)
            self.assertEqual(cp['firstRunId'], None)
            self.assertEqual(module['sha'](
                module['cycle_paths'](root, 1)['checkpoint'].read_bytes()),
                digest)
            with self.assertRaises(FileExistsError):
                module['freeze_cycle'](
                    root, ready, raw({'runId': 'firstpage-20261119-auto-0022'}),
                    raw(detail), b'first', b'detail', b'ledger-before',
                    b'ledger-before', b'ledger-after',
                    sources,
                    completed_detail_count=59, first_outcome='detail_recovery',
                    implementation_sha={'new-controller': 'd' * 64})

    def test_history_reports_attested_baseline_without_claiming_a_v5_cycle(self):
        module = self.module()
        self.assertTrue('history' in module, 'independent history reader missing')
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            ready = {'phase': 'ready', 'cycle': 1,
                     'savedPageCount': 205, 'completedDetailCount': 58,
                     'cumulativeRequestSlots': 99,
                     'priorCheckpointSha256': 'a' * 64,
                     'priorMirrorSnapshotSha256': 'b' * 64}
            globals_ = module['history'].__globals__
            with mock.patch.dict(globals_, {'ROOT': root.resolve(),
                                            'MIRROR': mirror.resolve(),
                                            'check': lambda *_a, **_k: ready}):
                result = module['history'](root, mirror=mirror)
            self.assertEqual(result['phase'], 'verified_recovery_baseline')
            self.assertEqual(result['completedCycles'], 0)
            self.assertEqual(result['cumulativeRequestSlots'], 99)
            self.assertEqual(result['checkpointSha256'], 'a' * 64)
            self.assertEqual(result['mirrorSnapshotSha256'], 'b' * 64)
            self.assertEqual(result['requestsSent'], 0)

    def test_read_only_cli_outputs_one_structured_line(self):
        module = self.module()
        self.assertTrue('main' in module, 'V5 CLI missing')
        expected = module['report'](
            'ready', cycle=1, savedPageCount=205, completedDetailCount=58,
            cumulativeRequestSlots=99,
            priorCheckpointSha256='a' * 64, requestsSent=0)
        globals_ = module['main'].__globals__
        output = io.StringIO()
        with (mock.patch.dict(globals_, {'check': lambda *_a, **_k: expected}),
              redirect_stdout(output)):
            code = module['main'](['--check', '--max-areas', '10',
                                   '--max-ids', '5'])
        self.assertEqual(code, 0)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertEqual(json.loads(output.getvalue()), expected)

    def test_later_cycle_can_freeze_new_page_with_zero_complete_new_details(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            name = 'national-area-first-pages-20261119/area-0001/pages/00001.json'
            raw_page = b'raw page'
            path = root / name
            path.parent.mkdir(parents=True)
            path.write_bytes(raw_page)
            ready = {'cycle': 2, 'attestationSha256': 'a' * 64,
                     'priorCheckpointSha256': 'b' * 64,
                     'priorSavedPageCount': 205,
                     'priorCompletedDetailCount': 59,
                     'firstRunId': 'firstpage-20261119-auto-0023',
                     'detailRunId': 'inc-20261119-0017',
                     'firstAreaCap': 1, 'firstRequestCap': 2,
                     'detailIdCap': 1, 'detailRequestCap': 6}
            first = {'runId': ready['firstRunId'], 'phase': 'finished',
                     'exitCode': 1, 'error': None, 'rateLimited': False,
                     'newlySaved': 1, 'requestsThisRun': 2}
            detail = {'runId': ready['detailRunId'], 'phase': 'finished',
                      'exitCode': 0, 'error': None, 'rateLimited': False,
                      'newlySavedDetails': 0, 'completedDetailCount': 59,
                      'requestsThisRun': 0}
            cp, _digest = module['freeze_cycle'](
                root, ready, module['canonical'](first),
                module['canonical'](detail), b'first', b'detail',
                b'ledger-before', b'ledger-first', b'ledger-first',
                {name: hashlib.sha256(raw_page).hexdigest()},
                completed_detail_count=59, first_outcome='partial',
                detail_queue_complete=True,
                implementation_sha={'new-controller': 'd' * 64})
            self.assertEqual((cp['newListPages'], cp['newCompleteDetails'],
                              cp['requestSlots']), (1, 0, 2))

    def test_history_rejects_a_tampered_v5_checkpoint_before_success(self):
        module = self.module()
        self.assertTrue('verify_history' in module,
                        'checkpoint history verifier missing')
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            paths = module['cycle_paths'](root, 1)
            paths['checkpoint'].parent.mkdir(parents=True)
            paths['checkpoint'].write_bytes(b'{"kind":"wrong"}\n')
            status = {'phase': 'waiting', 'completedCycles': 1,
                      'attestationSha256': 'a' * 64,
                      'implementationSha256': {'new-controller': 'b' * 64},
                      'nationalComplete': False,
                      'snapshotVerified': False, 'publishable': False}
            (root / module['STATUS_REL']).write_bytes(module['canonical'](status))
            proof = {'savedPageCount': 205, 'completedDetailCount': 58,
                     'cycle7CheckpointSha256': 'c' * 64,
                     'cycle7MirrorSnapshotSha256': 'd' * 64,
                     'recoveryLedgerSha256': 'e' * 64,
                     'priorRequestSlots': 88, 'firstRequestSlots': 11,
                     'addedPageSha256': {}}
            with mock.patch.dict(module['verify_history'].__globals__,
                                 {'implementation': lambda: status['implementationSha256']}):
                with self.assertRaisesRegex(RuntimeError, 'checkpoint'):
                    module['verify_history'](root, mirror, proof,
                                             'a' * 64, status)

    def test_cycle_one_detail_failure_blocks_without_first_page_request(self):
        module = self.module()
        self.assertTrue('run_once' in module, 'bounded V5 runner missing')
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            codes = [f'{i:04d}' for i in range(3289)]
            observations = dict.fromkeys(codes[:205], {'ok': True})
            ledger_raw = module['canonical']({'requestStartedAtUtc': []})
            first_raw = module['canonical'](
                {'runId': 'firstpage-20261119-auto-0022'})
            first_status = (root / module['FIRST_REL'] / 'batch-runs' /
                            'firstpage-20261119-auto-0022.status.json')
            first_status.parent.mkdir(parents=True)
            first_status.write_bytes(first_raw)
            first_manifest = root / module['FIRST_REL'] / 'manifest.json'
            first_manifest.write_bytes(b'{}')
            detail_manifest = root / module['DETAIL_REL'] / 'manifest.json'
            detail_manifest.parent.mkdir(parents=True)
            detail_manifest.write_bytes(b'{}')
            (root / 'hourly-request-budget.json').write_bytes(ledger_raw)
            ready = module['report'](
                'ready', cycle=1, attestationSha256='a' * 64,
                priorCheckpointSha256='b' * 64,
                priorSavedPageCount=205, priorCompletedDetailCount=58,
                savedPageCount=205, completedDetailCount=58,
                cumulativeRequestSlots=99, firstRunId=None,
                detailRunId='inc-20261119-0016', seedSha256='seed',
                firstAreaCap=0, firstRequestCap=0,
                detailIdCap=1, detailRequestCap=6, available=60,
                requestsSent=0)
            proof = {'firstPageRunId': 'firstpage-20261119-auto-0022',
                     'firstPageStatusSha256': module['sha'](first_raw),
                     'firstPageStatusRawBase64':
                     base64.b64encode(first_raw).decode('ascii'),
                     'firstManifestSha256': module['sha'](b'{}'),
                     'recoveryLedgerSha256': module['sha'](ledger_raw)}
            v4 = dict(module['V4'])
            v3 = dict(v4['V3'])
            v3['modules'] = lambda: {
                'fetcher': {'exclusive_run_lock': lambda _path: nullcontext()},
                'tree': {'controller_lock': lambda _path: nullcontext()}}
            v4['V3'] = v3
            v4['source_audit'] = lambda _root: ({}, observations, 'seed', codes)
            v4['detail_audit'] = lambda *_a, **_k: ({}, set(range(58)), None)
            v4['source_hashes'] = lambda _root: {}
            v4['ledger'] = lambda _root: (ledger_raw, [])
            calls = []

            def no_first(*_a, **_k):
                calls.append('first')
                raise AssertionError('cycle 8 first pages were replayed')

            def fail_detail(*_a, **_k):
                calls.append('detail')
                raise RuntimeError('synthetic detail failure')

            globals_ = module['run_once'].__globals__
            with mock.patch.dict(globals_, {
                    'ROOT': root.resolve(), 'MIRROR': mirror.resolve(),
                    'V4': v4,
                    'check': lambda *_a, **_k: ready,
                    'load_proof': lambda *_a, **_k: (proof, 'a' * 64),
                    'require_stop_and_cooldown': lambda *_a: None}):
                result = module['run_once'](
                    root, mirror=mirror,
                    runtime=lambda: {
                        'tasks': {name: 'Disabled' for name in
                                  module['PROBE']['TASK_NAMES']},
                        'processes': []},
                    max_areas=1, max_ids=1,
                    first_runner=no_first, detail_runner=fail_detail)
            self.assertEqual(calls, ['detail'], result)
            self.assertEqual(result['phase'], 'blocked')
            self.assertIsNone(result['requestsSent'])
            self.assertEqual(json.loads((root / module['STATUS_REL']).read_bytes())
                             ['phase'], 'blocked')

    def test_success_report_matches_scheduler_request_slot_contract(self):
        module = self.module()
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            proof_path = Path(folder) / 'attestation.json'
            proof_path.write_bytes(b'attested')
            proof_sha = module['sha'](b'attested')
            codes = [f'{i:04d}' for i in range(3289)]
            observations = dict.fromkeys(codes[:205], {'ok': True})
            first_raw = module['canonical'](
                {'runId': 'firstpage-20261119-auto-0022'})
            first_path = (root / module['FIRST_REL'] / 'batch-runs' /
                          'firstpage-20261119-auto-0022.status.json')
            first_path.parent.mkdir(parents=True)
            first_path.write_bytes(first_raw)
            (root / module['FIRST_REL'] / 'manifest.json').write_bytes(b'{}')
            detail_dir = root / module['DETAIL_REL']
            detail_dir.mkdir()
            (detail_dir / 'manifest.json').write_bytes(b'{}')
            source_name = (module['DETAIL_REL'] / 'details/x.json').as_posix()
            source_file = root / source_name
            source_sha = module['sha'](b'{"raw":true}\n')
            ledger = root / 'hourly-request-budget.json'
            ledger.write_bytes(module['canonical']({'requestStartedAtUtc': []}))
            ready = module['report'](
                'ready', cycle=1, attestationSha256=proof_sha,
                priorCheckpointSha256='b' * 64,
                priorMirrorSnapshotSha256='c' * 64,
                priorSavedPageCount=205, priorCompletedDetailCount=58,
                savedPageCount=205, completedDetailCount=58,
                cumulativeRequestSlots=99, firstRunId=None,
                detailRunId='inc-20261119-0016', seedSha256='seed',
                firstAreaCap=0, firstRequestCap=0,
                detailIdCap=1, detailRequestCap=6, available=60,
                requestsSent=0)
            proof = {'firstPageRunId': 'firstpage-20261119-auto-0022',
                     'firstPageStatusSha256': module['sha'](first_raw),
                     'firstManifestSha256': module['sha'](b'{}'),
                     'v4BlockedStatusSha256': 'e' * 64}
            v4 = dict(module['V4'])
            v3 = dict(v4['V3'])
            v3['modules'] = lambda: {
                'fetcher': {'exclusive_run_lock': lambda _path: nullcontext()},
                'tree': {'controller_lock': lambda _path: nullcontext()}}
            v4['V3'] = v3
            v4['source_audit'] = lambda _root: ({}, observations, 'seed', codes)
            v4['source_hashes'] = lambda _root: (
                {source_name: source_sha} if source_file.exists() else {})

            def detail_audit(*_args, **kwargs):
                if source_file.exists():
                    status = json.loads((detail_dir / 'batch-runs' /
                        'inc-20261119-0016.status.json').read_bytes())
                    return ({'items': [{'institutionId': 'x'}],
                             'uniqueIdCount': 59},
                            set(range(58)) | {'x'},
                            status if kwargs.get('run_id') else None)
                return ({'items': [{'institutionId': 'x'}],
                         'uniqueIdCount': 59}, set(range(58)), None)

            v4['detail_audit'] = detail_audit

            def ledger_read(_root):
                raw = ledger.read_bytes()
                slots = [datetime.fromisoformat(item) for item in
                         json.loads(raw)['requestStartedAtUtc']]
                return raw, slots

            v4['ledger'] = ledger_read
            v4['require_mirror_pointer'] = lambda *_args: None
            def snapshot_source(_root, _mirror, _sha, required, **_kwargs):
                return {'fileCount': len(required),
                        'files': [{'sourceRelativePath': name,
                                   'sha256': digest}
                                  for name, digest in required.items()]}

            v4['snapshot_source'] = snapshot_source

            def detail_runner(_root, run_id, **_kwargs):
                source_file.parent.mkdir(parents=True)
                source_file.write_bytes(b'{"raw":true}\n')
                now = datetime.now(timezone.utc)
                started = now - timedelta(seconds=1)
                ended = now + timedelta(seconds=1)
                slots = [(now + timedelta(milliseconds=i)).isoformat()
                         for i in range(3)]
                ledger.write_bytes(module['canonical'](
                    {'requestStartedAtUtc': slots}))
                status = {'runId': run_id, 'phase': 'finished',
                          'startedAtUtc': started.isoformat(),
                          'endedAtUtc': ended.isoformat(),
                          'exitCode': 1, 'error': None, 'rateLimited': False,
                          'newlySavedDetails': 1,
                          'completedDetailCount': 59,
                          'requestsThisRun': 3}
                status_path = detail_dir / 'batch-runs' / (run_id + '.status.json')
                status_path.parent.mkdir(parents=True)
                status_path.write_bytes(module['canonical'](status))
                (detail_dir / 'manifest.json').write_bytes(b'{"done":1}\n')
                return status

            def verify(_root, _mirror, _proof, _sha, waiting):
                return {'checkpointSha256': waiting['checkpointSha256'],
                        'mirrorSnapshotSha256': 'd' * 64}

            globals_ = module['run_once'].__globals__
            with mock.patch.dict(globals_, {
                    'ROOT': root.resolve(), 'MIRROR': mirror.resolve(),
                    'ATTEST_PATH': proof_path, 'V4': v4,
                    'check': lambda *_a, **_k: ready,
                    'load_proof': lambda *_a, **_k: (proof, proof_sha),
                    'require_stop_and_cooldown': lambda *_a: None,
                    'verify_history': verify}):
                result = module['run_once'](
                    root, mirror=mirror,
                    runtime=lambda: {
                        'tasks': {name: 'Disabled' for name in
                                  module['PROBE']['TASK_NAMES']},
                        'processes': []},
                    max_areas=1, max_ids=1,
                    first_runner=lambda *_a, **_k: self.fail('first replay'),
                    detail_runner=detail_runner,
                    mirror_sync=lambda *_a: 'd' * 64)
            self.assertEqual(result['phase'], 'waiting', result)
            self.assertEqual(result['requestSlots'], 3)
            self.assertEqual(result['requestsSent'], 3)
            self.assertEqual(result['cumulativeRequestSlots'], 102)
    def test_cycle_one_frozen_mirror_receipt_replays_without_site_io(self):
        module = self.module()
        canonical, sha = module['canonical'], module['sha']
        with tempfile.TemporaryDirectory() as folder:
            root, mirror = Path(folder) / 'source', Path(folder) / 'mirror'
            root.mkdir()
            mirror.mkdir()
            first_id, detail_id = 'firstpage-20261119-auto-0022', 'inc-20261119-0016'
            first_raw = canonical({'runId': first_id})
            first_path = root / module['FIRST_REL'] / 'batch-runs' / (first_id + '.status.json')
            first_path.parent.mkdir(parents=True)
            first_path.write_bytes(first_raw)
            first_manifest = canonical({'savedPageCount': 205})
            (root / module['FIRST_REL'] / 'manifest.json').write_bytes(first_manifest)
            detail_manifest = canonical({'completedDetailCount': 59})
            detail_path = root / module['DETAIL_REL'] / 'batch-runs' / (detail_id + '.status.json')
            detail_path.parent.mkdir(parents=True)
            started = datetime(2026, 11, 20, tzinfo=timezone.utc)
            slots = [(started + timedelta(seconds=second)).isoformat()
                     for second in (1, 2, 3)]
            detail_raw = canonical({
                'runId': detail_id, 'phase': 'finished', 'exitCode': 1,
                'error': None, 'rateLimited': False, 'newlySavedDetails': 1,
                'completedDetailCount': 59, 'requestsThisRun': 3,
                'startedAtUtc': started.isoformat(),
                'endedAtUtc': (started + timedelta(seconds=4)).isoformat()})
            detail_path.write_bytes(detail_raw)
            (root / module['DETAIL_REL'] / 'manifest.json').write_bytes(detail_manifest)
            ledger_before = canonical({'requestStartedAtUtc': []})
            ledger_final = canonical({'requestStartedAtUtc': slots})
            (root / 'hourly-request-budget.json').write_bytes(ledger_final)
            v4_status = canonical({'phase': 'blocked'})
            v4_status_path = root / module['V4']['STATUS_REL']
            v4_status_path.parent.mkdir(parents=True, exist_ok=True)
            v4_status_path.write_bytes(v4_status)
            added_name = (module['DETAIL_REL'] / 'details/x.json').as_posix()
            added_path = root / added_name
            added_path.parent.mkdir(parents=True, exist_ok=True)
            added_raw = canonical({'institutionId': 'x'})
            added_path.write_bytes(added_raw)

            def snapshot_for(files):
                snapshot = {'schemaVersion': 1, 'sourceRoot': str(root.resolve()),
                            'sourceInventoryStable': True, 'publishable': False,
                            'rawBodyCounts': {'rawBodiesInvalid': 0},
                            'fileCount': len(files), 'files': files}
                snapshot_raw = canonical(snapshot)
                digest = sha(snapshot_raw)
                path = mirror / 'snapshots' / (digest + '.json')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(snapshot_raw)
                return digest

            baseline_sha = snapshot_for([])
            proof_sha = 'a' * 64
            pinned_implementation = module['implementation']()
            proof = {
                'cycle7CheckpointSha256': 'b' * 64,
                'cycle7MirrorSnapshotSha256': baseline_sha,
                'priorRequestSlots': 88, 'firstRequestSlots': 11,
                'recoveryLedgerSha256': sha(ledger_before),
                'firstPageRunId': first_id,
                'firstPageStatusSha256': sha(first_raw),
                'firstPageStatusRawBase64': base64.b64encode(first_raw).decode('ascii'),
                'firstManifestSha256': sha(first_manifest),
                'v4BlockedStatusSha256': sha(v4_status),
                'addedPageSha256': {}}
            ready = {'cycle': 1, 'attestationSha256': proof_sha,
                     'priorCheckpointSha256': proof['cycle7CheckpointSha256'],
                     'priorSavedPageCount': 205, 'priorCompletedDetailCount': 58,
                     'firstRunId': None, 'detailRunId': detail_id,
                     'firstRequestCap': 0, 'detailIdCap': 1,
                     'detailRequestCap': 6}
            checkpoint, checkpoint_sha = module['freeze_cycle'](
                root, ready, first_raw, detail_raw, first_manifest,
                detail_manifest, ledger_before, ledger_before, ledger_final,
                {added_name: sha(added_raw)}, completed_detail_count=59,
                first_outcome='detail_recovery',
                implementation_sha=pinned_implementation)
            paths = module['cycle_paths'](root, 1)
            waiting = module['report'](
                'waiting', attestationSha256=proof_sha,
                implementationSha256=pinned_implementation,
                completedCycles=1, checkpointName=paths['checkpoint'].name,
                checkpointSha256=checkpoint_sha,
                mirrorReceiptName=paths['mirrorReceipt'].name,
                savedPageCount=205, completedDetailCount=59,
                cumulativeRequestSlots=102)
            waiting_raw = canonical(waiting)
            status_path = root / module['STATUS_REL']
            status_path.write_bytes(waiting_raw)
            paths['waitingStatus'].write_bytes(waiting_raw)
            required = module['mirror_required'](
                root, ready, checkpoint, checkpoint_sha, sha(waiting_raw), proof)
            files = []
            for relative in module['V4']['SYNC']['inventory'](root):
                source_raw = (root / relative).read_bytes()
                digest = sha(source_raw)
                object_path = (mirror / 'objects' / digest[:2] /
                               (digest + relative.suffix.lower()))
                object_path.parent.mkdir(parents=True, exist_ok=True)
                if not object_path.exists():
                    object_path.write_bytes(source_raw)
                files.append({
                    'sourceRelativePath': relative.as_posix(),
                    'sha256': digest, 'bytes': len(source_raw),
                    'category': module['V4']['SYNC']['category'](relative),
                    'objectRelativePath': object_path.relative_to(mirror).as_posix()})
            snapshot_sha = snapshot_for(files)
            (mirror / 'latest.json').write_bytes(canonical(
                {'schemaVersion': 1, 'snapshotSha256': snapshot_sha}))
            index = {row['sourceRelativePath']: row['sha256'] for row in files}
            receipt = {
                'schemaVersion': 1, 'kind': 'mca-v5-continuation-mirror-receipt',
                'cycleNumber': 1, 'checkpointSha256': checkpoint_sha,
                'waitingStatusSha256': sha(waiting_raw),
                'mirrorSnapshotSha256': snapshot_sha,
                'sourceInventorySha256': sha(canonical(dict(sorted(index.items())))),
                'cumulativeRequestSlots': 102, 'publishable': False}
            paths['mirrorReceipt'].write_bytes(canonical(receipt))
            self.assertEqual({key: index[key] for key in required}, required)
            replayed = module['verify_history'](root, mirror, proof, proof_sha, waiting)
            self.assertEqual(replayed['completedCycles'], 1)
            self.assertEqual(replayed['checkpointSha256'], checkpoint_sha)
            self.assertEqual(replayed['mirrorSnapshotSha256'], snapshot_sha)
            self.assertEqual((replayed['savedPageCount'],
                              replayed['completedDetailCount'],
                              replayed['cumulativeRequestSlots']), (205, 59, 102))
            added_object = next(
                mirror / row['objectRelativePath'] for row in files
                if row['sourceRelativePath'] == added_name)
            added_object.write_bytes(b'corrupted mirror object')
            with self.assertRaisesRegex(RuntimeError, 'mirror object'):
                module['verify_history'](root, mirror, proof, proof_sha, waiting)


if __name__ == '__main__':
    unittest.main()
