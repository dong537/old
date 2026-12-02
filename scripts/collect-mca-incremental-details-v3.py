"""Run the audited incremental queue with V3's explicit-expiry detail transport.

All source/cache/manifest rules and the shared site/controller locks come from
the frozen incremental collector. This wrapper only binds the new request
implementation; it never changes the previous collector on disk.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import traceback
import uuid

PROJECT = Path(__file__).resolve().parents[1]
INCREMENTAL_PATH = PROJECT / 'scripts/collect-mca-incremental-details.py'
TRANSPORT_PATH = PROJECT / 'scripts/fetch-mca-detail-expiry-v3.py'
CONTROLLER_PATH = PROJECT / 'scripts/run-mca-interleave-v3.py'
PRIVATE_ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
STATUS_REL = Path('batch-runs/interleave-v3.status.json')


def write_failure_diagnostic(root, run_id, stage, error):
    """Save a private traceback; a failed batch must never look clean."""
    directory = Path(root) / 'errors'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f'v3-child-{uuid.uuid4().hex}.json'
    payload = {
        'schemaVersion': 1, 'kind': 'mca-v3-unhandled-child-exception',
        'runId': run_id, 'stage': stage,
        'occurredAtUtc': datetime.now(timezone.utc).isoformat(),
        'errorType': type(error).__name__, 'error': str(error),
        'traceback': traceback.format_exc(),
        'publishable': False,
    }
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                   'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return path


def preflight(run_id, *, root=PRIVATE_ROOT, controller=None,
              stage='incremental-detail-controller'):
    """Require the reviewed, currently running V3 cycle before any request."""
    root = Path(root)
    status_path = root / STATUS_REL
    if not status_path.is_file():
        raise RuntimeError('V3 state missing; no request sent')
    raw = status_path.read_bytes()
    state = json.loads(raw)
    if not isinstance(state, dict):
        raise RuntimeError('V3 state invalid; no request sent')
    if stage not in ('incremental-detail-controller', 'first-page-controller'):
        raise RuntimeError('V3 child stage invalid; no request sent')
    active_id = ('activeDetailRunId' if stage == 'incremental-detail-controller'
                 else 'activeFirstPageRunId')
    if controller is None:
        controller = runpy.run_path(str(CONTROLLER_PATH),
                                    run_name='mca_v3_detail_child_guard')
    modules = controller['modules']() if 'modules' in controller else {}
    proof, digest = controller['verify_migration'](root, modules)
    if (state.get('kind') != 'mca-reviewed-interleave-v3'
            or state.get('phase') != 'running'
            or state.get('stage') != stage
            or state.get(active_id) != run_id
            or state.get('recoveryAttestationSha256') != digest
            or state.get('frozenV2StatusSha256') != proof['frozenV2StatusSha256']
            or state.get('v2Cycle1CheckpointSha256')
            != proof['v2Cycle1CheckpointSha256']
            or state.get('implementationSha256') != controller['implementation']()
            or state.get('publishable') is not False
            or status_path.read_bytes() != raw):
        raise RuntimeError('V3 state, active run or implementation differs; no request sent')


def load_runtime():
    incremental = runpy.run_path(str(INCREMENTAL_PATH),
                                 run_name='mca_v3_incremental_queue')
    transport = runpy.run_path(str(TRANSPORT_PATH),
                               run_name='mca_v3_expiry_transport')
    fetcher = incremental['FETCHER']
    fetcher['collect_detail'] = transport['bind_fetcher'](fetcher)
    return incremental


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--max-ids', type=int, default=1)
    parser.add_argument('--max-requests', type=int, default=6)
    parser.add_argument('--interval', type=float, default=60)
    parser.add_argument('--jitter', type=float, default=10)
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args(argv)
    preflight(args.run_id)
    runtime = load_runtime()
    try:
        status = runtime['run_batch'](
            runtime['SEED_PATH'], runtime['TREE_DIR'], runtime['FIRST_DIR'],
            runtime['OUTPUT_DIR'], args.run_id, max_ids=args.max_ids,
            max_requests=args.max_requests, interval=args.interval,
            jitter=args.jitter, timeout=args.timeout)
    except Exception as error:
        try:
            diagnostic = write_failure_diagnostic(
                PRIVATE_ROOT, args.run_id, 'incremental-detail-controller', error)
        except OSError as write_error:
            diagnostic = None
            diagnostic_error = type(write_error).__name__
        else:
            diagnostic_error = None
        print(json.dumps({
            'exitCode': 2, 'phase': 'failed', 'runId': args.run_id,
            'errorType': type(error).__name__,
            'diagnosticPath': str(diagnostic) if diagnostic else None,
            'diagnosticWriteError': diagnostic_error,
            'publishable': False,
        }, ensure_ascii=False), flush=True)
        return 2
    print(json.dumps(status, ensure_ascii=False), flush=True)
    return status['exitCode']


if __name__ == '__main__':
    raise SystemExit(main())
