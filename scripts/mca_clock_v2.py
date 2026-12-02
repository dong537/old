"""Offline candidate for auditable MCA HTTP-Date calibration.

This module is deliberately NOT imported by the active collector. Enabling it
requires a reviewed migration of the collector implementation hash and a
RateLimiter.wait() reservation receipt; see the companion design note.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid


CLOCK_URL = 'https://yanglao.mca.gov.cn/'
RUN_ID = re.compile(r'[A-Za-z0-9-]{1,64}\Z')
STAGE = re.compile(r'[A-Za-z0-9-]{1,64}\Z')
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
MAX_RTT_SECONDS = 5.0
MAX_OFFSET_MS = 60_000
TRANSIENT = frozenset({'missing_date_200', 'slow_200', 'timeout_no_response'})


class _RejectRedirect(HTTPRedirectHandler):
    """One budget receipt must never hide an automatic follow-up request."""

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


_ONE_REQUEST_OPENER = build_opener(_RejectRedirect())


def open_single_head(request, *, timeout):
    return _ONE_REQUEST_OPENER.open(request, timeout=timeout)


class ClockCalibrationError(RuntimeError):
    """A classified, fail-closed calibration failure; never implies a POST."""

    def __init__(self, category):
        self.category = category
        super().__init__(f'MCA clock calibration failed: {category}')


@dataclass(frozen=True)
class ClockCalibration:
    offset_ms: int
    synced_at_monotonic: float
    request_id: str
    attempts: int


def _utc(seconds):
    if not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        raise ClockCalibrationError('invalid_local_clock')
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat()


def _reservation(receipt, started_at):
    """Require a receipt from the *same* limiter call that booked the HEAD."""
    if not isinstance(receipt, dict):
        raise ClockCalibrationError('missing_budget_receipt')
    stamp = receipt.get('requestStartedAtUtc')
    try:
        reserved = datetime.fromisoformat(stamp)
    except (TypeError, ValueError) as error:
        raise ClockCalibrationError('invalid_budget_receipt') from error
    if (reserved.tzinfo is None or not isinstance(receipt.get('requestSequence'), int)
            or isinstance(receipt.get('requestSequence'), bool)
            or receipt['requestSequence'] < 1
            or not SHA256.fullmatch(str(receipt.get('hourlyLedgerSha256', '')))):
        raise ClockCalibrationError('invalid_budget_receipt')
    delta = started_at - reserved.astimezone(timezone.utc).timestamp()
    if not -1 <= delta <= 30:
        raise ClockCalibrationError('stale_budget_receipt')
    return {
        'requestStartedAtUtc': reserved.astimezone(timezone.utc).isoformat(),
        'requestSequence': receipt['requestSequence'],
        'hourlyLedgerSha256': receipt['hourlyLedgerSha256'],
    }


class HeadEventStore:
    """Write immutable start/end files; a missing end means unknown outcome."""

    def __init__(self, directory):
        self.directory = Path(directory)

    def _write(self, run_id, request_id, phase, payload):
        if (not RUN_ID.fullmatch(run_id) or not re.fullmatch(r'[0-9a-f]{32}', request_id)
                or phase not in ('start', 'end')):
            raise ClockCalibrationError('invalid_event_identity')
        target_dir = self.directory / run_id
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / f'{request_id}.{phase}.json'
        body = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                           separators=(',', ':')) + '\n').encode('utf-8')
        with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       'wb') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())

    def start(self, run_id, request_id, payload):
        self._write(run_id, request_id, 'start', payload)

    def end(self, run_id, request_id, payload):
        self._write(run_id, request_id, 'end', payload)


def _head_once(limiter, store, *, run_id, stage, target_endpoint, attempt,
               opener, wall_time, monotonic, timeout):
    receipt = limiter.wait()
    started_at = wall_time()
    reservation = _reservation(receipt, started_at)
    request_id = uuid.uuid4().hex
    start = {
        'schemaVersion': 2, 'kind': 'mca-clock-head-start',
        'requestId': request_id, 'runId': run_id, 'stage': stage,
        'targetEndpoint': target_endpoint, 'attempt': attempt,
        'method': 'HEAD', 'urlId': 'mca-platform-root',
        'startedAtUtc': _utc(started_at),
        'intervalSeconds': limiter.interval, 'jitterSeconds': limiter.jitter,
        'batchRequestCap': limiter.max_requests, **reservation,
    }
    # A failed start write consumes one local budget slot but sends no HEAD.
    store.start(run_id, request_id, start)
    started_mono = monotonic()
    status = None
    date_header = None
    retry_after = None
    category = None
    final_url = None
    try:
        request = Request(CLOCK_URL, method='HEAD', headers={
            'Cache-Control': 'no-cache',
            'User-Agent': 'Mozilla/5.0 (compatible; eldercare-source-audit/1.0)',
        })
        with opener(request, timeout=timeout) as response:
            status = response.status
            date_header = response.headers.get('Date')
            retry_after = response.headers.get('Retry-After')
            final_url = response.geturl() if hasattr(response, 'geturl') else None
    except HTTPError as error:
        status = error.code
        retry_after = error.headers.get('Retry-After') if error.headers else None
        category = 'http_429' if status == 429 else f'http_{status}'
    except (socket.timeout, TimeoutError):
        category = 'timeout_no_response'
    except URLError as error:
        category = ('timeout_no_response'
                    if isinstance(error.reason, (socket.timeout, TimeoutError))
                    else 'transport_unknown')
    except ssl.SSLError:
        category = 'tls_error'
    except OSError:
        category = 'transport_unknown'

    ended_mono = monotonic()
    ended_at = wall_time()
    elapsed = ended_mono - started_mono
    parsed_date = None
    offset_ms = None
    if status != 429 and (not math.isfinite(elapsed) or elapsed < 0):
        category = 'invalid_elapsed'
    elif category is None:
        if type(status) is not int:
            category = 'http_status_unknown'
        elif status == 429:
            category = 'http_429'
        elif status != 200:
            category = f'http_{status}'
        elif retry_after is not None:
            category = 'unexpected_retry_after'
        elif final_url != CLOCK_URL:
            category = 'redirect_or_unknown_final_url'
        elif not isinstance(date_header, str) or not date_header:
            category = 'missing_date_200'
        else:
            try:
                parsed_date = parsedate_to_datetime(date_header)
                if parsed_date.tzinfo is None:
                    raise ValueError('HTTP Date lacks timezone')
            except (TypeError, ValueError, OverflowError, IndexError):
                category = 'invalid_date'
            if category is None:
                if elapsed > MAX_RTT_SECONDS:
                    category = 'slow_200'
                else:
                    try:
                        offset_ms = int((parsed_date.timestamp() + 0.5
                                         - (started_at + ended_at) / 2) * 1000)
                    except (OverflowError, ValueError, OSError):
                        category = 'invalid_date'
                    else:
                        category = ('clock_skew' if abs(offset_ms) > MAX_OFFSET_MS
                                    else 'calibrated')
    if status == 429:
        limiter.trip('HTTP 429 during clock calibration', retry_after)
    end = {
        'schemaVersion': 2, 'kind': 'mca-clock-head-end',
        'requestId': request_id, 'runId': run_id, 'stage': stage,
        'targetEndpoint': target_endpoint, 'attempt': attempt,
        'endedAtUtc': _utc(ended_at),
        'elapsedMs': round(elapsed * 1000, 3) if math.isfinite(elapsed) else None,
        'httpStatus': status, 'finalUrlMatched': final_url == CLOCK_URL,
        'dateHeader': date_header, 'parsedDateUtc':
            parsed_date.astimezone(timezone.utc).isoformat() if parsed_date else None,
        'retryAfter': retry_after, 'category': category,
        'offsetMs': offset_ms if category == 'calibrated' else None,
    }
    # Failed end persistence is never treated as successful calibration.
    store.end(run_id, request_id, end)
    if category != 'calibrated':
        raise ClockCalibrationError(category)
    return ClockCalibration(offset_ms, ended_mono, request_id, attempt)


def calibrate(limiter, event_dir, *, run_id, stage, target_endpoint,
              opener=open_single_head, wall_time=time.time, monotonic=time.monotonic,
              timeout=10):
    """At most two serialized HEADs; only a classified transient gets attempt 2."""
    if (not RUN_ID.fullmatch(run_id) or not STAGE.fullmatch(stage)
            or not RUN_ID.fullmatch(target_endpoint)
            or type(limiter.max_requests) is not int
            or not 1 <= limiter.max_requests <= 60
            or not math.isfinite(limiter.interval) or limiter.interval < 60
            or not math.isfinite(limiter.jitter) or limiter.jitter < 0
            or getattr(limiter, 'hourly_state_path', None) is None
            or not math.isfinite(timeout) or timeout <= 0):
        raise ClockCalibrationError('invalid_calibration_contract')
    store = HeadEventStore(event_dir)
    for attempt in (1, 2):
        try:
            return _head_once(limiter, store, run_id=run_id, stage=stage,
                              target_endpoint=target_endpoint, attempt=attempt,
                              opener=opener, wall_time=wall_time,
                              monotonic=monotonic, timeout=timeout)
        except ClockCalibrationError as error:
            if attempt == 1 and error.category in TRANSIENT:
                continue
            raise
    raise AssertionError('unreachable')
