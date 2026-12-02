"""Bounded V6 detail transport for opaque IDs already proved by list originals.

Importing this module sends no requests. The controller must attest the ID and
hold the site locks before calling a bound collector. This module only widens
the V3 syntax gate; it reuses its calibrated single-request HTTP path verbatim.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
V3 = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-detail-expiry-v3.py'),
                    run_name='mca_v6_transport_v3_primitives')
ID = runpy.run_path(str(PROJECT / 'scripts/mca-institution-id-v6.py'),
                    run_name='mca_v6_transport_id_contract')


def bind_fetcher(fetcher, *, opener=None, head_opener=None, clock=None):
    """Bind V3 clock/HTTP primitives with explicit V6 ID validation."""
    post_open = opener or V3['open_single_request']
    head_open = head_opener or V3['open_single_request']
    active_clock = clock
    clock_folder = None

    def collect_detail(identifier, folder, limiter, timeout, attempts,
                       *, preserve_raw=True):
        nonlocal active_clock, clock_folder
        if (not ID['is_supported_id'](identifier)
                or type(attempts) is not int or attempts != 1
                or preserve_raw is not True or not math.isfinite(timeout)
                or timeout <= 0 or not math.isfinite(limiter.interval)
                or limiter.interval < 60 or not math.isfinite(limiter.jitter)
                or limiter.jitter < 0
                or limiter.interval + limiter.jitter + 5 >= 300
                or type(limiter.max_requests) is not int
                or not 1 <= limiter.max_requests <= 6
                or limiter.hourly_state_path is None):
            raise ValueError('invalid bounded V6 detail request contract')
        folder = Path(folder)
        if clock is None and (active_clock is None or clock_folder != folder):
            active_clock = V3['DetailClockV3'](
                fetcher, folder, opener=head_open, timeout=timeout)
            clock_folder = folder
        response = {}
        for name in fetcher['DETAIL_PATHS']:
            checkpoint = folder / 'detail-checkpoints' / identifier / f'{name}.json'
            was_cached = checkpoint.exists()
            if was_cached:
                wrapper = fetcher['load_json'](checkpoint)
            else:
                wrapper = V3['_request_once'](
                    fetcher, name, identifier, folder, limiter, timeout,
                    opener=post_open, clock=active_clock)
                if wrapper is None:
                    active_clock.force_refresh(limiter)
                    wrapper = V3['_request_once'](
                        fetcher, name, identifier, folder, limiter, timeout,
                        opener=post_open, clock=active_clock)
                    if wrapper is None:
                        raise fetcher['FetchError'](f'{name}: business code 1')
            request = wrapper.get('request') if isinstance(wrapper, dict) else None
            if (not isinstance(request, dict)
                    or request.get('url') != fetcher['API_BASE'] + name
                    or request.get('method') != 'POST'):
                raise fetcher['FetchError'](
                    f'{name}: detail request provenance invalid')
            try:
                fetcher['checked_detail_endpoint'](name, identifier, wrapper)
            except fetcher['FetchError']:
                if not was_cached:
                    V3['_diagnostic'](
                        fetcher, folder, 'detail-post-error',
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
            if (decoded != wrapper['response']
                    or hashlib.sha256(raw).hexdigest()
                    != wrapper['responseSha256']):
                raise fetcher['FetchError'](
                    f'{name}: raw detail response differs from checkpoint')
            if not was_cached:
                fetcher['save_json'](checkpoint, wrapper)
            response[name] = wrapper
        fetcher['save_json'](folder / 'details' / f'{identifier}.json', {
            'schemaVersion': 1, 'institutionId': identifier,
            'fetchedAtUtc': datetime.now(timezone.utc).isoformat(),
            'endpoints': response,
        })
        return identifier

    return collect_detail
