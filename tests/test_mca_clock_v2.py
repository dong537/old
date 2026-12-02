"""Offline behavior tests for the non-active MCA HEAD calibration candidate."""

from datetime import datetime, timezone
from email.utils import format_datetime
import json
from pathlib import Path
import runpy
import socket
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/mca_clock_v2.py'))


class FakeClock:
    def __init__(self):
        self.wall = datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc).timestamp()
        self.mono = 1000.0

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds

    def date(self, offset=0):
        return format_datetime(datetime.fromtimestamp(
            self.wall + offset, timezone.utc), usegmt=True)


class FakeLimiter:
    interval = 60
    jitter = 10
    max_requests = 6

    def __init__(self, clock, root):
        self.clock = clock
        self.hourly_state_path = root / 'hourly-request-budget.json'
        self.wait_count = 0
        self.trip_calls = []
        self.fail_on = None

    def wait(self):
        self.wait_count += 1
        if self.fail_on == self.wait_count:
            raise RuntimeError('hourly budget exhausted')
        return {
            'requestStartedAtUtc': datetime.fromtimestamp(
                self.clock.wall, timezone.utc).isoformat(),
            'requestSequence': self.wait_count,
            'hourlyLedgerSha256': 'a' * 64,
        }

    def trip(self, reason, retry_after):
        self.trip_calls.append((reason, retry_after))


class FakeResponse:
    def __init__(self, *, status=200, date=None, retry_after=None, url=None):
        self.status = status
        self.headers = {'Date': date, 'Retry-After': retry_after}
        self.url = url or MODULE['CLOCK_URL']

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.url


