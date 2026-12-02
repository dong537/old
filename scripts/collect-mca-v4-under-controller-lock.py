"""Run one V4 grey batch while the caller already owns all MCA locks.

There is no CLI. The V4 controller holds stage, detail-controller, and site
locks in that order. The older collectors normally acquire the latter locks
internally; this adapter suppresses only those duplicate in-memory acquisitions
for the duration of one call. Their limiter, transport and raw-cache code are
otherwise unchanged. It never changes any older script on disk.
"""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import uuid

PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v4_under_lock_first')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                     run_name='mca_v4_under_lock_incremental')
DETAIL_TRANSPORT = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-detail-expiry-v3.py'),
                                  run_name='mca_v4_under_lock_detail_transport')


def require_permit(root: Path, permit: object, stage: str) -> None:
    if (Path(root).resolve() != ROOT
            or getattr(permit, 'root', None) != ROOT
            or getattr(permit, 'active', None) is not True
            or getattr(permit, 'stage', None) != stage):
        raise RuntimeError('V4 site/controller lock permit missing')


def diagnostic(root: Path, run_id: str, stage: str, error: Exception) -> None:
    """Capture only exception classes; never persist URL, headers or secrets."""
    cause = getattr(error, '__cause__', None)
    reason = getattr(cause, 'reason', None)
    payload = {
        'schemaVersion': 1, 'kind': 'mca-v4-safe-request-failure',
        'runId': run_id, 'stage': stage,
        'recordedAtUtc': datetime.now(timezone.utc).isoformat(),
        'errorType': type(error).__name__,
        'causeType': type(cause).__name__ if cause is not None else None,
        'causeReasonType': type(reason).__name__ if reason is not None else None,
        'httpStatus': getattr(cause, 'code', None)
                      if isinstance(getattr(cause, 'code', None), int) else None,
        'publishable': False,
    }
    path = Path(root) / 'errors' / ('v4-' + uuid.uuid4().hex + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def first_page(root: Path, run_id: str, *, permit: object) -> dict:
    require_permit(root, permit, 'first-page-controller')
    root = Path(root).resolve()
    fetcher = FIRST['FETCHER']
    original_lock, original_fetch = fetcher['exclusive_run_lock'], fetcher['fetch_page']

    def checked_fetch(*args, **kwargs):
        try:
            return original_fetch(*args, **kwargs)
        except Exception as error:
            diagnostic(root, run_id, 'first-page-controller', error)
            raise

    fetcher['exclusive_run_lock'] = lambda _path: nullcontext()
    fetcher['fetch_page'] = checked_fetch
    try:
        return FIRST['run_batch'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119',
            run_id, max_areas=1, max_requests=2,
            interval=60, jitter=10, timeout=30)
    finally:
        fetcher['fetch_page'] = original_fetch
        fetcher['exclusive_run_lock'] = original_lock


def detail(root: Path, run_id: str, *, permit: object) -> dict:
    require_permit(root, permit, 'incremental-detail-controller')
    root = Path(root).resolve()
    fetcher = INC['FETCHER']
    globals_ = INC['run_batch'].__globals__
    original_lock = fetcher['exclusive_run_lock']
    original_controller = globals_['CONTROLLER_LOCK']
    original_collect = fetcher['collect_detail']
    collect = DETAIL_TRANSPORT['bind_fetcher'](fetcher)

    def checked_collect(*args, **kwargs):
        try:
            return collect(*args, **kwargs)
        except Exception as error:
            diagnostic(root, run_id, 'incremental-detail-controller', error)
            raise

    fetcher['exclusive_run_lock'] = lambda _path: nullcontext()
    fetcher['collect_detail'] = checked_collect
    globals_['CONTROLLER_LOCK'] = lambda _path: nullcontext()
    try:
        return INC['run_batch'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119',
            root / 'national-incremental-details-20261119',
            run_id, max_ids=1, max_requests=6,
            interval=60, jitter=10, timeout=30)
    finally:
        globals_['CONTROLLER_LOCK'] = original_controller
        fetcher['collect_detail'] = original_collect
        fetcher['exclusive_run_lock'] = original_lock
