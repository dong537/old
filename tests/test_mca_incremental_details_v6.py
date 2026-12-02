"""Offline V6 adapter tests; never open the official site."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/collect-mca-incremental-details-v6.py'
IDENTIFIER = '7451'


class Permit:
    def __init__(self, root, institution_id=IDENTIFIER, active=True,
                 token=None):
        self.root = root
        self.stage = 'v6-short-id-detail'
        self.institution_id = institution_id
        self.active = active
        if token is not None:
            self._v6_token = token


class IncrementalDetailsV6Tests(unittest.TestCase):
    def setUp(self):
        self.module = runpy.run_path(str(SCRIPT))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.private = Path(temporary.name)
        self.root = self.private / 'mca-institutions-2026-11-18'
        self.root.mkdir()
        self.output = self.private / 'mca-v6-short-id-recovery-20261120'
        self.globals = self.module['detail'].__globals__
        self.globals['ROOT'] = self.root.resolve()
        self.globals['OUTPUT'] = self.output
        self.globals['TRANSPORT']['bind_fetcher'] = (
            lambda _fetcher: (_ for _ in ()).throw(
                AssertionError('offline test must bind a fake transport')))
        self.calls = []
        self.queue = {
            'schemaVersion': 1, 'scope': 'partial-first-page-observed-ids-only',
            'sourceSeedSha256': 'a' * 64,
            'sourceFirstPageManifestSha256': self.globals['ATTEST']['CASE_SHA256']
                                              ['currentFirstManifest'],
            'sourceInventorySha256': 'c' * 64,
            'seedCount': 3289, 'completedAreaCount': 216,
            'pendingAreaCount': 3073,
            'uniqueIdCount': 1,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
            'items': [{'institutionId': IDENTIFIER,
                       'listCoverageVerified': False,
                       'sourcePages': [{
                           'areaCode': '370200000000', 'pageNumber': 1,
                           'pagePath': str(self.root / 'source-page.json'),
                           'storedFileSha256': 'd' * 64,
                           'sourceResponseSha256': 'e' * 64,
                           'fetchedAtUtc': '2026-11-20T03:00:00+00:00'}]}],
        }
        self.globals['QUEUE']['build_partial_queue'] = lambda *_args: self.queue
        self.ledger([])
        old = self.root / 'national-incremental-details-20261119'
        old.mkdir()
        (old / 'manifest.json').write_text(json.dumps({
            'schemaVersion': 1, 'scope': self.queue['scope'],
            'sourceSeedSha256': self.queue['sourceSeedSha256'],
            'sourceInventorySha256': 'f' * 64,
            'sourceFirstPageManifestSha256': 'f' * 64,
            'completedAreaCount': 206, 'pendingAreaCount': 3083,
            'uniqueIdCount': 1, 'completedDetailCount': 0,
            'detailsCompleteForCurrentPartialObservation': False,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False,
        }), encoding='utf-8')

    def ledger(self, starts):
        (self.root / 'hourly-request-budget.json').write_text(json.dumps({
            'schemaVersion': 1, 'windowSeconds': 3600, 'limit': 60,
            'requestStartedAtUtc': starts,
        }), encoding='utf-8')

    def wrapper(self, name, identifier):
        body = {'code': 0, 'data': {'axbe0001': identifier}}
        raw = json.dumps(body).encode()
        return {
            'schemaVersion': 1,
            'requestedAtUtc': datetime.now(timezone.utc).isoformat(),
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'request': {'url': self.globals['FETCHER']['API_BASE'] + name,
                        'method': 'POST', 'params': {'axbe0001': identifier}},
            'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode(),
            'response': body,
        }

    def fake_collect(self, identifier, folder, limiter, timeout, attempts,
                     *, preserve_raw):
        self.calls.append(identifier)
        endpoints = {}
        for name in self.globals['FETCHER']['DETAIL_PATHS']:
            limiter.wait()
            wrapper = self.wrapper(name, identifier)
            self.globals['FETCHER']['save_json'](
                folder / 'detail-checkpoints' / identifier / f'{name}.json', wrapper)
            endpoints[name] = wrapper
        self.globals['FETCHER']['save_json'](folder / 'details' /
                                           f'{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'endpoints': endpoints,
        })
        return identifier

    def test_permit_and_queue_reject_arbitrary_id_without_request(self):
        for permit, identifier in ((Permit(self.root, active=False), IDENTIFIER),
                                   (Permit(self.root, '7177'), IDENTIFIER),
                                   (Permit(self.root), '0001'),
                                   (Permit(self.root, '1234567'), '1234567')):
            with self.subTest(identifier=identifier), self.assertRaises(
                    (RuntimeError, ValueError)):
                self.module['detail'](self.root, 'v6-invalid', identifier,
                                      permit=permit)
        self.assertFalse((self.output / 'details').exists())
        self.assertEqual(self.calls, [])

    def test_forged_attribute_permit_cannot_start_adapter(self):
        with self.assertRaisesRegex(RuntimeError, 'controller capability'):
            self.module['detail'](self.root, 'v6-forged', IDENTIFIER,
                                  permit=Permit(self.root))
        self.assertFalse((self.output / 'batch-runs/v6-forged.status.json').exists())

    def test_one_id_success_is_v6_only_and_accounts_shared_slots(self):
        self.globals['TRANSPORT']['bind_fetcher'] = (
            lambda _fetcher: self.fake_collect)
        with patch('time.sleep'):
            status = self.module['detail'](self.root, 'v6-once', IDENTIFIER,
                                           permit=Permit(
                                               self.root, token=self.globals['_PERMIT_TOKEN']))
        self.assertEqual(status['phase'], 'finished')
        self.assertEqual(status['newlySavedDetails'], 1)
        self.assertEqual(status['completedDetailCount'], 1)
        self.assertEqual(status['requestsThisRun'], 2)
        self.assertEqual(self.calls, [IDENTIFIER])
        self.assertFalse(status['publishable'])
        self.assertTrue((self.output / 'details' / f'{IDENTIFIER}.json').is_file())
        self.assertFalse((self.root / 'national-incremental-details-20261119'
                          / 'details' / f'{IDENTIFIER}.json').exists())
        self.assertEqual(len(json.loads((self.root / 'hourly-request-budget.json')
                                         .read_text())['requestStartedAtUtc']), 2)

    def test_partial_failure_blocks_and_preserves_first_endpoint(self):
        def partial(identifier, folder, limiter, timeout, attempts, *, preserve_raw):
            limiter.wait()
            name = self.globals['FETCHER']['DETAIL_PATHS'][0]
            self.globals['FETCHER']['save_json'](
                folder / 'detail-checkpoints' / identifier / f'{name}.json',
                self.wrapper(name, identifier))
            raise self.globals['FETCHER']['FetchError']('second endpoint HTTP 403')
        self.globals['TRANSPORT']['bind_fetcher'] = lambda _fetcher: partial
        with patch('time.sleep'):
            status = self.module['detail'](self.root, 'v6-partial', IDENTIFIER,
                                           permit=Permit(
                                               self.root, token=self.globals['_PERMIT_TOKEN']))
        self.assertEqual(status['phase'], 'blocked')
        self.assertEqual(status['requestsThisRun'], 1)
        self.assertEqual(status['newlySavedDetails'], 0)
        self.assertIn('403', status['error'])
        self.assertTrue((self.output / 'detail-checkpoints' / IDENTIFIER /
                         (self.globals['FETCHER']['DETAIL_PATHS'][0] + '.json')).is_file())
        self.assertFalse((self.output / 'details' / f'{IDENTIFIER}.json').exists())

    def test_less_than_six_available_hourly_slots_blocks_before_transport(self):
        starts = [(datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
                  for _ in range(55)]
        self.ledger(starts)
        self.globals['TRANSPORT']['bind_fetcher'] = lambda _fetcher: self.fake_collect
        status = self.module['detail'](self.root, 'v6-no-budget', IDENTIFIER,
                                       permit=Permit(
                                           self.root, token=self.globals['_PERMIT_TOKEN']))
        self.assertEqual(status['phase'], 'blocked')
        self.assertEqual(status['requestsThisRun'], 0)
        self.assertEqual(self.calls, [])

    def test_real_old_manifest_can_expand_without_modifying_old_originals(self):
        real = PROJECT / 'data/private/mca-institutions-2026-11-18'
        real_builder = runpy.run_path(str(PROJECT /
                                          'scripts/build-mca-partial-queue-v6.py'))
        queue = real_builder['build_partial_queue'](
            real / 'national-area-tree-seeds-20261119.json',
            real / 'area-tree-20261119',
            real / 'national-area-first-pages-20261119')
        prior = real / 'national-incremental-details-20261119/manifest.json'
        raw = prior.read_bytes()
        completed, _ = self.globals['INC']['scan_incremental_cache'](
            prior.parent, queue)
        self.globals['validate_prior_manifest'](json.loads(raw), queue,
                                                len(completed))
        self.assertEqual(queue['completedAreaCount'], 216)
        self.assertEqual(len(completed), 60)
        self.assertEqual(prior.read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
