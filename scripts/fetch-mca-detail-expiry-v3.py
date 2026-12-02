"""Bounded MCA detail transport with one recovery for an explicit expired signature.

Bind this module to the active incremental collector's FETCHER dictionary so
its validation functions and exception classes remain identical. Importing this
file sends no request; the caller must hold the existing site/controller locks.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
from http.client import HTTPException, IncompleteRead
import json
import math
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid


PROJECT = Path(__file__).resolve().parents[1]
EXPIRED_MESSAGE = '请求已过期'
IDENTIFIER = re.compile(r'[A-Za-z0-9_-]{7,64}')


class _RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        # A redirect would silently spend a second HTTP request under one slot.
        return None


_SINGLE_REQUEST_OPENER = build_opener(_RejectRedirect())


def open_single_request(request, *, timeout):
    return _SINGLE_REQUEST_OPENER.open(request, timeout=timeout)


def _now_utc():
    return datetime.now(timezone.utc).isoformat()


def _diagnostic(fetcher, folder, kind, **fields):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path = Path(folder) / ('clock-events' if kind == 'clock-head' else 'errors')
    path = path / f'{stamp}-{uuid.uuid4().hex[:8]}.json'
    fetcher['save_json'](path, {'schemaVersion': 3, 'kind': kind, **fields})


def _raw_fields(raw):
    return {'responseSha256': hashlib.sha256(raw).hexdigest(),
            'rawBodyBase64': base64.b64encode(raw).decode('ascii')}


def _partial_bytes(error):
    return (error.partial if isinstance(error, IncompleteRead)
            and isinstance(error.partial, bytes) else b'')


def _read_http_error(error):
    if error.fp is None:
        return b'', None
    try:
        return error.read(), None
    except HTTPException as body_error:
        return _partial_bytes(body_error), type(body_error).__name__


class DetailClockV3:
    """One HEAD per calibration; its slot is charged before opening the URL."""

    def __init__(self, fetcher, folder, *, opener, timeout):
        self.fetcher = fetcher
        self.folder = Path(folder)
        self.opener = opener
        self.timeout = min(timeout, 10)
        self.offset_ms = None
        self.synced_at = None

    def _refresh(self, limiter):
        limiter.wait()
        url = self.fetcher['CLOCK_URL']
        request = Request(url, method='HEAD', headers={
            'Cache-Control': 'no-cache',
            'User-Agent': 'Mozilla/5.0 (compatible; eldercare-source-audit/1.0)',
        })
        requested_at = _now_utc()
        before = time.time()
        started = time.monotonic()
        status = None
        date_header = None
        retry_after = None
        raw = b''
        category = None
        final_url = None
        try:
            with self.opener(request, timeout=self.timeout) as response:
                status = response.status
                date_header = response.headers.get('Date')
                final_url = response.geturl() if hasattr(response, 'geturl') else url
        except HTTPError as error:
            status = error.code
            retry_after = error.headers.get('Retry-After') if error.headers else None
            if status == 429:
                limiter.trip('HTTP 429 during clock calibration', retry_after)
            raw, body_error = _read_http_error(error)
            category = f'http_{status}' + (f'_body_{body_error}' if body_error else '')
        except HTTPException as error:
            raw = _partial_bytes(error)
            category = type(error).__name__
        except (URLError, TimeoutError, OSError) as error:
            category = type(error).__name__
        after = time.time()
        elapsed = time.monotonic() - started
        if status == 429 and not limiter.blocked.is_set():
            limiter.trip('HTTP 429 during clock calibration', retry_after)
        offset_ms = None
        if category is None:
            if status != 200 or final_url != url:
                category = f'http_{status}_or_redirect'
            elif not date_header or elapsed > 5 or elapsed < 0:
                category = 'missing_date_or_slow_head'
            else:
                try:
                    date = parsedate_to_datetime(date_header)
                    if date.tzinfo is None:
                        raise ValueError('HTTP Date lacks timezone')
                    offset_ms = int((date.timestamp() + 0.5 - (before + after) / 2) * 1000)
                    if abs(offset_ms) > 60_000:
                        category = 'clock_skew'
                except (TypeError, ValueError, OverflowError, IndexError):
                    category = 'invalid_date'
        _diagnostic(self.fetcher, self.folder, 'clock-head',
                    requestedAtUtc=requested_at, endedAtUtc=_now_utc(),
                    httpStatus=status, responseDate=date_header,
                    elapsedMs=round(elapsed * 1000, 3),
                    category=category or 'calibrated', **_raw_fields(raw))
        if category is not None:
            raise self.fetcher['FetchError'](f'server clock calibration failed: {category}')
        self.offset_ms = offset_ms
        self.synced_at = time.monotonic()

    def timestamp_ms(self, limiter=None, refresh=True):
        horizon = ((limiter.interval + limiter.jitter + 5)
                   if refresh and limiter is not None else 0)
        stale = (self.synced_at is None or
                 time.monotonic() - self.synced_at + horizon >= 300)
        if stale:
            if not refresh or limiter is None:
                raise self.fetcher['FetchError'](
                    'server clock expired during request wait; no POST sent')
            self._refresh(limiter)
        return str(int(time.time() * 1000 + self.offset_ms))

    def force_refresh(self, limiter):
        self._refresh(limiter)


def _request_once(fetcher, endpoint, identifier, folder, limiter, timeout,
                  *, opener, clock):
    params = {'axbe0001': identifier}
    url = fetcher['API_BASE'] + endpoint
    clock.timestamp_ms(limiter)
    limiter.wait()
    # The signature is made after the pacing wait, never before it.
    timestamp = clock.timestamp_ms(None, False)
    headers = fetcher['signed_headers'](timestamp)
    request = Request(url, data=urlencode(params).encode(),
                      headers=headers, method='POST')
    requested_at = _now_utc()
    started = time.monotonic()
    status = None
    response_date = None
    raw = b''
    category = None
    retry_after = None
    final_url = None
    try:
        with opener(request, timeout=timeout) as response:
            status = response.status
            response_date = response.headers.get('Date')
            final_url = response.geturl() if hasattr(response, 'geturl') else url
            raw = response.read()
    except HTTPError as error:
        status = error.code
        retry_after = error.headers.get('Retry-After') if error.headers else None
        if status == 429:
            limiter.trip('HTTP 429; Retry-After=' + str(retry_after), retry_after)
        raw, body_error = _read_http_error(error)
        category = f'http_{status}' + (f'_body_{body_error}' if body_error else '')
    except HTTPException as error:
        raw = _partial_bytes(error)
        category = type(error).__name__
    except (URLError, TimeoutError, OSError) as error:
        category = type(error).__name__
    elapsed = time.monotonic() - started
    if status == 429 and not limiter.blocked.is_set():
        limiter.trip('HTTP 429; Retry-After=' + str(retry_after), retry_after)
    evidence = {
        'requestedAtUtc': requested_at, 'endedAtUtc': _now_utc(),
        'endpoint': endpoint, 'params': params, 'httpStatus': status,
        'responseDate': response_date, 'signedTimestampMs': timestamp,
        'elapsedMs': round(elapsed * 1000, 3), **_raw_fields(raw),
    }
    if category is not None or status != 200 or final_url != url:
        category = category or 'unexpected_status_or_redirect'
        _diagnostic(fetcher, folder, 'detail-post-error',
                    category=category, **evidence)
        raise fetcher['FetchError'](f'{endpoint}: {category}')
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeError) as error:
        _diagnostic(fetcher, folder, 'detail-post-error',
                    category='invalid_json', **evidence)
        raise fetcher['FetchError'](f'{endpoint}: invalid JSON') from error
    if not isinstance(payload, dict) or type(payload.get('code')) is not int or payload['code'] != 0:
        code = payload.get('code') if isinstance(payload, dict) else 'invalid'
        message = payload.get('msg') if isinstance(payload, dict) else None
        _diagnostic(fetcher, folder, 'detail-post-error',
                    category='business_error',
                    businessCode=code if type(code) in (int, str) else type(code).__name__,
                    message=''.join(c if c.isprintable() else ' ' for c in message)[:160]
                    if isinstance(message, str) else '', **evidence)
        if type(code) is int and code == 1 and message == EXPIRED_MESSAGE:
            return None
        raise fetcher['FetchError'](f'{endpoint}: business code {code}')
    return {
        'schemaVersion': 1, 'fetchedAtUtc': _now_utc(),
        'requestedAtUtc': requested_at, 'responseDate': response_date,
        'signedTimestampMs': timestamp,
        'request': {'url': url, 'method': 'POST', 'params': params},
        'httpStatus': status, 'responseSha256': evidence['responseSha256'],
        'rawBodyBase64': evidence['rawBodyBase64'], 'response': payload,
        'elapsedMs': evidence['elapsedMs'],
    }


def bind_fetcher(fetcher, *, opener=None, head_opener=None, clock=None):
    """Return a legacy-signature detail collector using this fetcher's classes."""
    post_open = opener or open_single_request
    head_open = head_opener or open_single_request
    active_clock = clock
    clock_folder = None

    def collect_detail(identifier, folder, limiter, timeout, attempts, *, preserve_raw=True):
        nonlocal active_clock, clock_folder
        if (not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier)
                or type(attempts) is not int or attempts != 1
                or preserve_raw is not True or not math.isfinite(timeout) or timeout <= 0
                or not math.isfinite(limiter.interval) or limiter.interval < 60
                or not math.isfinite(limiter.jitter) or limiter.jitter < 0
                or limiter.interval + limiter.jitter + 5 >= 300
                or type(limiter.max_requests) is not int
                or not 1 <= limiter.max_requests <= 30
                or limiter.hourly_state_path is None):
            raise ValueError('invalid bounded V3 detail request contract')
        folder = Path(folder)
        if clock is None and (active_clock is None or clock_folder != folder):
            active_clock = DetailClockV3(fetcher, folder, opener=head_open, timeout=timeout)
            clock_folder = folder
        response = {}
        for name in fetcher['DETAIL_PATHS']:
            checkpoint = folder / 'detail-checkpoints' / identifier / f'{name}.json'
            was_cached = checkpoint.exists()
            if was_cached:
                wrapper = fetcher['load_json'](checkpoint)
            else:
                wrapper = _request_once(fetcher, name, identifier, folder,
                                        limiter, timeout, opener=post_open,
                                        clock=active_clock)
                if wrapper is None:
                    active_clock.force_refresh(limiter)
                    wrapper = _request_once(fetcher, name, identifier, folder,
                                            limiter, timeout, opener=post_open,
                                            clock=active_clock)
                    if wrapper is None:
                        raise fetcher['FetchError'](f'{name}: business code 1')
            request = wrapper.get('request') if isinstance(wrapper, dict) else None
            if (not isinstance(request, dict)
                    or request.get('url') != fetcher['API_BASE'] + name
                    or request.get('method') != 'POST'):
                raise fetcher['FetchError'](f'{name}: detail request provenance invalid')
            try:
                fetcher['checked_detail_endpoint'](name, identifier, wrapper)
            except fetcher['FetchError']:
                if not was_cached:
                    _diagnostic(fetcher, folder, 'detail-post-error',
                                category='invalid_detail_payload', endpoint=name,
                                params={'axbe0001': identifier},
                                requestedAtUtc=wrapper['requestedAtUtc'],
                                endedAtUtc=wrapper['fetchedAtUtc'],
                                httpStatus=wrapper['httpStatus'],
                                responseDate=wrapper['responseDate'],
                                signedTimestampMs=wrapper['signedTimestampMs'],
                                elapsedMs=wrapper['elapsedMs'],
                                responseSha256=wrapper['responseSha256'],
                                rawBodyBase64=wrapper['rawBodyBase64'])
                raise
            try:
                raw = base64.b64decode(wrapper['rawBodyBase64'], validate=True)
                decoded = json.loads(raw)
            except (KeyError, TypeError, ValueError, UnicodeError) as error:
                raise fetcher['FetchError'](
                    f'{name}: raw detail response missing or invalid') from error
            if (decoded != wrapper['response'] or
                    hashlib.sha256(raw).hexdigest() != wrapper['responseSha256']):
                raise fetcher['FetchError'](
                    f'{name}: raw detail response differs from checkpoint')
            if not was_cached:
                fetcher['save_json'](checkpoint, wrapper)
            response[name] = wrapper
        fetcher['save_json'](folder / 'details' / f'{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': _now_utc(), 'endpoints': response,
        })
        return identifier

    return collect_detail


# Direct use remains possible; the incremental wrapper should bind its own
# FETCHER dictionary so exception identities and validators match exactly.
FETCHER = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-institutions.py'),
                        run_name='mca_detail_expiry_v3_legacy_contract')
collect_detail = bind_fetcher(FETCHER)
