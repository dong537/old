"""Serially run bounded official-area first-page passes until cached.

This controller never bypasses 429 or starts itself. The child collector owns
the site lock, cooldown, signed requests and shared rolling-hour budget.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = PROJECT / 'data' / 'private' / 'mca-institutions-2026-11-18'
OUTPUT_DIR = PRIVATE_ROOT / 'national-area-first-pages-20261119'
COLLECTOR_PATH = PROJECT / 'scripts' / 'collect-mca-area-first-pages.py'
COLLECTOR = runpy.run_path(str(COLLECTOR_PATH), run_name='mca_first_pages')
TREE_AUTO = runpy.run_path(str(PROJECT / 'scripts' / 'run-mca-tree-auto-resume.py'),
                           run_name='mca_tree_auto_helpers')
controller_lock = TREE_AUTO['controller_lock']
wait_for_capacity = TREE_AUTO['wait_for_capacity']
PREFIX = re.compile(r'firstpage-[0-9]{8}-auto\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
REVIEWED_FAILED_RUN = 'firstpage-20261119-auto-0002'
REVIEWED_SUCCESSOR_RUN = 'firstpage-20261119-auto-0003'
SECOND_REVIEWED_FAILED_RUN = 'firstpage-20261119-auto-0005'
SECOND_REVIEWED_SUCCESSOR_RUN = 'firstpage-20261119-auto-0006'


def verify_reviewed_recovery(output_dir, run_id):
    if run_id != REVIEWED_FAILED_RUN:
        raise RuntimeError('no reviewed recovery for this first-page run')
    recovery = runpy.run_path(
        str(PROJECT / 'scripts/attest-mca-firstpage-0002-recovery.py'),
        run_name='mca_firstpage_recovery_verify')
    root = Path(output_dir).parent
    attestation_sha = recovery['verify_attestation'](root, run_id)
    try:
        stage = read_status(root / 'batch-runs/stage-handoff.status.json')
    except RuntimeError as error:
        raise RuntimeError('Stage handoff recovery state missing') from error
    successor_exists = (Path(output_dir) / 'batch-runs' /
                        f'{REVIEWED_SUCCESSOR_RUN}.status.json').exists()
    if (stage.get('priorRecoveryAttestationSha256') != attestation_sha
            or (not successor_exists and
                (stage.get('phase') != 'running'
                 or stage.get('stage') != 'first-page-controller'))
            or (successor_exists and stage.get('phase') not in
                ('running', 'finished', 'blocked'))):
        raise RuntimeError('Stage handoff recovery link differs')
    return attestation_sha


def verify_second_reviewed_recovery(output_dir, run_id):
    if run_id != SECOND_REVIEWED_FAILED_RUN:
        raise RuntimeError('no reviewed recovery for this first-page run')
    recovery = runpy.run_path(
        str(PROJECT / 'scripts/attest-mca-firstpage-0005-recovery.py'),
        run_name='mca_firstpage_second_recovery_verify')
    root = Path(output_dir).parent
    attestation_sha = recovery['verify_attestation'](root, run_id)
    stage = read_status(root / 'batch-runs/stage-handoff.status.json')
    successor_exists = (Path(output_dir) / 'batch-runs' /
                        f'{SECOND_REVIEWED_SUCCESSOR_RUN}.status.json').exists()
    if (stage.get('priorFirstPage0005RecoverySha256') != attestation_sha
            or (not successor_exists and
                (stage.get('phase') != 'running'
                 or stage.get('stage') != 'first-page-controller'))
            or (successor_exists and stage.get('phase') not in
                ('running', 'finished', 'blocked'))):
        raise RuntimeError('Stage handoff second recovery link differs')
    return attestation_sha


def read_status(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise RuntimeError(f'{path.name}: status missing or unreadable') from error
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: status invalid')
    return value


def clean_partial(status):
    return (type(status.get('exitCode')) is int and status['exitCode'] == 1
            and type(status.get('pendingAreas')) is int
            and status['pendingAreas'] > 0
            and status.get('rateLimited') is False
            and status.get('error') is None)


def clean_complete(status):
    return (type(status.get('exitCode')) is int and status['exitCode'] == 0
            and type(status.get('pendingAreas')) is int
            and status['pendingAreas'] == 0
            and status.get('rateLimited') is False
            and status.get('error') is None)


def resume_state(output_dir, prefix, max_batches):
    """Trust only a consecutive chain of independently audited child runs."""
    paths = list((output_dir / 'batch-runs').glob(f'{prefix}-*.status.json'))
    indexed = {}
    for path in paths:
        match = re.fullmatch(re.escape(prefix) + r'-([0-9]{4})\.status\.json',
                             path.name)
        if match is None:
            raise RuntimeError('unexpected first-page batch status name')
        indexed[int(match.group(1))] = path
    if indexed and sorted(indexed) != list(range(1, max(indexed) + 1)):
        raise RuntimeError('first-page batch sequence has a gap')
    if len(indexed) > max_batches:
        raise RuntimeError('existing first-page batches exceed configured ceiling')
    seed_sha = None
    completed = False
    reviewed_sha = None
    second_reviewed_sha = None
    for number in sorted(indexed):
        run_id = f'{prefix}-{number:04d}'
        status = read_status(indexed[number])
        if status.get('phase') != 'finished':
            raise RuntimeError(f'{run_id}: unfinished child run; manual audit required')
        if status.get('runId') != run_id or not SHA.fullmatch(
                str(status.get('sourceSeedSha256', ''))):
            raise RuntimeError(f'{run_id}: seed provenance differs or is missing')
        if seed_sha is None:
            seed_sha = status['sourceSeedSha256']
        elif seed_sha != status['sourceSeedSha256']:
            raise RuntimeError(f'{run_id}: seed changed across batches')
        if completed:
            raise RuntimeError('batch exists after all first pages cached')
        if run_id == REVIEWED_SUCCESSOR_RUN and reviewed_sha is not None:
            if status.get('priorRecoveryAttestationSha256') != reviewed_sha:
                raise RuntimeError('reviewed first-page recovery link differs')
        if run_id == SECOND_REVIEWED_SUCCESSOR_RUN and second_reviewed_sha is not None:
            if status.get('priorRecoveryAttestationSha256') != second_reviewed_sha:
                raise RuntimeError('second reviewed first-page recovery link differs')
        if clean_complete(status):
            completed = True
        elif clean_partial(status):
            pass
        elif run_id == REVIEWED_FAILED_RUN:
            reviewed_sha = verify_reviewed_recovery(output_dir, run_id)
            if not SHA.fullmatch(str(reviewed_sha)):
                raise RuntimeError('reviewed first-page recovery hash invalid')
        elif run_id == SECOND_REVIEWED_FAILED_RUN:
            second_reviewed_sha = verify_second_reviewed_recovery(output_dir, run_id)
            if not SHA.fullmatch(str(second_reviewed_sha)):
                raise RuntimeError('second reviewed first-page recovery hash invalid')
        else:
            raise RuntimeError(f'{run_id}: failed child batch; no retry')
    return len(indexed) + 1, completed, seed_sha


def preflight():
    """Reject active tree collection or stale/incomplete official seeds."""
    root = PRIVATE_ROOT
    with COLLECTOR['FETCHER']['exclusive_run_lock'](root):
        COLLECTOR['FETCHER']['enforce_site_cooldown'](root)
        _document, sha = COLLECTOR['load_verified_seeds'](
            COLLECTOR['SEED_PATH'], COLLECTOR['TREE_DIR'])
        COLLECTOR['require_hourly_ledger'](root)
    return sha


def emit(exit_code, reason, **details):
    print(json.dumps({'exitCode': exit_code, 'reason': reason, **details},
                     ensure_ascii=False), flush=True)
    return exit_code


def verify_completed_cache(expected_seed_sha):
    """Reaudit byte evidence and the entire manifest before trusting completion."""
    with COLLECTOR['FETCHER']['exclusive_run_lock'](PRIVATE_ROOT):
        COLLECTOR['FETCHER']['enforce_site_cooldown'](PRIVATE_ROOT)
        document, seed_sha = COLLECTOR['load_verified_seeds'](
            COLLECTOR['SEED_PATH'], COLLECTOR['TREE_DIR'])
        if seed_sha != expected_seed_sha:
            raise RuntimeError('official seed changed during completion audit')
        manifest = COLLECTOR['read_json'](OUTPUT_DIR / 'manifest.json')
        observations = COLLECTOR['scan_cache'](OUTPUT_DIR, document['seeds'], seed_sha)
        expected = COLLECTOR['progress_document'](
            COLLECTOR['SEED_PATH'], seed_sha, document['seeds'], observations)
        if not expected['allFirstPagesCached']:
            raise RuntimeError('completed first-page chain has missing checkpoints')
        # Recomputed time is not a source field; all coverage, hashes, source
        # paths and observations must match the current audited cache exactly.
        expected.pop('auditedAtUtc')
        manifest.pop('auditedAtUtc', None)
        if manifest != expected:
            raise RuntimeError('completed first-page manifest differs from audited cache')


def audit_yield_cache(expected_seed_sha, *, allow_empty=False):
    """Read the current manifest and original pages under the site lock."""
    with COLLECTOR['FETCHER']['exclusive_run_lock'](PRIVATE_ROOT):
        COLLECTOR['FETCHER']['enforce_site_cooldown'](PRIVATE_ROOT)
        document, seed_sha = COLLECTOR['load_verified_seeds'](
            COLLECTOR['SEED_PATH'], COLLECTOR['TREE_DIR'])
        if seed_sha != expected_seed_sha:
            raise RuntimeError('official seed changed at yield audit')
        path = OUTPUT_DIR / 'manifest.json'
        manifest_raw = path.read_bytes() if path.exists() else None
        observations = COLLECTOR['scan_cache'](OUTPUT_DIR, document['seeds'], seed_sha)
        if manifest_raw is None:
            if not allow_empty or observations:
                raise RuntimeError('yield manifest missing for cached pages')
        else:
            manifest = json.loads(manifest_raw)
            expected = COLLECTOR['progress_document'](
                COLLECTOR['SEED_PATH'], seed_sha, document['seeds'], observations)
            expected.pop('auditedAtUtc')
            manifest.pop('auditedAtUtc', None)
            if manifest != expected or path.read_bytes() != manifest_raw:
                raise RuntimeError('yield manifest differs from audited cache')
        return document, observations, manifest_raw


def verify_yield_checkpoint(status, expected_seed_sha, before, *,
                            max_areas, max_requests):
    """Bind this child status to precisely the pages added by that child."""
    document, observations, manifest_raw = audit_yield_cache(expected_seed_sha)
    prior_document, prior_observations, _prior_raw = before
    ordered_codes = [seed['sbcode'] for seed in document['seeds']]
    pending_before = [code for code in ordered_codes if code not in prior_observations]
    added_codes = [code for code in ordered_codes
                   if code in observations and code not in prior_observations]
    attempted = status.get('attemptedAreas')
    new_count = len(added_codes)
    requests = status.get('requestsThisRun')
    if (document != prior_document or status.get('phase') != 'finished'
            or type(status.get('seedCount')) is not int
            or status['seedCount'] != len(ordered_codes)
            or type(status.get('reusedCache')) is not int
            or status['reusedCache'] != len(prior_observations)
            or type(status.get('newlySaved')) is not int
            or status['newlySaved'] != new_count
            or status['pendingAreas'] != len(ordered_codes) - len(observations)
            or type(attempted) is not int or not 1 <= attempted <= max_areas
            or attempted not in (new_count, new_count + 1)
            or attempted > len(pending_before)
            or status.get('lastAreaCode') != pending_before[attempted - 1]
            or added_codes != pending_before[:new_count]
            or type(status.get('requestBudgetReached')) is not bool
            or (attempted > new_count and not status['requestBudgetReached'])
            or type(requests) is not int or not 0 <= requests <= max_requests
            or any(observations.get(code) != prior
                   for code, prior in prior_observations.items())):
        raise RuntimeError('yield child status and manifest page mapping differ')
    status_path = OUTPUT_DIR / 'batch-runs' / f"{status['runId']}.status.json"
    status_raw = status_path.read_bytes()
    if (json.loads(status_raw) != status
            or (OUTPUT_DIR / 'manifest.json').read_bytes() != manifest_raw):
        raise RuntimeError('yield checkpoint changed during final verification')
    return {
        'sourceSeedSha256': expected_seed_sha,
        'manifestSha256': hashlib.sha256(manifest_raw).hexdigest(),
        'lastStatusSha256': hashlib.sha256(status_raw).hexdigest(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-prefix', required=True)
    parser.add_argument('--max-batches', type=int, default=200)
    parser.add_argument('--yield-after-clean-batches', type=int, default=0)
    parser.add_argument('--batch-max-areas', type=int, default=20)
    parser.add_argument('--batch-max-requests', type=int, default=20)
    args = parser.parse_args(argv)
    if not PREFIX.fullmatch(args.batch_prefix):
        parser.error('batch prefix must be firstpage-YYYYMMDD-auto')
    if not 1 <= args.max_batches <= 9999:
        parser.error('max-batches must be 1..9999')
    if not 0 <= args.yield_after_clean_batches <= 9999:
        parser.error('yield-after-clean-batches must be 0..9999')
    if not 1 <= args.batch_max_areas <= 20 or not 1 <= args.batch_max_requests <= 20:
        parser.error('batch-max-areas and batch-max-requests must be 1..20')
    runs = OUTPUT_DIR / 'batch-runs'
    stop_file = runs / f'{args.batch_prefix}.stop'
    try:
        # Shared controller lock keeps the tree controller from running at
        # the same time; child requests additionally take the site lock.
        with controller_lock(PRIVATE_ROOT / 'batch-runs'):
            next_number, complete, previous_sha = resume_state(
                OUTPUT_DIR, args.batch_prefix, args.max_batches)
            if stop_file.exists():
                return emit(3, 'stop file present', stopFile=str(stop_file))
            current_sha = preflight()
            if previous_sha is not None and current_sha != previous_sha:
                raise RuntimeError('official seed changed since prior child batch')
            if complete:
                verify_completed_cache(current_sha)
                return emit(0, 'all first pages already cached',
                            batches=next_number - 1)
            clean_batches = 0
            while next_number <= args.max_batches:
                if stop_file.exists():
                    return emit(3, 'stop file present', stopFile=str(stop_file))
                if not wait_for_capacity(PRIVATE_ROOT, stop_file):
                    return emit(3, 'stop file present', stopFile=str(stop_file))
                if current_sha != preflight():
                    raise RuntimeError('official seed changed while waiting')
                before = (audit_yield_cache(current_sha, allow_empty=True)
                          if args.yield_after_clean_batches else None)
                run_id = f'{args.batch_prefix}-{next_number:04d}'
                command = [str(sys.executable), str(COLLECTOR_PATH),
                           '--run-id', run_id, '--max-areas', str(args.batch_max_areas),
                           '--max-requests', str(args.batch_max_requests), '--interval', '60',
                           '--jitter', '10']
                reviewed_sha = None
                second_reviewed_sha = None
                if run_id == REVIEWED_SUCCESSOR_RUN:
                    reviewed_sha = verify_reviewed_recovery(OUTPUT_DIR, REVIEWED_FAILED_RUN)
                    command += ['--prior-recovery-attestation-sha256', reviewed_sha]
                if run_id == SECOND_REVIEWED_SUCCESSOR_RUN:
                    second_reviewed_sha = verify_second_reviewed_recovery(
                        OUTPUT_DIR, SECOND_REVIEWED_FAILED_RUN)
                    command += ['--prior-recovery-attestation-sha256', second_reviewed_sha]
                child = subprocess.run(command, cwd=PROJECT, check=False,
                                       timeout=3600)
                status = read_status(runs / f'{run_id}.status.json')
                if (status.get('runId') != run_id
                        or status.get('sourceSeedSha256') != current_sha
                        or (reviewed_sha is not None and
                            status.get('priorRecoveryAttestationSha256') != reviewed_sha)
                        or (second_reviewed_sha is not None and
                            status.get('priorRecoveryAttestationSha256') != second_reviewed_sha)):
                    raise RuntimeError(f'{run_id}: child status provenance differs')
                if child.returncode == 0 and clean_complete(status):
                    if args.yield_after_clean_batches:
                        verify_completed_cache(current_sha)
                    return emit(0, 'all official-area first pages cached',
                                lastRunId=run_id, batches=next_number)
                if child.returncode != 1 or not clean_partial(status):
                    raise RuntimeError(f'{run_id}: child failed or uncertain; no retry')
                if args.yield_after_clean_batches:
                    checkpoint = verify_yield_checkpoint(
                        status, current_sha, before, max_areas=args.batch_max_areas,
                        max_requests=args.batch_max_requests)
                    clean_batches += 1
                    if clean_batches >= args.yield_after_clean_batches:
                        return emit(5, 'verified clean batch boundary; controller yielded',
                                    lastRunId=run_id, batches=next_number,
                                    cleanBatchesThisInvocation=clean_batches,
                                    pendingAreas=status['pendingAreas'], **checkpoint)
                emit(1, 'bounded batch finished; continuing after capacity check',
                     lastRunId=run_id, batches=next_number,
                     pendingAreas=status['pendingAreas'])
                next_number += 1
            return emit(4, 'configured batch ceiling reached',
                        batches=args.max_batches)
    except KeyboardInterrupt:
        return emit(130, 'interrupted; inspect child status before restart')
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        return emit(2, f'{type(error).__name__}: {error}')


if __name__ == '__main__':
    raise SystemExit(main())
