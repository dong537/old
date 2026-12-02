"""Run the frozen MCA first-page collector under V3's failure contract.

The old collector owns raw pages, locks and budget. This wrapper requires the
reviewed V3 running state and turns any otherwise-uncaught ordinary exception
into an unmistakable child exit code 2 with a private diagnostic.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import runpy

PROJECT = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
FIRST_PATH = PROJECT / 'scripts/collect-mca-area-first-pages.py'
GATE_PATH = PROJECT / 'scripts/collect-mca-incremental-details-v3.py'
GATE = runpy.run_path(str(GATE_PATH), run_name='mca_v3_first_child_gate')


def preflight(run_id):
    return GATE['preflight'](run_id, stage='first-page-controller')


def load_runtime():
    return runpy.run_path(str(FIRST_PATH), run_name='mca_v3_first_page_queue')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--max-areas', type=int, default=20)
    parser.add_argument('--max-requests', type=int, default=20)
    parser.add_argument('--interval', type=float, default=60)
    parser.add_argument('--jitter', type=float, default=10)
    parser.add_argument('--timeout', type=float, default=30)
    args = parser.parse_args(argv)
    preflight(args.run_id)
    runtime = load_runtime()
    try:
        status = runtime['run_batch'](
            runtime['SEED_PATH'], runtime['TREE_DIR'], runtime['OUTPUT_DIR'],
            args.run_id, max_areas=args.max_areas, max_requests=args.max_requests,
            interval=args.interval, jitter=args.jitter, timeout=args.timeout)
    except Exception as error:
        try:
            diagnostic = GATE['write_failure_diagnostic'](
                PRIVATE_ROOT, args.run_id, 'first-page-controller', error)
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
