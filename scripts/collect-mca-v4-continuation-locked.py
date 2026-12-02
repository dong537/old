"""Parameterized MCA continuation collectors; caller owns all three locks.

No command-line entry point. Only the new continuation controller grants the
in-process permit while holding stage, tree-controller and site locks. The
legacy source/cache/limiter code is loaded into this process but not modified
on disk; duplicate inner lock acquisitions are suppressed for one call.
"""

from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
import runpy

PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v4_continuation_first')
INC = runpy.run_path(str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                     run_name='mca_v4_continuation_detail')
TRANSPORT = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-detail-expiry-v3.py'),
                           run_name='mca_v4_continuation_detail_transport')
GREY_ADAPTER = runpy.run_path(
    str(PROJECT / 'scripts/collect-mca-v4-under-controller-lock.py'),
    run_name='mca_v4_continuation_safe_diagnostic')


def require_permit(root: Path, permit: object, stage: str) -> None:
    if (Path(root).resolve() != ROOT
            or getattr(permit, 'root', None) != ROOT
            or getattr(permit, 'active', None) is not True
            or getattr(permit, 'stage', None) != stage):
        raise RuntimeError('continuation controller/site lock permit missing')


def first_page(root: Path, run_id: str, *, permit: object,
               max_areas: int, max_requests: int) -> dict:
    require_permit(root, permit, 'first-page-controller')
    if (type(max_areas) is not int or not 1 <= max_areas <= 20
            or type(max_requests) is not int or not 2 <= max_requests <= 20
            or max_requests < min(max_areas + 1, 20)):
        raise ValueError('invalid bounded continuation first-page plan')
    root = Path(root).resolve()
    fetcher = FIRST['FETCHER']
    original_lock, original_fetch = fetcher['exclusive_run_lock'], fetcher['fetch_page']

    def checked_fetch(*args, **kwargs):
        try:
            return original_fetch(*args, **kwargs)
        except Exception as error:
            GREY_ADAPTER['diagnostic'](root, run_id, 'first-page-controller', error)
            raise

    fetcher['exclusive_run_lock'] = lambda _path: nullcontext()
    fetcher['fetch_page'] = checked_fetch
    try:
        return FIRST['run_batch'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119',
            run_id, max_areas=max_areas, max_requests=max_requests,
            interval=60, jitter=10, timeout=30)
    finally:
        fetcher['fetch_page'] = original_fetch
        fetcher['exclusive_run_lock'] = original_lock


def detail(root: Path, run_id: str, *, permit: object,
           max_ids: int, max_requests: int) -> dict:
    require_permit(root, permit, 'incremental-detail-controller')
    if (type(max_ids) is not int or not 1 <= max_ids <= 12
            or type(max_requests) is not int or not 3 <= max_requests <= 30):
        raise ValueError('invalid bounded continuation detail plan')
    root = Path(root).resolve()
    fetcher = INC['FETCHER']
    globals_ = INC['run_batch'].__globals__
    original_lock = fetcher['exclusive_run_lock']
    original_controller = globals_['CONTROLLER_LOCK']
    original_collect = fetcher['collect_detail']
    collect = TRANSPORT['bind_fetcher'](fetcher)

    def checked_collect(*args, **kwargs):
        try:
            return collect(*args, **kwargs)
        except Exception as error:
            GREY_ADAPTER['diagnostic'](
                root, run_id, 'incremental-detail-controller', error)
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
            run_id, max_ids=max_ids, max_requests=max_requests,
            interval=60, jitter=10, timeout=30)
    finally:
        globals_['CONTROLLER_LOCK'] = original_controller
        fetcher['collect_detail'] = original_collect
        fetcher['exclusive_run_lock'] = original_lock
