"""Offline controller behavior. No test calls the official MCA site."""

import base64
from contextlib import contextmanager
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/run-mca-v6-short-id-recovery.py'
FIRST_ID = '7451'


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class V6ShortIdControllerTests(unittest.TestCase):
    def test_controller_exposes_read_only_preflight_and_one_shot_runner(self):
        self.assertTrue(SCRIPT.is_file(), 'V6 controller script is missing')
        module = runpy.run_path(str(SCRIPT), run_name='v6_controller_test_import')
        self.assertIn('preflight', module)
        self.assertIn('run_once', module)
        self.assertIn('main', module)
        self.assertEqual(module['FIRST_ID'], '7451')
        self.assertEqual(module['RUN_ID'], 'inc-v6-20261120-0001')

    def setUp(self):
        if not SCRIPT.is_file():
            return
        self.module = runpy.run_path(str(SCRIPT),
                                     run_name='v6_controller_test_import')
        self.g = self.module['run_once'].__globals__
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.root = (base / 'source').resolve()
        self.root.mkdir()
        self.output = (base / 'v6-output').resolve()
        self.output.mkdir()
        self.old_mirror = (base / 'old-mirror').resolve()
        self.old_mirror.mkdir()
        self.new_mirror = (base / 'v6-mirror').resolve()
        self.proof_path = self.output / 'attestation.json'
        self.g.update(ROOT=self.root, OUTPUT=self.output,
                      OLD_MIRROR=self.old_mirror,
                      MIRROR_TARGET=self.new_mirror,
                      ATTEST_PATH=self.proof_path)
        self.runtime_state = {
            'tasks': {name: 'Disabled' for name in
                      (*self.g['V5']['PROBE']['TASK_NAMES'],
                       self.g['ATTEST']['TASK_NAME'])},
            'processes': [],
        }
        self.g['ATTEST']['observe_runtime'] = lambda: self.runtime_state
        self.g['ATTEST']['load_cycle3'] = (
            lambda _root, _mirror, *, runtime: {'verified': True})
        self.g['ATTEST']['validate_cycle3'] = lambda _bundle: self.expected
        self.legacy_sha = 'a' * 64
        self.legacy = {}
        self.g['V5']['load_proof'] = (
            lambda _root, _mirror, *, initial: (self.legacy, self.legacy_sha))
        self.lock_stack = []
        self.calls = []
        self._make_fixture()

    def _put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(canonical(value))
        return sha(path.read_bytes())

    def _ledger(self, starts):
        return self._put(self.root / 'hourly-request-budget.json', {
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': starts,
        })

    def _make_fixture(self):
        v4_status = self.root / self.g['V4']['STATUS_REL']
        v4_stop = self.root / self.g['V5']['ATTEST']['STOP_REL']
        self.legacy['v4BlockedStatusSha256'] = self._put(
            v4_status, {'phase': 'blocked', 'kind': 'v4'})
        self.legacy['schedulerStopSha256'] = self._put(
            v4_stop, {'phase': 'blocked', 'kind': 'v4-stop'})
        incident = {}
        paths = {
            'blockedStatus': self.root / self.g['V5']['STATUS_REL'],
            'stop': self.root / self.g['V5']['STOP_REL'],
            'currentFirstManifest': self.root / self.g['ATTEST']['FIRST_REL']
                                    / 'manifest.json',
            'currentDetailManifest': self.root / self.g['ATTEST']['DETAIL_REL']
                                     / 'manifest.json',
            'mirrorLatest': self.old_mirror / 'latest.json',
        }
        for key, path in paths.items():
            incident[key] = self._put(path, {'kind': key, 'publishable': False})
        incident['currentLedger'] = self._ledger([])
        added = {}
        for code in self.g['ATTEST']['NEW_CODES']:
            relative = self.g['ATTEST']['FIRST_REL'] / f'area-{code}'
            relative /= 'pages/00001.json'
            added[relative.as_posix()] = self._put(
                self.root / relative, {'areaCode': code, 'records': []})
        self.expected = {
            'schemaVersion': 1, 'kind': 'mca-v6-cycle3-short-id-attestation',
            'v5RecoveryAttestationSha256': self.legacy_sha,
            'savedPageCount': 216, 'completedDetailCount': 60,
            'firstRequestSlots': 11, 'cumulativeRequestSlots': 118,
            'firstPageRunId': 'firstpage-20261119-auto-0024',
            'unstartedDetailRunId': 'inc-20261119-0018',
            'shortNumericIds': list(self.g['ATTEST']['SHORT_IDS']),
            'incidentFileSha256': incident, 'addedPageSha256': added,
            'taskStates': self.runtime_state['tasks'].copy(),
            'resumeAuthorized': False, 'nationalComplete': False,
            'snapshotVerified': False, 'publishable': False,
        }
        source = {
            'areaCode': '370200000000', 'pageNumber': 1,
            'pagePath': str(self.root / self.g['ATTEST']['FIRST_REL']
                            / 'area-370200000000/pages/00001.json'),
            'storedFileSha256': added[(self.g['ATTEST']['FIRST_REL'] /
                                      'area-370200000000/pages/00001.json')
                                     .as_posix()],
            'sourceResponseSha256': 'b' * 64,
            'fetchedAtUtc': '2026-11-20T03:00:00+00:00',
        }
        self.queue = {
            'schemaVersion': 1, 'scope': 'partial-first-page-observed-ids-only',
            'sourceSeedSha256': 'c' * 64,
            'sourceFirstPageManifestSha256': incident['currentFirstManifest'],
            'sourceInventorySha256': 'd' * 64,
            'completedAreaCount': 216, 'seedCount': 3289,
            'items': [{'institutionId': FIRST_ID,
                       'listCoverageVerified': False,
                       'sourcePages': [source]}],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }
        self.g['QUEUE']['build_partial_queue'] = lambda *_args: self.queue
        self.expected['sourceInventorySha256'] = sha(canonical(
            self.g['source_inventory'](self.root)))
        self._proof()

    def _proof(self):
        self._put(self.proof_path, {**self.expected,
                                    'attestedAtUtc':
                                        '2026-11-20T04:00:00+00:00'})

    def _locks(self):
        def make(name):
            @contextmanager
            def enter(_path):
                self.lock_stack.append(name)
                try:
                    yield
                finally:
                    self.lock_stack.pop()
            return enter
        return make('stage'), make('tree'), make('site')

    def _wrapper(self, name):
        response = {'code': 0, 'data': {'axbe0001': FIRST_ID}}
        raw = canonical(response)
        return {
            'request': {'url': self.g['FETCHER']['API_BASE'] + name,
                        'method': 'POST', 'params': {'axbe0001': FIRST_ID}},
            'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'httpStatus': 200, 'response': response,
            'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
            'responseSha256': sha(raw),
        }

    def _detail_runner(self, root, run_id, identifier, *, permit, max_requests):
        self.calls.append((run_id, identifier, max_requests, list(self.lock_stack),
                           permit.active, permit.stage, permit.institution_id))
        started = datetime.now(timezone.utc) - timedelta(seconds=1)
        source = self.g['ADAPTER']['INC']['_source_binding'](
            self.queue, self.queue['items'][0])
        self._put(self.output / 'sources' / f'{FIRST_ID}.json', source)
        wrappers = {}
        slots = []
        for name in self.g['FETCHER']['DETAIL_PATHS']:
            slots.append(datetime.now(timezone.utc).isoformat())
            wrappers[name] = self._wrapper(name)
            self._put(self.output / 'detail-checkpoints' / FIRST_ID
                      / f'{name}.json', wrappers[name])
        self._put(self.output / 'details' / f'{FIRST_ID}.json', {
            'schemaVersion': 1, 'institutionId': FIRST_ID,
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'endpoints': wrappers,
        })
        self._put(self.output / 'detail-manifest.json', {
            'schemaVersion': 1, 'kind': 'mca-v6-short-id-detail-cache',
            'sourceInventorySha256': self.queue['sourceInventorySha256'],
            'completedDetailCount': 1, 'completedIds': [FIRST_ID],
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        })
        self._ledger(slots)
        result = {
            'schemaVersion': 1, 'kind': 'mca-v6-short-id-detail-batch',
            'runId': run_id, 'institutionId': identifier, 'phase': 'finished',
            'startedAtUtc': started.isoformat(),
            'endedAtUtc': datetime.now(timezone.utc).isoformat(),
            'sourceInventorySha256': self.queue['sourceInventorySha256'],
            'completedDetailCount': 1, 'newlySavedDetails': 1,
            'requestsThisRun': 2, 'rateLimited': False, 'error': None,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }
        self._put(self.output / 'batch-runs' / f'{run_id}.status.json', result)
        return result

    def test_preflight_is_read_only_and_attestation_must_be_canonical(self):
        before = set(self.output.rglob('*'))
        ready = self.module['preflight'](
            self.root, institution_id=FIRST_ID, runtime=lambda: self.runtime_state)
        self.assertEqual(ready['phase'], 'ready')
        self.assertEqual(set(self.output.rglob('*')), before)
        self.proof_path.write_bytes(self.proof_path.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'attestation'):
            self.module['preflight'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state)

    def test_preflight_rejects_old_stop_drift_and_low_budget(self):
        stop = self.root / self.g['V5']['STOP_REL']
        stop.write_bytes(stop.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'original|stop'):
            self.module['preflight'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state)
        stop.write_bytes(stop.read_bytes()[:-1])
        starts = [(datetime.now(timezone.utc) - timedelta(minutes=2,
                   seconds=second)).isoformat() for second in range(55)]
        starts.sort()
        self.expected['incidentFileSha256']['currentLedger'] = self._ledger(starts)
        self.expected['sourceInventorySha256'] = sha(canonical(
            self.g['source_inventory'](self.root)))
        self._proof()
        with self.assertRaisesRegex(RuntimeError, 'six|capacity|budget'):
            self.module['preflight'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state)

    def test_one_round_creates_independent_mirrors_and_receipt(self):
        result = self.module['run_once'](
            self.root, institution_id=FIRST_ID,
            runtime=lambda: self.runtime_state,
            detail_runner=self._detail_runner, lockers=self._locks())
        self.assertEqual(result['phase'], 'finished')
        self.assertEqual(result['firstRequestSlots'], 0)
        self.assertEqual(result['requestsThisRun'], 2)
        self.assertEqual(self.calls[0][3], ['stage', 'tree', 'site'])
        self.assertEqual(self.calls[0][4:6], (True, 'v6-short-id-detail'))
        self.assertEqual(self.calls[0][6], FIRST_ID)
        self.assertEqual(self.lock_stack, [])
        self.assertTrue((self.new_mirror / 'source/latest.json').is_file())
        self.assertTrue((self.new_mirror / 'details/latest.json').is_file())
        for label, required in (
                ('source', set(self.expected['addedPageSha256'])),
                ('details', {'batch-runs/ledger-before.json',
                             'batch-runs/ledger-after.json',
                             'details/7451.json'})):
            pointer = json.loads((self.new_mirror / label /
                                  'latest.json').read_bytes())
            snapshot = json.loads((self.new_mirror / label / 'snapshots' /
                (pointer['snapshotSha256'] + '.json')).read_bytes())
            self.assertTrue(required <= {row['sourceRelativePath']
                                         for row in snapshot['files']})
        self.assertTrue((self.output / 'batch-runs/v6-short-id-controller.checkpoint.json').is_file())
        self.assertTrue((self.output / 'batch-runs/v6-short-id-controller.receipt.json').is_file())
        before_path = self.output / 'batch-runs/ledger-before.json'
        after_path = self.output / 'batch-runs/ledger-after.json'
        self.assertTrue(before_path.is_file())
        self.assertTrue(after_path.is_file())
        self.assertEqual(json.loads(before_path.read_bytes())['requestStartedAtUtc'], [])
        self.assertEqual(len(json.loads(after_path.read_bytes())['requestStartedAtUtc']), 2)
        checkpoint = json.loads((self.output /
            'batch-runs/v6-short-id-controller.checkpoint.json').read_bytes())
        receipt = json.loads((self.output /
            'batch-runs/v6-short-id-controller.receipt.json').read_bytes())
        self.assertEqual(checkpoint['ledgerBeforeSha256'], sha(before_path.read_bytes()))
        self.assertEqual(checkpoint['ledgerAfterSha256'], sha(after_path.read_bytes()))
        self.assertEqual(receipt['ledgerBeforeSha256'], sha(before_path.read_bytes()))
        self.assertEqual(receipt['ledgerAfterSha256'], sha(after_path.read_bytes()))
        self.assertEqual(sha((self.old_mirror / 'latest.json').read_bytes()),
                         self.expected['incidentFileSha256']['mirrorLatest'])
        with self.assertRaisesRegex(RuntimeError, 'already|status|attempt'):
            self.module['run_once'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state,
                detail_runner=self._detail_runner, lockers=self._locks())
        self.assertEqual(len(self.calls), 1)

    def test_frozen_v6_required_json_path_rejects_valid_js_object(self):
        script = self.root / 'static-js/chunk-reviewed.js'
        script.parent.mkdir(parents=True)
        script.write_bytes(b'const reviewed = true;\n')
        self.expected['sourceInventorySha256'] = sha(canonical(
            self.g['source_inventory'](self.root)))
        self._proof()
        result = self.module['run_once'](
            self.root, institution_id=FIRST_ID,
            runtime=lambda: self.runtime_state,
            detail_runner=self._detail_runner, lockers=self._locks())
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('private mirror object does not match source bytes',
                      result['error'])
        pointer = json.loads((self.new_mirror / 'source/latest.json').read_bytes())
        snapshot = json.loads((self.new_mirror / 'source/snapshots' /
            (pointer['snapshotSha256'] + '.json')).read_bytes())
        row = next(row for row in snapshot['files']
                   if row['sourceRelativePath'] == 'static-js/chunk-reviewed.js')
        self.assertTrue(row['objectRelativePath'].endswith('.js'))
        self.assertEqual((self.new_mirror / 'source' /
                          row['objectRelativePath']).read_bytes(),
                         script.read_bytes())

    def test_child_failure_preserves_partial_endpoint_and_stops_new_run(self):
        def failed(root, run_id, identifier, *, permit, max_requests):
            self.calls.append((identifier, list(self.lock_stack)))
            self._put(self.output / 'detail-checkpoints' / identifier
                      / 'orgBaseDetail.json', self._wrapper('orgBaseDetail'))
            self._put(self.output / 'errors/detail-post-error.json',
                      {'code': 429})
            self._put(self.output / 'clock-events/clock-1.json',
                      {'event': 'refresh'})
            result = {
                'runId': run_id, 'institutionId': identifier,
                'phase': 'blocked', 'requestsThisRun': 1,
                'error': 'FetchError: HTTP 429', 'rateLimited': True,
                'startedAtUtc': datetime.now(timezone.utc).isoformat(),
                'endedAtUtc': datetime.now(timezone.utc).isoformat(),
            }
            self._put(self.output / 'batch-runs' / f'{run_id}.status.json',
                      result)
            self._ledger([datetime.now(timezone.utc).isoformat()])
            return result
        result = self.module['run_once'](
            self.root, institution_id=FIRST_ID,
            runtime=lambda: self.runtime_state,
            detail_runner=failed, lockers=self._locks())
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('429', result['error'])
        self.assertTrue((self.output / 'detail-checkpoints/7451/'
                         'orgBaseDetail.json').is_file())
        self.assertTrue((self.output / 'batch-runs/v6-short-id-controller.stop').is_file())
        self.assertTrue((self.output / 'batch-runs/ledger-before.json').is_file())
        after_path = self.output / 'batch-runs/ledger-after.json'
        self.assertTrue(after_path.is_file())
        self.assertEqual(len(json.loads(after_path.read_bytes())['requestStartedAtUtc']), 1)
        stop = json.loads((self.output /
            'batch-runs/v6-short-id-controller.stop').read_bytes())
        self.assertEqual(stop['requestsThisRun'], 1)
        self.assertEqual(stop['ledgerAfterSha256'], sha(after_path.read_bytes()))
        self.assertIn('detail-checkpoints/7451/orgBaseDetail.json',
                      stop['partialRawSha256'])
        self.assertIn('batch-runs/inc-v6-20261120-0001.status.json',
                      stop['partialRawSha256'])
        self.assertIn('errors/detail-post-error.json',
                      stop['partialRawSha256'])
        self.assertIn('clock-events/clock-1.json',
                      stop['partialRawSha256'])
        self.g['RUN_ID'] = 'inc-v6-20261120-0002'
        with self.assertRaisesRegex(RuntimeError, 'stop|already|attempt'):
            self.module['run_once'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state,
                detail_runner=failed, lockers=self._locks())
        self.assertEqual(len(self.calls), 1)

    def test_zero_slot_business_error_still_saves_after_ledger(self):
        before = (self.root / 'hourly-request-budget.json').read_bytes()
        def failed(_root, run_id, identifier, *, permit, max_requests):
            result = {'runId': run_id, 'institutionId': identifier,
                      'phase': 'blocked', 'requestsThisRun': 0,
                      'error': 'FetchError: business code 1',
                      'rateLimited': False}
            self._put(self.output / 'batch-runs' /
                      f'{run_id}.status.json', result)
            return result
        result = self.module['run_once'](
            self.root, institution_id=FIRST_ID,
            runtime=lambda: self.runtime_state,
            detail_runner=failed, lockers=self._locks())
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('business code 1', result['error'])
        self.assertEqual(result['requestsThisRun'], 0)
        after = self.output / 'batch-runs/ledger-after.json'
        self.assertEqual(after.read_bytes(), before)
        stop = json.loads((self.output /
            'batch-runs/v6-short-id-controller.stop').read_bytes())
        self.assertEqual(stop['ledgerAfterSha256'], sha(before))
        self.assertIn('batch-runs/inc-v6-20261120-0001.status.json',
                      stop['partialRawSha256'])

    def test_cli_never_reports_zero_slots_for_unknown_once_failure(self):
        out = io.StringIO()
        self.g['run_once'] = lambda **_kwargs: (_ for _ in ()).throw(
            RuntimeError('unable to persist failure receipt'))
        with redirect_stdout(out):
            code = self.module['main'](['--once', '--institution-id', FIRST_ID])
        self.assertEqual(code, 2)
        self.assertIsNone(json.loads(out.getvalue())['requestsSent'])

    def test_before_ledger_write_failure_creates_stop_without_transport(self):
        original = self.g['write_raw_exclusive']
        def fail_before(path, raw):
            if path.name == 'ledger-before.json':
                raise OSError('before snapshot write refused')
            return original(path, raw)
        self.g['write_raw_exclusive'] = fail_before
        result = self.module['run_once'](
            self.root, institution_id=FIRST_ID,
            runtime=lambda: self.runtime_state,
            detail_runner=self._detail_runner, lockers=self._locks())
        self.assertEqual(result['phase'], 'blocked')
        self.assertIn('before snapshot write refused', result['error'])
        self.assertEqual(result['requestsThisRun'], 0)
        self.assertEqual(self.calls, [])
        self.assertTrue((self.output / 'batch-runs/'
                         'v6-short-id-controller.stop').is_file())

    def test_active_task_and_detail_manifest_drift_block_before_write(self):
        name = self.g['ATTEST']['TASK_NAME']
        self.runtime_state['tasks'][name] = 'Ready'
        with self.assertRaisesRegex(RuntimeError, 'task|collector'):
            self.module['preflight'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state)
        self.runtime_state['tasks'][name] = 'Disabled'
        detail = self.root / self.g['ATTEST']['DETAIL_REL'] / 'manifest.json'
        detail.write_bytes(detail.read_bytes() + b' ')
        with self.assertRaisesRegex(RuntimeError, 'detailManifest|original'):
            self.module['preflight'](
                self.root, institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state)
        self.assertFalse((self.output / 'batch-runs').exists())

    def test_real_root_rejects_injected_locks_and_transport(self):
        with self.assertRaisesRegex(RuntimeError, 'production entry'):
            self.module['run_once'](
                self.g['REAL_ROOT'], institution_id=FIRST_ID,
                runtime=lambda: self.runtime_state,
                detail_runner=self._detail_runner, lockers=self._locks())


if __name__ == '__main__':
    unittest.main()
