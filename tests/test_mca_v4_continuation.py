"""Offline continuation behavior; never launches the official collector."""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
CONTROLLER = runpy.run_path(
    str(PROJECT / 'scripts/run-mca-interleave-v4-continuation.py'),
    run_name='test_mca_v4_continuation')


class ContinuationRulesTests(unittest.TestCase):
    def test_mirror_latest_pointer_must_match_reviewed_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            mirror = Path(folder)
            latest = mirror / 'latest.json'
            latest.write_bytes(CONTROLLER['canonical'](
                {'schemaVersion': 1, 'snapshotSha256': 'a' * 64}))
            CONTROLLER['require_mirror_pointer'](mirror, 'a' * 64)
            with self.assertRaisesRegex(RuntimeError, 'pointer'):
                CONTROLLER['require_mirror_pointer'](mirror, 'b' * 64)

    def test_first_admission_checks_grey_mirror_latest_pointer(self):
        with tempfile.TemporaryDirectory() as folder:
            root = (Path(folder) / 'source').resolve()
            mirror = (Path(folder) / 'mirror').resolve()
            root.mkdir()
            mirror.mkdir()
            first_rel = Path('national-area-first-pages-20261119')
            detail_rel = Path('national-incremental-details-20261119')
            for relative in (first_rel / 'manifest.json',
                             detail_rel / 'manifest.json',
                             Path('hourly-request-budget.json')):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'{}')
            digest = hashlib.sha256(b'{}').hexdigest()
            first_id, detail_id = CONTROLLER['run_ids'](1)
            proof = {'kind': 'mca-v4-grey-continuation-handoff',
                     'savedPageCount': 159, 'completedDetailCount': 41,
                     'nextFirstRunId': first_id, 'nextDetailRunId': detail_id,
                     'publishable': False, 'mirrorSnapshotSha256': 'a' * 64,
                     'greyCheckpointSha256': 'checkpoint',
                     'firstManifestSha256': digest,
                     'detailManifestSha256': digest, 'ledgerSha256': digest}
            ordered = [f'{index:04d}' for index in range(3289)]
            globals_ = CONTROLLER['check'].__globals__
            replacement = {
                'ROOT': root, 'MIRROR': mirror,
                'HANDOFF': {'check': lambda *_a, **_k:
                            {'proofSha256': 'proof', 'proof': proof}},
                'V3': {'FIRST_REL': first_rel, 'DETAIL_REL': detail_rel,
                       'modules': lambda: {}},
                'quiet_runtime': lambda *_: None,
                'require_stop_and_cooldown': lambda *_: None,
                'verify_grey_originals': lambda *_: None,
                'source_audit': lambda *_: ({}, dict.fromkeys(ordered[:159]),
                                            'seed', ordered),
                'detail_audit': lambda *_a, **_k: ({}, set(range(41)), None),
                'ledger': lambda *_: (b'{}', []),
            }
            pointer = mirror / 'latest.json'
            pointer.write_bytes(CONTROLLER['canonical'](
                {'schemaVersion': 1, 'snapshotSha256': 'a' * 64}))
            with mock.patch.dict(globals_, replacement):
                self.assertEqual(CONTROLLER['check'](root, mirror=mirror,
                                                    runtime=lambda: {})['phase'],
                                 'ready')
                pointer.write_bytes(CONTROLLER['canonical'](
                    {'schemaVersion': 1, 'snapshotSha256': 'b' * 64}))
                with self.assertRaisesRegex(RuntimeError, 'pointer'):
                    CONTROLLER['check'](root, mirror=mirror,
                                        runtime=lambda: {})

    def test_implementation_hash_covers_request_budget_and_mirror_dependencies(self):
        hashes = CONTROLLER['implementation']()
        for name in ('fetch-mca-institutions.py',
                     'collect-mca-area-first-pages.py',
                     'collect-mca-incremental-details.py',
                     'fetch-mca-detail-expiry-v3.py',
                     'sync-mca-newdata.py'):
            self.assertIn(name, hashes)
            self.assertEqual(len(hashes[name]), 64)

    def test_history_boundary_requires_continuous_ledger_and_real_terminal(self):
        cp = {'firstOutcome': 'partial', 'savedPageCount': 160}
        first = {'exitCode': 1, 'pendingAreas': 3129}
        waiting = {'phase': 'waiting'}
        validate = CONTROLLER['validate_cycle_boundary']
        validate(cp, first, waiting, ledger_before='a',
                 expected_prior_ledger='a', is_last=True)
        with self.assertRaisesRegex(RuntimeError, 'ledger'):
            validate(cp, first, waiting, ledger_before='b',
                     expected_prior_ledger='a', is_last=True)
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            validate(cp, first, {'phase': 'first_pages_complete'},
                     ledger_before='a', expected_prior_ledger='a',
                     is_last=True)
        terminal = {'firstOutcome': 'complete', 'savedPageCount': 3289}
        validate(terminal, {'exitCode': 0, 'pendingAreas': 0},
                 {'phase': 'first_pages_complete'}, ledger_before='a',
                 expected_prior_ledger='a', is_last=True)

    def test_twenty_slot_clean_yield_keeps_nineteen_new_pages(self):
        seeds = [f'{index:04d}' for index in range(3289)]
        status = {'phase': 'finished', 'runId': 'first-v4',
                  'exitCode': 1, 'error': None, 'rateLimited': False,
                  'sourceSeedSha256': 'seed', 'seedCount': 3289,
                  'reusedCache': 0, 'attemptedAreas': 20,
                  'requestBudgetReached': True, 'newlySaved': 19,
                  'pendingAreas': 3270, 'lastAreaCode': seeds[19],
                  'requestsThisRun': 20}
        self.assertEqual(CONTROLLER['validate_first_progress'](
            status, [], seeds[:19], seeds, run_id='first-v4',
            seed_sha='seed', max_areas=20, max_requests=20), 'partial')

    def test_full_mirror_audit_rejects_unlisted_or_corrupt_object(self):
        with tempfile.TemporaryDirectory() as folder:
            root = (Path(folder) / 'source').resolve()
            mirror = (Path(folder) / 'mirror').resolve()
            root.mkdir()
            relative = 'raw.json'
            raw = b'{}'
            (root / relative).write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            object_relative = f'objects/{digest[:2]}/{digest}.json'
            object_path = mirror / object_relative
            object_path.parent.mkdir(parents=True)
            object_path.write_bytes(raw)
            snapshot = {'sourceRoot': str(root), 'sourceInventoryStable': True,
                        'publishable': False, 'rawBodyCounts': {'rawBodiesInvalid': 0},
                        'fileCount': 1, 'files': [
                            {'sourceRelativePath': relative, 'sha256': digest,
                             'objectRelativePath': object_relative, 'bytes': len(raw)}]}
            snapshot_raw = CONTROLLER['canonical'](snapshot)
            snapshot_sha = hashlib.sha256(snapshot_raw).hexdigest()
            snapshot_path = mirror / 'snapshots' / (snapshot_sha + '.json')
            snapshot_path.parent.mkdir(parents=True)
            snapshot_path.write_bytes(snapshot_raw)
            CONTROLLER['snapshot_source'](root, mirror, snapshot_sha,
                                          {relative: digest}, complete=True)
            object_path.write_bytes(b'altered')
            with self.assertRaisesRegex(RuntimeError, 'mirror'):
                CONTROLLER['snapshot_source'](root, mirror, snapshot_sha,
                                              {relative: digest}, complete=True)

    def test_grey_snapshot_binds_existing_detail_originals_to_root(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            relative = 'national-incremental-details-20261119/details/OLD.json'
            path = root / relative
            path.parent.mkdir(parents=True)
            path.write_bytes(b'original detail bytes')
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            fake = {'MUTABLE': {'national-area-first-pages-20261119/manifest.json'},
                    'snapshot_inventory': lambda *_args, **_kwargs:
                    ({}, {relative: expected,
                          'national-area-first-pages-20261119/manifest.json': '0' * 64})}
            globals_ = CONTROLLER['verify_grey_originals'].__globals__
            with mock.patch.dict(globals_, {'HANDOFF': fake}):
                CONTROLLER['verify_grey_originals'](root, root, 'a' * 64)
                path.write_bytes(b'self-consistent but altered detail')
                with self.assertRaisesRegex(RuntimeError, 'grey.*source'):
                    CONTROLLER['verify_grey_originals'](root, root, 'a' * 64)

    def test_new_source_inventory_freezes_partial_endpoint_and_binding(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            before = CONTROLLER['source_hashes'](root)
            entries = {
                'national-area-first-pages-20261119/area-123/pages/00001.json': b'page',
                'national-incremental-details-20261119/sources/ID.json': b'binding',
                'national-incremental-details-20261119/detail-checkpoints/ID/orgBaseDetail.json': b'one endpoint',
            }
            for name, raw in entries.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            added = CONTROLLER['added_source_hashes'](
                root, before, ['123'], {'ID'})
            self.assertEqual(set(added), set(entries))
            previous = CONTROLLER['source_hashes'](root)
            (root / next(iter(entries))).write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError, 'source.*changed'):
                CONTROLLER['added_source_hashes'](root, previous, [], {'ID'})

    def test_mirror_required_binds_live_manifests_and_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ready = {'cycle': 1, 'firstRunId': 'firstpage-20261119-auto-0015',
                     'detailRunId': 'inc-20261119-0009'}
            cp = {'fileSha256': {key: key * 4 for key in
                  ('firstStatus', 'detailStatus', 'firstManifest',
                   'detailManifest', 'ledgerBefore', 'ledgerFirst',
                   'ledgerFinal')}, 'addedSourceSha256': {'new': 'newsha'}}
            required = CONTROLLER['mirror_required'](root, ready, cp,
                'checkpoint', 'waiting')
            self.assertEqual(required['national-area-first-pages-20261119/manifest.json'],
                             cp['fileSha256']['firstManifest'])
            self.assertEqual(required['national-incremental-details-20261119/manifest.json'],
                             cp['fileSha256']['detailManifest'])
            self.assertEqual(required['hourly-request-budget.json'],
                             cp['fileSha256']['ledgerFinal'])

    def test_default_small_batch_reserves_head_and_detail_capacity(self):
        now = datetime(2026, 11, 20, tzinfo=timezone.utc)
        plan = CONTROLLER['capacity_plan']([], now, pending=3130,
                                           max_areas=1, max_ids=1)
        self.assertEqual(plan['firstRequestCap'], 2)
        self.assertEqual(plan['detailRequestCap'], 6)
        self.assertEqual(plan['firstAreaCap'], 1)
        self.assertEqual(plan['detailIdCap'], 1)
        almost_full = [now - timedelta(minutes=10) + timedelta(seconds=n)
                       for n in range(53)]
        self.assertIsNone(CONTROLLER['capacity_plan'](
            almost_full, now, pending=3130, max_areas=1, max_ids=1))

    def test_first_page_exit_zero_only_at_all_seed_codes(self):
        seeds = ['a', 'b', 'c']
        before = ['a', 'b']
        finished = {'phase': 'finished', 'runId': 'first-v4',
                    'exitCode': 0, 'error': None, 'rateLimited': False,
                    'sourceSeedSha256': 'seed', 'seedCount': 3,
                    'reusedCache': 2, 'attemptedAreas': 1,
                    'newlySaved': 1, 'pendingAreas': 0,
                    'lastAreaCode': 'c', 'requestsThisRun': 2}
        state = CONTROLLER['validate_first_progress'](
            finished, before, ['a', 'b', 'c'], seeds,
            run_id='first-v4', seed_sha='seed', max_areas=1,
            max_requests=2)
        self.assertEqual(state, 'complete')
        early = {**finished, 'reusedCache': 1, 'pendingAreas': 1,
                 'lastAreaCode': 'b'}
        with self.assertRaisesRegex(RuntimeError, 'terminal'):
            CONTROLLER['validate_first_progress'](
                early, ['a'], ['a', 'b'], seeds,
                run_id='first-v4', seed_sha='seed', max_areas=1,
                max_requests=2)
        failed = {**finished, 'exitCode': 2, 'error': 'HTTP 429',
                  'rateLimited': True}
        with self.assertRaises(RuntimeError):
            CONTROLLER['validate_first_progress'](
                failed, before, ['a', 'b', 'c'], seeds,
                run_id='first-v4', seed_sha='seed', max_areas=1,
                max_requests=2)

    def test_mirror_requires_waiting_status_and_checkpoint(self):
        required = {'batch-runs/interleave-v4-continuation.status.json': 'a' * 64,
                    'batch-runs/interleave-v4-continuation-checkpoints/cycle-0001.json':
                    'b' * 64}
        snapshot = {'sourceInventoryStable': True, 'publishable': False,
                    'rawBodyCounts': {'rawBodiesInvalid': 0},
                    'files': [{'sourceRelativePath': name, 'sha256': sha}
                              for name, sha in required.items()]}
        CONTROLLER['confirm_mirror'](snapshot, required)
        snapshot['files'][0]['sha256'] = 'c' * 64
        with self.assertRaisesRegex(RuntimeError, 'mirror'):
            CONTROLLER['confirm_mirror'](snapshot, required)


class OfflineCycleTests(unittest.TestCase):
    def cycle(self, *, first_failure=False, mirror_failure=False,
              zero_detail=False):
        with tempfile.TemporaryDirectory() as folder:
            root = (Path(folder) / 'source').resolve()
            mirror = (Path(folder) / 'mirror').resolve()
            root.mkdir()
            now = datetime.now(timezone.utc)
            slots = [now - timedelta(minutes=8), now - timedelta(minutes=7),
                     now - timedelta(minutes=6), now - timedelta(minutes=5)]
            ledger_states = [[], slots[:2], slots]
            ledger_calls = iter(ledger_states)
            observations = {'A': {'source': 'old'}}
            completed = set()
            children = []
            first_dir = root / 'national-area-first-pages-20261119'
            detail_dir = root / 'national-incremental-details-20261119'
            first_id, detail_id = CONTROLLER['run_ids'](1)
            ready = {'phase': 'ready', 'cycle': 1, 'firstRunId': first_id,
                     'detailRunId': detail_id, 'handoffProofSha256': 'proof',
                     'priorCheckpointSha256': 'grey', 'priorSavedPageCount': 1,
                     'priorCompletedDetailCount': 0, 'firstAreaCap': 1,
                     'firstRequestCap': 2, 'detailIdCap': 1,
                     'detailRequestCap': 6, 'seedSha256': 'seed'}
            first_status = {
                'runId': first_id, 'phase': 'finished', 'exitCode': 1,
                'error': None, 'rateLimited': False,
                'sourceSeedSha256': 'seed', 'seedCount': 3,
                'reusedCache': 1, 'attemptedAreas': 1,
                'newlySaved': 1, 'pendingAreas': 1,
                'lastAreaCode': 'B', 'requestsThisRun': 2,
                'startedAtUtc': (slots[0] - timedelta(seconds=5)).isoformat(),
                'endedAtUtc': (slots[1] + timedelta(seconds=5)).isoformat(),
            }
            detail_status = {
                'runId': detail_id, 'phase': 'finished', 'exitCode': 0 if zero_detail else 1,
                'error': None, 'rateLimited': False,
                'newlySavedDetails': 0 if zero_detail else 1,
                'requestsThisRun': 0 if zero_detail else 2,
                'startedAtUtc': (slots[2] - timedelta(seconds=5)).isoformat(),
                'endedAtUtc': (slots[3] + timedelta(seconds=5)).isoformat(),
            }
            if zero_detail:
                ledger_states[-1] = slots[:2]

            def current_ledger(_root):
                values = next(ledger_calls)
                raw = CONTROLLER['canonical']({
                    'requestStartedAtUtc': [value.isoformat() for value in values]})
                (root / 'hourly-request-budget.json').write_bytes(raw)
                return raw, values

            def first(_root, _run_id, *, permit, **_kwargs):
                children.append(('first', permit.stage))
                if first_failure:
                    return {**first_status, 'exitCode': 2, 'rateLimited': True,
                            'error': 'HTTP 429'}
                observations['B'] = {'source': 'new'}
                path = first_dir / 'area-B/pages/00001.json'
                path.parent.mkdir(parents=True)
                path.write_bytes(b'{}')
                (first_dir / 'manifest.json').write_bytes(b'{}')
                status_path = first_dir / 'batch-runs' / (first_id + '.status.json')
                status_path.parent.mkdir(parents=True)
                status_path.write_bytes(CONTROLLER['canonical'](first_status))
                return first_status

            def detail(_root, _run_id, *, permit, **_kwargs):
                children.append(('detail', permit.stage))
                detail_dir.mkdir(exist_ok=True)
                (detail_dir / 'manifest.json').write_bytes(b'{}')
                if not zero_detail:
                    completed.add('ID')
                    files = {'sources/ID.json': b'{}',
                             'detail-checkpoints/ID/orgBaseDetail.json': b'{}',
                             'detail-checkpoints/ID/yangLaoOrgDetail.json': b'{}',
                             'details/ID.json': b'{}'}
                    for name, raw in files.items():
                        path = detail_dir / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(raw)
                status_path = detail_dir / 'batch-runs' / (detail_id + '.status.json')
                status_path.parent.mkdir(parents=True)
                status_path.write_bytes(CONTROLLER['canonical'](detail_status))
                return detail_status

            def sync(_root, _mirror):
                if mirror_failure:
                    raise RuntimeError('offline mirror unavailable')
                files = []
                for path in sorted(root.rglob('*.json')):
                    relative = path.relative_to(root).as_posix()
                    raw = path.read_bytes()
                    digest = hashlib.sha256(raw).hexdigest()
                    object_relative = f'objects/{digest[:2]}/{digest}.json'
                    object_path = mirror / object_relative
                    object_path.parent.mkdir(parents=True, exist_ok=True)
                    object_path.write_bytes(raw)
                    files.append({'sourceRelativePath': relative,
                                  'sha256': digest,
                                  'objectRelativePath': object_relative,
                                  'bytes': len(raw)})
                snapshot = {'sourceRoot': str(root),
                            'sourceInventoryStable': True,
                            'publishable': False,
                            'rawBodyCounts': {'rawBodiesInvalid': 0},
                            'fileCount': len(files),
                            'files': files}
                raw = CONTROLLER['canonical'](snapshot)
                digest = hashlib.sha256(raw).hexdigest()
                path = mirror / 'snapshots' / (digest + '.json')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
                (mirror / 'latest.json').write_bytes(CONTROLLER['canonical'](
                    {'schemaVersion': 1, 'snapshotSha256': digest}))
                return digest

            def detail_audit(_root, _modules, *, run_id=None, **_kwargs):
                queue = {'items': [] if zero_detail else [{'institutionId': 'ID'}]}
                return queue, set(completed), detail_status if run_id else None

            globals_ = CONTROLLER['run_once'].__globals__
            modules = {'fetcher': {'exclusive_run_lock': lambda _p: nullcontext()},
                       'tree': {'controller_lock': lambda _p: nullcontext()}}
            replacement = {
                'ROOT': root, 'MIRROR': mirror,
                'V3': {'modules': lambda: modules,
                       'FIRST_REL': Path('national-area-first-pages-20261119'),
                       'DETAIL_REL': Path('national-incremental-details-20261119')},
                'HANDOFF': {'check': lambda *_a, **_k: {'proofSha256': 'proof'},
                            'GREY_MIRROR_SHA': 'grey'},
                'check': lambda *_a, **_k: ready,
                'source_audit': lambda _root:
                    ({}, dict(observations), 'seed', ['A', 'B', 'C']),
                'detail_audit': detail_audit,
                'ledger': current_ledger,
                'implementation': lambda: {'controller': 'fixed'},
                'quiet_runtime': lambda *_: None,
                'require_stop_and_cooldown': lambda *_: None,
                'verify_grey_originals': lambda *_: None,
            }
            with mock.patch.dict(globals_, replacement):
                result = CONTROLLER['run_once'](
                    root, mirror=mirror, runtime=lambda: {},
                    first_runner=first, detail_runner=detail,
                    mirror_sync=sync)
                if result['phase'] == 'waiting':
                    with self.assertRaisesRegex(RuntimeError, 'prior cycle'):
                        CONTROLLER['run_once'](
                            root, mirror=mirror, runtime=lambda: {},
                            first_runner=first, detail_runner=detail,
                            mirror_sync=sync)
            paths = CONTROLLER['cycle_paths'](root, 1)
            state = json.loads((root / CONTROLLER['STATUS_REL']).read_bytes())
            return result, children, state, {key: path.exists() for key, path in paths.items()}

    def test_offline_cycle_freezes_page_detail_and_mirror_once(self):
        result, children, state, paths = self.cycle()
        self.assertEqual(result['phase'], 'waiting', result)
        self.assertEqual([kind for kind, _stage in children], ['first', 'detail'])
        self.assertEqual(state['newListPages'], 1)
        self.assertEqual(state['newCompleteDetails'], 1)
        self.assertTrue(paths['checkpoint'])
        self.assertTrue(paths['mirrorReceipt'])

    def test_offline_first_429_stops_before_detail(self):
        result, children, state, paths = self.cycle(first_failure=True)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual([kind for kind, _stage in children], ['first'])
        self.assertFalse(paths['checkpoint'])
        self.assertEqual(state['phase'], 'blocked')

    def test_offline_mirror_failure_keeps_checkpoint_and_blocks(self):
        result, children, state, paths = self.cycle(mirror_failure=True)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual([kind for kind, _stage in children], ['first', 'detail'])
        self.assertTrue(paths['checkpoint'])
        self.assertFalse(paths['mirrorReceipt'])
        self.assertEqual(state['phase'], 'blocked')

    def test_offline_complete_queue_allows_zero_detail_requests(self):
        result, children, state, paths = self.cycle(zero_detail=True)
        self.assertEqual(result['phase'], 'waiting', result)
        self.assertEqual(state['newCompleteDetails'], 0)
        self.assertTrue(paths['mirrorReceipt'])


if __name__ == '__main__':
    unittest.main()