class ClockV2Tests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.clock = FakeClock()
        self.limiter = FakeLimiter(self.clock, self.root)
        self.requests = []
        self.actions = []

    def opener(self, request, *, timeout):
        self.assertEqual(request.get_method(), 'HEAD')
        self.assertEqual(request.full_url, MODULE['CLOCK_URL'])
        self.assertEqual(timeout, 10)
        self.requests.append(request)
        action = self.actions.pop(0)
        elapsed = action.get('elapsed', 0.2)
        self.clock.advance(elapsed)
        if 'error' in action:
            raise action['error']
        date = action.get('date', self.clock.date())
        return FakeResponse(status=action.get('status', 200), date=date,
                            retry_after=action.get('retryAfter'),
                            url=action.get('url'))

    def run_clock(self):
        return MODULE['calibrate'](
            self.limiter, self.root / 'events', run_id='firstpage-0006',
            stage='first-pages', target_endpoint='orgList',
            opener=self.opener, wall_time=lambda: self.clock.wall,
            monotonic=lambda: self.clock.mono)

    def events(self, phase):
        paths = sorted((self.root / 'events' / 'firstpage-0006').glob(f'*.{phase}.json'))
        return [json.loads(path.read_text(encoding='utf-8')) for path in paths]

    def test_one_valid_head_has_receipt_and_no_extra_request(self):
        self.actions = [{}]
        result = self.run_clock()
        self.assertEqual(result.attempts, 1)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.limiter.wait_count, 1)
        start, end = self.events('start')[0], self.events('end')[0]
        self.assertEqual(start['requestId'], end['requestId'])
        self.assertEqual(start['hourlyLedgerSha256'], 'a' * 64)
        self.assertEqual(start['method'], 'HEAD')
        self.assertEqual(end['category'], 'calibrated')
        self.assertIsInstance(end['offsetMs'], int)

    def test_missing_date_then_success_consumes_two_serial_slots(self):
        self.actions = [{'date': None}, {}]
        result = self.run_clock()
        self.assertEqual(result.attempts, 2)
        self.assertEqual(self.limiter.wait_count, 2)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(sorted(item['category'] for item in self.events('end')),
                         ['calibrated', 'missing_date_200'])

    def test_slow_200_then_success_retries_once(self):
        self.actions = [{'elapsed': 6.0}, {'elapsed': 0.1}]
        self.assertEqual(self.run_clock().attempts, 2)
        self.assertEqual(len(self.events('start')), 2)
        self.assertEqual(len(self.events('end')), 2)
        self.assertIn('slow_200', {item['category'] for item in self.events('end')})

    def test_second_transient_stops_without_third_request(self):
        self.actions = [{'date': None}, {'date': None}]
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'], 'missing_date_200'):
            self.run_clock()
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.limiter.wait_count, 2)

    def test_explicit_transport_timeout_can_retry_but_dns_cannot(self):
        self.actions = [{'error': URLError(socket.timeout())}, {}]
        self.assertEqual(self.run_clock().attempts, 2)
        other = ClockV2Tests('runTest')
        other.setUp()
        self.addCleanup(other.doCleanups)
        other.actions = [{'error': URLError(OSError('DNS lookup failed'))}]
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'], 'transport_unknown'):
            other.run_clock()
        self.assertEqual(len(other.requests), 1)

    def test_429_trips_circuit_and_never_retries(self):
        self.actions = [{'error': HTTPError(MODULE['CLOCK_URL'], 429, 'limited',
                                            {'Retry-After': '3600'}, None)}]
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'], 'http_429'):
            self.run_clock()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.limiter.trip_calls,
                         [('HTTP 429 during clock calibration', '3600')])
        self.assertEqual(self.events('end')[0]['httpStatus'], 429)

    def test_403_500_redirect_and_invalid_date_never_retry(self):
        cases = [({'status': 403}, 'http_403'),
                 ({'status': 500}, 'http_500'),
                 ({'url': 'https://example.invalid/'}, 'redirect_or_unknown_final_url'),
                 ({'date': 'not an HTTP date'}, 'invalid_date'),
                 ({'date': self.clock.date(offset=120)}, 'clock_skew'),
                 ({'retryAfter': '60'}, 'unexpected_retry_after')]
        for index, (action, category) in enumerate(cases):
            with self.subTest(category=category):
                other = ClockV2Tests('runTest')
                other.setUp()
                self.addCleanup(other.doCleanups)
                other.actions = [action]
                with self.assertRaisesRegex(MODULE['ClockCalibrationError'], category):
                    other.run_clock()
                self.assertEqual(len(other.requests), 1)

    def test_http_redirect_handler_refuses_follow_up_request(self):
        handler = MODULE['_RejectRedirect']()
        self.assertIsNone(handler.redirect_request(None, None, 302,
                                                   'redirect', {},
                                                   'https://example.invalid/'))
        self.actions = [{'error': HTTPError(MODULE['CLOCK_URL'], 302, 'redirect',
                                            {'Location': 'https://example.invalid/'},
                                            None)}]
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'], 'http_302'):
            self.run_clock()
        self.assertEqual(len(self.requests), 1)

    def test_backward_monotonic_clock_cannot_be_classified_transient(self):
        self.actions = [{'elapsed': -0.5, 'date': None}]
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'], 'invalid_elapsed'):
            self.run_clock()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.events('end')[0]['category'], 'invalid_elapsed')

    def test_budget_exhaustion_before_retry_sends_no_second_head(self):
        self.actions = [{'elapsed': 6.0}]
        self.limiter.fail_on = 2
        with self.assertRaisesRegex(RuntimeError, 'hourly budget exhausted'):
            self.run_clock()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(self.events('start')), 1)
        self.assertEqual(len(self.events('end')), 1)

    def test_failed_start_persistence_sends_no_head(self):
        self.actions = [{}]
        (self.root / 'events').write_text('not a directory', encoding='utf-8')
        with self.assertRaises(OSError):
            self.run_clock()
        self.assertEqual(self.limiter.wait_count, 1)
        self.assertEqual(self.requests, [])

    def test_failed_end_persistence_never_returns_calibration(self):
        self.actions = [{}]
        with patch.object(MODULE['HeadEventStore'], 'end', side_effect=OSError('disk full')):
            with self.assertRaisesRegex(OSError, 'disk full'):
                self.run_clock()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(len(self.events('start')), 1)
        self.assertEqual(len(self.events('end')), 0)

    def test_old_limiter_without_receipt_fails_before_network(self):
        self.actions = [{}]
        with patch.object(self.limiter, 'wait', return_value=None):
            with self.assertRaisesRegex(MODULE['ClockCalibrationError'],
                                        'missing_budget_receipt'):
                self.run_clock()
        self.assertEqual(self.requests, [])

    def test_unbounded_or_fast_limiter_is_rejected_before_booking(self):
        self.actions = [{}]
        self.limiter.interval = 1
        with self.assertRaisesRegex(MODULE['ClockCalibrationError'],
                                    'invalid_calibration_contract'):
            self.run_clock()
        self.assertEqual(self.limiter.wait_count, 0)
        self.assertEqual(self.requests, [])


if __name__ == '__main__':
    unittest.main()
