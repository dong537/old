"""Advance one audited MCA page/detail batch per periodic invocation.

This local scheduler sends no request itself. Each child rechecks the shared
site lock, cooldown and hourly ledger. A nonclean child or stale running state
blocks automatic retry; no private observation becomes a published snapshot.
"""

from __future__ import annotations

import json
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path
import runpy
import subprocess
import sys


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data' / 'private' / 'mca-institutions-2026-11-18'
FIRST_DIR = ROOT / 'national-area-first-pages-20261119'
FIRST_AUTO = runpy.run_path(
    str(PROJECT / 'scripts' / 'run-mca-area-first-pages-auto.py'),
    run_name='mca_stage_first_auto')
STAGE_HANDOFF = runpy.run_path(
    str(PROJECT / 'scripts' / 'run-mca-stage-handoff.py'),
    run_name='mca_observed_stage_ceiling')
FOLLOWUP_AUTO = runpy.run_path(
    str(PROJECT / 'scripts' / 'run-mca-area-followup-auto.py'),
    run_name='mca_stage_followup_auto')
DETAIL_AUTO = runpy.run_path(
    str(PROJECT / 'scripts' / 'run-mca-observed-details-auto.py'),
    run_name='mca_stage_detail_auto')
BASELINE = runpy.run_path(
    str(PROJECT / 'scripts' / 'build-mca-detail-promotion-baseline.py'),
    run_name='mca_stage_detail_promotion')
PROBE = runpy.run_path(
    str(PROJECT / 'scripts' / 'probe-mca-level3-children.py'),
    run_name='mca_stage_level3_probe')
OVERLAY = runpy.run_path(
    str(PROJECT / 'scripts' / 'collect-mca-level4-observed.py'),
    run_name='mca_stage_level4_observed')
NORMALIZER = runpy.run_path(
    str(PROJECT / 'scripts' / 'normalize-mca-observed-private.py'),
    run_name='mca_stage_private_normalizer')
LOSSLESS = runpy.run_path(
    str(PROJECT / 'scripts' / 'build-mca-lossless-private-details.py'),
    run_name='mca_stage_lossless_private_details')
PRIVATE_FIELD_NAMES = frozenset(
    name for mapping in (NORMALIZER['LIST_FIELDS'], NORMALIZER['BASE_FIELDS'],
                         NORMALIZER['CARE_FIELDS'])
    for name, _key, _kind in mapping)
FETCHER = FOLLOWUP_AUTO['COLLECTOR']['FETCHER']
RUNS = ROOT / 'batch-runs'
STATUS_NAME = 'observed-stage-handoff.status.json'
STOP_NAME = 'observed-stage-handoff.stop'
TREE_FAILURE_REASON = 'upstream area tree failed or rate limited'
LEGACY_RACE_REASON = 'prior running or blocked stage requires manual audit'
LEGACY_RACE_SIDECAR = 'observed-first-page-race.recovery.json'
OBSERVED_0005_PROOF = 'batch-runs/observed-firstpage-0005.recovery.json'
OBSERVED_0005_BLOCKED_SHA256 = '8c4c699fa047a37e8894d562b478925ccc5706e068e1c7d69dfb70e3612afdf7'
DOWNSTREAM_PATHS = (
    'area-level3-probe-20261119',
    'national-area-level4-overlay-seeds.v1.json',
    'national-level4-first-pages-v1',
    'national-level4-followup-pages-v1',
    'national-level4-large-pages-v1',
    'national-level4-observed-details-v1',
    'national-area-followup-pages-20261119',
    'national-area-large-pages-20261119',
    'national-observed-details-20261119',
    NORMALIZER['OUTPUT_NAME'], LOSSLESS['OUTPUT_NAME'],
)
next_available_utc = PROBE['TREE_AUTO']['next_available_utc']


class RecoveryAttestationError(RuntimeError):
    """A reviewed Observed recovery no longer has its immutable evidence."""


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def save_status(root, value):
    prior = read_status(root)
    recovery = verify_observed_0005_recovery(root, prior)
    if recovery is not None:
        if ('observed0005Recovery' in value
                and value['observed0005Recovery'] != recovery):
            raise RecoveryAttestationError('Observed -0005 recovery pointer differs')
        value = {**value, 'observed0005Recovery': recovery}
    runs = root / 'batch-runs'
    runs.mkdir(parents=True, exist_ok=True)
    path = runs / STATUS_NAME
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + chr(10),
                         encoding='utf-8')
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def read_status(root):
    path = root / 'batch-runs' / STATUS_NAME
    if not path.exists():
        return None
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise RuntimeError('prior handoff status invalid')
    return value


def tree_failure_state(root):
    """Report an upstream failure without treating an unfinished tree as failed."""
    path = root / 'area-tree-20261119' / 'manifest.json'
    if not path.exists():
        return None, False
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(manifest, dict):
        raise RuntimeError('area tree manifest invalid')
    if manifest.get('lastError') is not None or manifest.get('rateLimited') is True:
        return TREE_FAILURE_REASON, False
    if manifest.get('rateLimited') is not False:
        raise RuntimeError('area tree manifest lacks rate-limit state')
    return None, True


def no_observed_downstream_trace(root):
    """A first-page race cannot have launched any observed-stage child."""
    runs = root / 'batch-runs'
    return (not any((root / name).exists() for name in DOWNSTREAM_PATHS)
            and not any(runs.glob('observed-stage.*.log')))


def sha256_hex(value):
    return (isinstance(value, str) and len(value) == 64
            and all(character in '0123456789abcdef' for character in value))


def verify_observed_0005_recovery(root, prior):
    """Recheck the fixed -0005 proof and exact original status before any work.

    The proof's SHA stays on each later status, so a missing pointer or changed
    backup is detectable even after multiple successful controller ticks.
    """
    proof_path = root / OBSERVED_0005_PROOF
    pointer = prior.get('observed0005Recovery') if isinstance(prior, dict) else None
    if pointer is None and not proof_path.exists():
        return None
    if (not isinstance(pointer, dict)
            or set(pointer) != {'path', 'sha256'}
            or pointer['path'] != OBSERVED_0005_PROOF
            or not sha256_hex(pointer['sha256'])):
        raise RecoveryAttestationError('Observed -0005 recovery pointer missing or invalid')
    try:
        proof_raw = proof_path.read_bytes()
        proof = json.loads(proof_raw)
        expected_keys = {
            'schemaVersion', 'kind', 'attestedAtUtc', 'backupPath',
            'recoveryImplementationSha256', 'observedStatusSha256',
            'failedStatusSha256', 'oldStageStatusSha256',
            'upstreamRecoverySha256', 'currentStageStatusSha256',
            'interleaveEnableSha256', 'checkpointName', 'checkpointSha256',
            'treeManifestSha256', 'seedSha256', 'hourlyLedgerSha256',
            'rateLimitSha256', 'nationalComplete', 'publishable',
        }
        if (hashlib.sha256(proof_raw).hexdigest() != pointer['sha256']
                or not isinstance(proof, dict) or set(proof) != expected_keys
                or proof['schemaVersion'] != 1
                or proof['kind'] != 'mca-reviewed-observed-0005-handoff-recovery'
                or proof['observedStatusSha256'] != OBSERVED_0005_BLOCKED_SHA256
                or proof['nationalComplete'] is not False
                or proof['publishable'] is not False
                or not isinstance(proof['checkpointName'], str)
                or not proof['checkpointName']
                or any(not sha256_hex(proof[key]) for key in (
                    'recoveryImplementationSha256', 'failedStatusSha256',
                    'oldStageStatusSha256', 'upstreamRecoverySha256',
                    'currentStageStatusSha256', 'interleaveEnableSha256',
                    'checkpointSha256', 'treeManifestSha256', 'seedSha256',
                    'hourlyLedgerSha256'))
                or proof['rateLimitSha256'] is not None
                and not sha256_hex(proof['rateLimitSha256'])):
            raise RecoveryAttestationError('Observed -0005 recovery proof invalid')
        attested_at = datetime.fromisoformat(proof['attestedAtUtc'])
        if attested_at.tzinfo is None:
            raise RecoveryAttestationError('Observed -0005 recovery proof has no timezone')
        implementation = PROJECT / 'scripts/attest-mca-observed-0005-recovery.py'
        if hashlib.sha256(implementation.read_bytes()).hexdigest() != proof['recoveryImplementationSha256']:
            raise RecoveryAttestationError('Observed -0005 recovery implementation differs')
        expected_backup = ('task-backups/observed-stage-handoff-blocked-'
                           f'{OBSERVED_0005_BLOCKED_SHA256[:16]}.json')
        if proof['backupPath'] != expected_backup:
            raise RecoveryAttestationError('Observed -0005 original status path differs')
        original_raw = (root / expected_backup).read_bytes()
        original = json.loads(original_raw)
        if (hashlib.sha256(original_raw).hexdigest() != OBSERVED_0005_BLOCKED_SHA256
                or not isinstance(original, dict)
                or original.get('schemaVersion') != 1
                or original.get('phase') != 'blocked'
                or original.get('stage') is not None
                or original.get('reason') != 'RuntimeError: first-page handoff failed or disagrees'
                or original.get('publishable') is not False):
            raise RecoveryAttestationError('Observed -0005 original status differs')
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
        raise RecoveryAttestationError('Observed -0005 recovery evidence missing or invalid') from error
    return dict(pointer)


def legacy_first_page_race_attested(root, prior):
    """Accept one operator-reviewed historical overwrite, never an arbitrary block.

    The sidecar is created separately after preserving the exact blocked status
    bytes in task-backups. This function only reads evidence and cannot launch a
    collector. Once the status changes to waiting, its old SHA cannot replay.
    """
    expected_keys = {
        'schemaVersion', 'phase', 'checkedAtUtc', 'stage', 'reason',
        'childExitCode', 'nationalComplete', 'snapshotVerified',
        'publishable', 'knownLevel4NodeCount', 'coverageGaps',
    }
    if (not isinstance(prior, dict) or set(prior) != expected_keys
            or prior['schemaVersion'] != 1 or prior['phase'] != 'blocked'
            or prior['stage'] is not None or prior['reason'] != LEGACY_RACE_REASON
            or prior['childExitCode'] is not None
            or prior['knownLevel4NodeCount'] is not None
            or prior['coverageGaps'] != []
            or any(prior[name] is not False for name in
                   ('nationalComplete', 'snapshotVerified', 'publishable'))
            or not isinstance(prior['checkedAtUtc'], str)
            or not no_observed_downstream_trace(root)):
        return False
    try:
        checked = datetime.fromisoformat(prior['checkedAtUtc'])
        if checked.tzinfo is None:
            return False
        runs = root / 'batch-runs'
        sidecar = json.loads((runs / LEGACY_RACE_SIDECAR).read_text(encoding='utf-8'))
        if (not isinstance(sidecar, dict) or set(sidecar) != {
                'schemaVersion', 'kind', 'priorStatusSha256',
                'treeManifestSha256', 'treeFinalRunId'}
                or sidecar['schemaVersion'] != 1
                or sidecar['kind'] != 'observed-first-page-race-recovery'
                or not sha256_hex(sidecar['priorStatusSha256'])
                or not sha256_hex(sidecar['treeManifestSha256'])
                or not isinstance(sidecar['treeFinalRunId'], str)):
            return False
        status_raw = (runs / STATUS_NAME).read_bytes()
        status_sha = hashlib.sha256(status_raw).hexdigest()
        backup = (root / 'task-backups' /
                  f'observed-stage-handoff-blocked-{status_sha[:16]}.json')
        if (status_sha != sidecar['priorStatusSha256']
                or backup.read_bytes() != status_raw
                or json.loads(status_raw) != prior):
            return False
        tree_raw = (root / 'area-tree-20261119/manifest.json').read_bytes()
        if hashlib.sha256(tree_raw).hexdigest() != sidecar['treeManifestSha256']:
            return False
        tree = json.loads(tree_raw)
        if (tree.get('treeWalkComplete') is not True
                or tree.get('pendingParentIds') != []
                or tree.get('lastError') is not None
                or tree.get('rateLimited') is not False):
            return False
        complete, final_id = STAGE_HANDOFF['readiness'](
            root, STAGE_HANDOFF['TREE_AUTO']['resume_state'])
        if not complete or final_id != sidecar['treeFinalRunId']:
            return False
        upstream = json.loads((runs / 'stage-handoff.status.json').read_text(
            encoding='utf-8'))
        if (not isinstance(upstream, dict)
                or upstream.get('treeFinalRunId') != final_id
                or upstream.get('publishable') is not False
                or not (upstream.get('phase') == 'running'
                        and upstream.get('stage') == 'first-page-controller'
                        or upstream.get('phase') == 'finished'
                        and upstream.get('firstPageExitCode') == 0)
                or type(upstream.get('seedCount')) is not int
                or upstream['seedCount'] <= 0
                or upstream.get('firstPageBatchCeiling') !=
                   STAGE_HANDOFF['first_page_batch_ceiling'](upstream['seedCount'])):
            return False
        roots = STAGE_HANDOFF['recapture_state'](root)
        if (roots.get('complete') is not True
                or upstream.get('rootRecaptureManifestSha256') !=
                   roots.get('manifestSha256')):
            return False
        return ((runs / STATUS_NAME).read_bytes() == status_raw
                and no_observed_downstream_trace(root))
    except (OSError, UnicodeError, ValueError, RuntimeError,
            TypeError, KeyError, AttributeError):
        # Every uncertain attestation remains blocked; no source is rewritten.
        return False


def private_status(phase, *, stage=None, reason=None, child_exit=None,
                   level4_count=None, normalization=None, lossless=None):
    status = {
        'schemaVersion': 1, 'phase': phase, 'checkedAtUtc': now_utc(),
        'stage': stage, 'reason': reason, 'childExitCode': child_exit,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False,
        'knownLevel4NodeCount': level4_count,
        'coverageGaps': ([{'kind': 'level-four-child-scope-not-enumerated',
                           'count': level4_count}]
                         if level4_count else []),
    }
    if normalization is not None:
        status['normalization'] = normalization
    if lossless is not None:
        status['lossless'] = lossless
    return status


def first_ready():
    """Wait for a finished, immutable first-page chain and reaudited caches."""
    try:
        with FOLLOWUP_AUTO['COLLECTOR']['CONTROLLER_LOCK'](RUNS):
            handoff_path = ROOT / 'batch-runs' / 'stage-handoff.status.json'
            if not handoff_path.exists():
                return False, 'first-page handoff has not finished'
            handoff = json.loads(handoff_path.read_text(encoding='utf-8'))
            if not isinstance(handoff, dict):
                raise RuntimeError('first-page handoff status invalid')
            if handoff.get('phase') in ('waiting', 'running'):
                return False, 'first-page handoff is still in progress'
            if (handoff.get('phase') == 'blocked'
                    and STAGE_HANDOFF['prior_tree_block_is_recoverable'](
                        handoff, ROOT)
                    and no_observed_downstream_trace(ROOT)):
                ready, _final_id = STAGE_HANDOFF['readiness'](
                    ROOT, STAGE_HANDOFF['TREE_AUTO']['resume_state'])
                if ready:
                    return False, 'recoverable old tree block; upstream handoff pending'
            if (handoff.get('phase') != 'finished'
                    or handoff.get('firstPageExitCode') != 0):
                raise RuntimeError('first-page handoff failed or disagrees')
            ceiling = STAGE_HANDOFF['first_page_batch_ceiling'](
                handoff.get('seedCount'))
            if handoff.get('firstPageBatchCeiling') != ceiling:
                raise RuntimeError('first-page handoff batch ceiling differs from seed count')
            _next, complete, source_sha = FIRST_AUTO['resume_state'](
                FIRST_DIR, 'firstpage-20261119-auto', ceiling)
            if not complete:
                return False, 'all official-area first pages are not cached'
            seed, checked_sha, observations, _first_sha = (
                FOLLOWUP_AUTO['COLLECTOR']['first_page_inputs'](
                    FOLLOWUP_AUTO['COLLECTOR']['SEED_PATH'],
                    FOLLOWUP_AUTO['COLLECTOR']['TREE_DIR'], FIRST_DIR))
            if (seed.get('seedCount') != handoff['seedCount']
                    or checked_sha != source_sha or not observations):
                raise RuntimeError('first-page chain and audited source differ')
    except RuntimeError as error:
        if str(error) == 'another tree controller is running':
            return False, 'another MCA collection stage is active'
        raise
    return True, 'official-area first pages audited'


def probe_stage():
    """Enumerate level-three children before accepting the area seed scope."""
    with PROBE['TREE_AUTO']['controller_lock'](ROOT / 'batch-runs'):
        plan = PROBE['source_plan'](PROBE['TREE'])
        cache = PROBE['scan_cache'](plan, PROBE['PROBE'])
        runs = PROBE['PROBE'] / 'batch-runs'
        paths = sorted(runs.glob('batch-*.status.json')) if runs.exists() else []
        next_number = len(paths) + 1
        if cache['pendingParents']:
            PROBE['prior_batch'](PROBE['PROBE'], plan, cache, next_number)
            return False, next_number, len(plan['parents']), cache['level4NodeCount']
        if plan['parents']:
            try:
                PROBE['prior_batch'](PROBE['PROBE'], plan, cache, next_number)
            except RuntimeError as error:
                if str(error) != 'level-three probe already complete':
                    raise
            else:
                raise RuntimeError('level-three probe cache lacks terminal batch')
        if not cache['allLevel3ChildrenEnumerated']:
            raise RuntimeError('level-three child probe has no terminal evidence')
        return True, next_number, len(plan['parents']), cache['level4NodeCount']


def overlay_seed_stage(level4_count):
    """Distinguish terminal zero from unknown and freeze a verified overlay."""
    state = OVERLAY['BUILDER']['preflight'](
        OVERLAY['TREE'], OVERLAY['ROOT'] / 'area-level3-probe-20261119')
    if state['status'] != 'ready' or state['level4NodeCount'] != level4_count:
        raise RuntimeError('terminal level-four source disagrees with probe stage')
    if level4_count == 0:
        return True, 0
    derived = OVERLAY['BUILDER']['build_overlay'](
        OVERLAY['TREE'], OVERLAY['ROOT'] / 'area-level3-probe-20261119')
    if derived['level4NodeCount'] != level4_count:
        raise RuntimeError('level-four count changed during source audit')
    path = OVERLAY['OVERLAY_PATH']
    if not path.exists():
        return False, derived['seedCount']
    supplied, _sha = OVERLAY['load_overlay_seeds'](path, OVERLAY['TREE'])
    if supplied != derived:
        raise RuntimeError('versioned level-four seed changed since probe')
    return True, supplied['seedCount']


def overlay_page_stage(mode):
    if mode == 'first':
        return OVERLAY['first_state']()
    return OVERLAY['page_state'](mode)


def overlay_detail_stage():
    return OVERLAY['detail_state']()


def page_stage(mode):
    """Return complete, next batch number, selected-area count."""
    if mode not in ('small', 'large'):
        raise ValueError('invalid page mode')
    output = (FOLLOWUP_AUTO['OUTPUT_DIR'] if mode == 'small'
              else FOLLOWUP_AUTO['LARGE_OUTPUT_DIR'])
    prefix = ('followup-20261119-auto' if mode == 'small'
              else 'largepage-20261119-auto')
    descendant_path = (OVERLAY['OVERLAY_PATH']
                       if OVERLAY['OVERLAY_PATH'].is_file() else None)
    check = ((lambda: FOLLOWUP_AUTO['preflight_mode'](
        mode, output, descendant_path)) if descendant_path is not None else
        FOLLOWUP_AUTO['preflight'] if mode == 'small' else
        FOLLOWUP_AUTO['preflight_large'])
    seed_sha, first_sha, total, count = check()
    next_number, complete, old_seed, old_first, old_total, old_count = (
        FOLLOWUP_AUTO['resume_state'](output, prefix, 9999, mode))
    if old_seed is not None and (
            seed_sha, first_sha, total, count) != (
            old_seed, old_first, old_total, old_count):
        raise RuntimeError(f'{mode}: audited cache and batch chain differ')
    if old_seed is None and count:
        raise RuntimeError(f'{mode}: cache exists without audited batch chain')
    if count == total and total > 0 and not complete:
        raise RuntimeError(f'{mode}: all pages present but final batch unverified')
    if complete and count != total:
        raise RuntimeError(f'{mode}: complete batch has missing pages')
    return count == total, next_number, total


def detail_promotion_stage(root):
    """Require an audited offline predecessor before starting a detail chain."""
    final = root / 'national-observed-details-20261119'
    partial = root / 'national-incremental-details-20261119'
    baseline_path = final / BASELINE['BASELINE_NAME']
    if baseline_path.exists():
        descendant = root / 'national-area-level4-overlay-seeds.v1.json'
        BASELINE['check_baseline'](
            root / 'national-area-tree-seeds-20261119.json',
            root / 'area-tree-20261119',
            root / 'national-area-first-pages-20261119',
            root / 'national-area-followup-pages-20261119',
            partial, final,
            large_dir=root / 'national-area-large-pages-20261119',
            descendant_seed_path=descendant if descendant.is_file() else None)
        return True, 1, 0
    if any((final / 'batch-runs').glob('*.status.json')):
        return True, 1, 0
    has_incremental_cache = any(
        path.is_file() for directory in ('detail-checkpoints', 'details')
        for path in (partial / directory).rglob('*'))
    return not has_incremental_cache, 1, 0


def detail_stage():
    """Return completion only for the fixed union of observed list IDs."""
    descendant_path = (OVERLAY['OVERLAY_PATH']
                       if OVERLAY['OVERLAY_PATH'].is_file() else None)
    source_sha, total, count = (DETAIL_AUTO['preflight']()
                                if descendant_path is None else
                                DETAIL_AUTO['preflight'](descendant_path))
    baseline = DETAIL_AUTO['audited_baseline'](descendant_path)
    next_number, complete, old_sha, old_total, old_count = (
        DETAIL_AUTO['resume_state'](
            DETAIL_AUTO['OUTPUT_DIR'], 'detail-20261119-auto', 5000,
            baseline=baseline))
    if old_sha is not None and (source_sha, total, count) != (
            old_sha, old_total, old_count):
        raise RuntimeError('detail queue or cache differs from audited batch chain')
    if old_sha is None and count:
        raise RuntimeError('detail cache exists without audited batch chain')
    if count == total and total > 0 and not complete:
        raise RuntimeError('all details present but final batch unverified')
    if complete and count != total:
        raise RuntimeError('complete detail batch has missing IDs')
    return count == total, next_number, total


def command_for(stage, next_number):
    if stage == 'detail-promotion':
        command = [sys.executable,
                   str(PROJECT / 'scripts' /
                       'build-mca-detail-promotion-baseline.py'), '--apply']
        if OVERLAY['OVERLAY_PATH'].is_file():
            command.append('--official-descendants-overlay-v1')
        return command
    if stage == 'private-normalization':
        return [sys.executable,
                str(PROJECT / 'scripts' / 'normalize-mca-observed-private.py')]
    if stage == 'private-lossless-details':
        return [sys.executable,
                str(PROJECT / 'scripts' / 'build-mca-lossless-private-details.py')]
    if not 1 <= next_number <= 5000:
        raise RuntimeError('configured batch ceiling reached; manual review required')
    if stage == 'level3-probe':
        return [sys.executable,
                str(PROJECT / 'scripts' / 'probe-mca-level3-children.py'),
                '--execute', '--batch-number', str(next_number),
                '--max-parents', '20', '--max-requests', '20',
                '--interval', '60', '--jitter', '10']
    if stage == 'level4-seeds':
        return [sys.executable,
                str(PROJECT / 'scripts/build-mca-level4-overlay-seeds.py'),
                '--write']
    if stage in ('level4-first', 'level4-small',
                 'level4-large', 'level4-details'):
        return [sys.executable,
                str(PROJECT / 'scripts/collect-mca-level4-observed.py'),
                '--stage', stage.removeprefix('level4-'),
                '--batch-number', str(next_number)]
    if stage == 'small-pages':
        command = [sys.executable,
                str(PROJECT / 'scripts' / 'run-mca-area-followup-auto.py'),
                '--batch-prefix', 'followup-20261119-auto',
                '--max-batches', str(next_number)]
        if OVERLAY['OVERLAY_PATH'].is_file():
            command.append('--official-descendants-overlay-v1')
        return command
    if stage == 'large-pages':
        command = [sys.executable,
                str(PROJECT / 'scripts' / 'run-mca-area-followup-auto.py'),
                '--batch-prefix', 'largepage-20261119-auto',
                '--max-batches', str(next_number), '--page-mode', 'large']
        if OVERLAY['OVERLAY_PATH'].is_file():
            command.append('--official-descendants-overlay-v1')
        return command
    if stage == 'observed-details':
        command = [sys.executable,
                str(PROJECT / 'scripts' / 'run-mca-observed-details-auto.py'),
                '--batch-prefix', 'detail-20261119-auto',
                '--max-batches', str(next_number)]
        if OVERLAY['OVERLAY_PATH'].is_file():
            command.append('--official-descendants-overlay-v1')
        return command
    raise ValueError('invalid stage')


def defer_for_capacity(root, stage, level4_count):
    """Defer a saturated site to the next tick without launching a waiter.

    This is a read-only scheduling hint, not a reservation. The collector
    still owns the shared ledger and rechecks it under the existing lock.
    """
    now = datetime.now(timezone.utc)
    available = next_available_utc(root, now)
    if available <= now:
        return False
    save_status(root, private_status(
        'waiting', stage=stage,
        reason=f'shared hourly budget exhausted; next capacity at {available.isoformat()}; retry next scheduled invocation',
        level4_count=level4_count))
    return True


def add_identity_digest(digest, identifier):
    raw = identifier.encode('utf-8')
    digest.update(len(raw).to_bytes(4, 'big'))
    digest.update(raw)


def normalization_source(root):
    """Recheck every saved source batch before accepting a derived artifact."""
    report, _stages, owner, queue, metadata, expected = (
        NORMALIZER['verified_chain'](root))
    target = 'mergedItems' if owner.name == NORMALIZER['OVERLAY'] else 'items'
    ids, count = hashlib.sha256(), 0
    for key, value, kind in NORMALIZER['GATE']['queue_members'](queue):
        if key == target and kind == 'item':
            add_identity_digest(ids, value['institutionId'])
            count += 1
    if count != expected:
        raise RuntimeError('private normalization source count changed')
    return {
        'sourceInputFileSetSha256': report['inputFileSetSha256'],
        'sourceInventorySha256': metadata['sourceInventorySha256'],
        'sourceIdsSha256': ids.hexdigest(),
        'recordCount': expected,
    }


def normalized_output_digest(root, source, trusted_digest=None):
    """Parse the entire private output; reject truncation and stale provenance."""
    path = root / NORMALIZER['OUTPUT_NAME']
    if not path.is_file():
        raise RuntimeError('private normalized artifact missing')
    values, arrays = {}, set()
    count, previous, ids = 0, '', hashlib.sha256()
    for key, value, kind in NORMALIZER['GATE']['queue_members'](path):
        if kind == 'array':
            arrays.add(key)
        elif kind == 'value':
            values[key] = value
        elif key == 'records':
            if (not isinstance(value, dict)
                    or set(value) != {'mcaId', 'fields', 'listCoverage',
                                      'listObservationCount'}
                    or not isinstance(value.get('mcaId'), str)
                    or value['mcaId'] <= previous
                    or not isinstance(value.get('fields'), dict)
                    or set(value['fields']) != PRIVATE_FIELD_NAMES
                    or not isinstance(value.get('listCoverage'), dict)
                    or type(value.get('listObservationCount')) is not int
                    or value['listObservationCount'] < 1):
                raise RuntimeError('private normalized artifact invalid')
            previous = value['mcaId']
            add_identity_digest(ids, previous)
            count += 1
        elif key == 'sourceBatches':
            if (not isinstance(value, dict)
                    or not isinstance(value.get('stage'), str)
                    or type(value.get('detailCount')) is not int
                    or type(value.get('batchCount')) is not int):
                raise RuntimeError('private normalized artifact invalid')
        else:
            raise RuntimeError('private normalized artifact invalid')
    if (arrays != {'records', 'sourceBatches'}
            or values.get('schemaVersion') != 1
            or values.get('scope') != 'verified_observed_mca_private_evidence'
            or any(values.get(flag) is not False for flag in
                   ('publishable', 'nationalComplete', 'snapshotVerified'))
            or values.get('sourceInputFileSetSha256') != source['sourceInputFileSetSha256']
            or values.get('sourceInventorySha256') != source['sourceInventorySha256']
            or ids.hexdigest() != source['sourceIdsSha256']
            or type(values.get('recordCount')) is not int
            or values['recordCount'] != source['recordCount']
            or count != source['recordCount']):
        raise RuntimeError('private normalized artifact or source mismatch')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    result = digest.hexdigest()
    if trusted_digest is not None and result != trusted_digest:
        raise RuntimeError('private normalized artifact changed')
    return result


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def lossless_output_digest(root, source, trusted_digest=None):
    """Independently match every private detail against its audited source."""
    path = root / LOSSLESS['OUTPUT_NAME']
    if not path.is_file():
        raise RuntimeError('private lossless artifact missing')
    before = file_sha256(path)
    values, arrays = {}, set()
    count, previous, ids = 0, '', hashlib.sha256()
    for key, value, kind in NORMALIZER['GATE']['queue_members'](path):
        if kind == 'array':
            arrays.add(key)
        elif kind == 'value':
            values[key] = value
        elif key == 'records':
            if (not isinstance(value, dict)
                    or set(value) != {'mcaId', 'source', 'detail'}
                    or not isinstance(value.get('mcaId'), str)
                    or value['mcaId'] <= previous
                    or value != LOSSLESS['load_detail'](root, value['mcaId'])):
                raise RuntimeError('private lossless artifact invalid')
            previous = value['mcaId']
            add_identity_digest(ids, previous)
            count += 1
        elif key == 'sourceBatches':
            if (not isinstance(value, dict)
                    or value.get('stage') not in (
                        NORMALIZER['BASE'], NORMALIZER['OVERLAY'])
                    or type(value.get('detailCount')) is not int
                    or type(value.get('batchCount')) is not int):
                raise RuntimeError('private lossless artifact invalid')
        else:
            raise RuntimeError('private lossless artifact invalid')
    if (arrays != {'records', 'sourceBatches'}
            or set(values) != {
                'schemaVersion', 'scope', 'publishable', 'nationalComplete',
                'snapshotVerified', 'fieldSemantics', 'privacyReview',
                'sourceInputFileSetSha256', 'sourceInventorySha256',
                'recordCount'}
            or values['schemaVersion'] != 1
            or values['scope'] != 'verified_observed_mca_lossless_private_details'
            or any(values[flag] is not False for flag in
                   ('publishable', 'nationalComplete', 'snapshotVerified'))
            or values['fieldSemantics'] != 'unreviewed'
            or values['privacyReview'] != 'required'
            or values['sourceInputFileSetSha256'] != source['sourceInputFileSetSha256']
            or values['sourceInventorySha256'] != source['sourceInventorySha256']
            or ids.hexdigest() != source['sourceIdsSha256']
            or type(values['recordCount']) is not int
            or values['recordCount'] != source['recordCount']
            or count != source['recordCount']):
        raise RuntimeError('private lossless artifact or source mismatch')
    result = file_sha256(path)
    if result != before:
        raise RuntimeError('private lossless artifact changed during verification')
    if trusted_digest is not None and result != trusted_digest:
        raise RuntimeError('private lossless artifact changed')
    return result


def start_lossless_build(root, runs, source, normalized_digest,
                         level4_count, runner):
    stage = 'private-lossless-details'
    normalization = {**source, 'outputSha256': normalized_digest}
    save_status(root, private_status(
        'running', stage=stage,
        reason='derive lossless private details from verified saved source',
        level4_count=level4_count, normalization=normalization))
    log_path = runs / 'observed-stage.private-lossless-details.log'
    with log_path.open('x', encoding='utf-8') as log:
        child = runner(command_for(stage, 1), cwd=PROJECT, check=False,
                       timeout=3600, stdout=log, stderr=subprocess.STDOUT)
    if child.returncode == 0:
        save_status(root, private_status(
            'waiting', stage=stage,
            reason='private lossless builder exited cleanly; verify artifact next invocation',
            child_exit=0, level4_count=level4_count,
            normalization=normalization))
        return 0
    save_status(root, private_status(
        'blocked', stage=stage,
        reason='private lossless builder failed; manual audit required',
        child_exit=child.returncode, level4_count=level4_count,
        normalization=normalization))
    return 2


def main(argv=None, *, root=ROOT, runner=None):
    if argv:
        raise ValueError('stage handoff accepts no arguments')
    runner = runner or subprocess.run
    runs = root / 'batch-runs'
    level4_count = None
    active_stage = None
    try:
        with FETCHER['exclusive_run_lock'](runs / 'observed-stage-lock'):
            prior = read_status(root)
            verify_observed_0005_recovery(root, prior)
            if prior is not None:
                level4_count = prior.get('knownLevel4NodeCount')
            tree_failure, tree_manifest_clean = tree_failure_state(root)
            recoverable_tree_block = (
                prior is not None and prior.get('phase') == 'blocked'
                and prior.get('stage') == 'area-tree'
                and prior.get('reason') == TREE_FAILURE_REASON)
            if (prior is not None and prior.get('phase') == 'blocked'
                    and not (recoverable_tree_block and tree_manifest_clean)
                    and legacy_first_page_race_attested(root, prior)):
                # A recovery tick only changes local waiting state. The next
                # tick still rechecks first_ready before any child can launch.
                save_status(root, private_status(
                    'waiting', stage='first-pages',
                    reason='attested first-page handoff race; recheck upstream next tick'))
                return 0
            if prior is not None and (prior.get('phase') == 'running' or (
                    prior.get('phase') == 'blocked'
                    and not (recoverable_tree_block and tree_manifest_clean))):
                # Preserve exact bytes of an unresolved failure for audit.
                return 2
            if tree_failure:
                save_status(root, private_status(
                    'blocked', stage='area-tree', reason=tree_failure,
                    level4_count=level4_count))
                return 2
            if (prior is not None and prior.get('stage') == 'detail-promotion'
                    and prior.get('phase') == 'waiting'):
                active_stage = 'detail-promotion'
                if (prior.get('childExitCode') != 0
                        or not (root / 'national-observed-details-20261119' /
                                BASELINE['BASELINE_NAME']).is_file()):
                    raise RuntimeError(
                        'offline promotion baseline missing after child exit')
            if (prior is not None and prior.get('stage') == 'private-normalization'
                    and prior.get('phase') == 'finished'):
                active_stage = 'private-normalization'
                raise RuntimeError('legacy normalized-only finished status requires manual migration')
            if (prior is not None and prior.get('stage') == 'private-normalization'
                    and prior.get('phase') == 'waiting'):
                active_stage = 'private-normalization'
                source = normalization_source(root)
                saved = prior.get('normalization')
                if (not isinstance(saved, dict)
                        or any(saved.get(key) != value for key, value in source.items())
                        or prior.get('childExitCode') != 0):
                    raise RuntimeError('private normalization source or child state changed')
                digest = normalized_output_digest(root, source)
                if normalization_source(root) != source:
                    raise RuntimeError('private normalization source changed during verification')
                active_stage = 'private-lossless-details'
                return start_lossless_build(root, runs, source, digest,
                                            level4_count, runner)
            if (prior is not None and prior.get('stage') == 'private-lossless-details'
                    and prior.get('phase') in ('waiting', 'finished')):
                active_stage = 'private-lossless-details'
                source = normalization_source(root)
                saved = prior.get('normalization')
                if (not isinstance(saved, dict)
                        or any(saved.get(key) != value for key, value in source.items())
                        or not isinstance(saved.get('outputSha256'), str)
                        or prior['phase'] == 'waiting'
                        and prior.get('childExitCode') != 0):
                    raise RuntimeError('private lossless source or child state changed')
                normalized_output_digest(root, source, saved['outputSha256'])
                if normalization_source(root) != source:
                    raise RuntimeError('private normalization source changed during verification')
                trusted = prior.get('lossless')
                if prior['phase'] == 'finished' and (
                        not isinstance(trusted, dict)
                        or any(trusted.get(key) != value for key, value in source.items())
                        or not isinstance(trusted.get('outputSha256'), str)):
                    raise RuntimeError('private lossless completion evidence invalid')
                digest = lossless_output_digest(
                    root, source, trusted['outputSha256']
                    if prior['phase'] == 'finished' else None)
                if normalization_source(root) != source:
                    raise RuntimeError('private lossless source changed during verification')
                if prior['phase'] == 'waiting':
                    save_status(root, private_status(
                        'finished', stage=active_stage,
                        reason='verified private observed details; national coverage not verified',
                        level4_count=level4_count, normalization=saved,
                        lossless={**source, 'outputSha256': digest}))
                return 0
            if (runs / STOP_NAME).exists():
                save_status(root, private_status(
                    'waiting', reason='stop file present',
                    level4_count=level4_count))
                return 0
            ready, reason = first_ready()
            if not ready:
                save_status(root, private_status('waiting', stage='first-pages',
                                                 reason=reason,
                                                 level4_count=level4_count))
                return 0
            probe_complete, probe_number, probe_total, level4_count = probe_stage()
            if not probe_complete:
                stage, next_number, total = (
                    'level3-probe', probe_number, probe_total)
                if defer_for_capacity(root, stage, level4_count):
                    return 0
                command = command_for(stage, next_number)
                save_status(root, private_status(
                    'running', stage=stage,
                    reason=f'one bounded batch; selected={total}',
                    level4_count=level4_count))
                log_path = runs / f'observed-stage.{stage}.{next_number:04d}.log'
                with log_path.open('x', encoding='utf-8') as log:
                    child = runner(command, cwd=PROJECT, check=False,
                                   timeout=3600, stdout=log,
                                   stderr=subprocess.STDOUT)
                if child.returncode in (0, 1):
                    save_status(root, private_status(
                        'waiting', stage=stage,
                        reason='probe batch finished; reauditing next invocation',
                        child_exit=child.returncode,
                        level4_count=level4_count))
                    return 0
                save_status(root, private_status(
                    'blocked', stage=stage,
                    reason='probe batch failed; manual audit required',
                    child_exit=child.returncode,
                    level4_count=level4_count))
                return 2
            overlay_ready, coded_count = overlay_seed_stage(level4_count)
            if not overlay_ready:
                stage, next_number = 'level4-seeds', 1
                command = command_for(stage, next_number)
                save_status(root, private_status(
                    'running', stage=stage,
                    reason=f'freeze audited overlay; coded={coded_count}',
                    level4_count=level4_count))
                log_path = runs / 'observed-stage.level4-seeds.0001.log'
                with log_path.open('x', encoding='utf-8') as log:
                    child = runner(command, cwd=PROJECT, check=False,
                                   timeout=3600, stdout=log,
                                   stderr=subprocess.STDOUT)
                if child.returncode == 0:
                    save_status(root, private_status(
                        'waiting', stage=stage,
                        reason='overlay seed written; reauditing next invocation',
                        child_exit=0, level4_count=level4_count))
                    return 0
                save_status(root, private_status(
                    'blocked', stage=stage,
                    reason='overlay seed build failed; manual audit required',
                    child_exit=child.returncode,
                    level4_count=level4_count))
                return 2
            stages = []
            if coded_count:
                stages.extend((
                    ('level4-first', lambda: overlay_page_stage('first')),
                    ('level4-small', lambda: overlay_page_stage('small')),
                    ('level4-large', lambda: overlay_page_stage('large')),
                ))
            stages.extend((
                ('small-pages', lambda: page_stage('small')),
                ('large-pages', lambda: page_stage('large')),
                ('detail-promotion', lambda: detail_promotion_stage(root)),
                ('observed-details', detail_stage),
            ))
            if coded_count:
                stages.append(('level4-details', overlay_detail_stage))
            for stage, probe in stages:
                complete, next_number, total = probe()
                if complete:
                    continue
                if stage == 'detail-promotion':
                    active_stage = stage
                    command = command_for(stage, next_number)
                    save_status(root, private_status(
                        'running', stage=stage,
                        reason='promote audited incremental cache offline',
                        level4_count=level4_count))
                    log_path = runs / 'observed-stage.detail-promotion.log'
                    with log_path.open('x', encoding='utf-8') as log:
                        child = runner(command, cwd=PROJECT, check=False,
                                       timeout=3600, stdout=log,
                                       stderr=subprocess.STDOUT)
                    if child.returncode == 0:
                        save_status(root, private_status(
                            'waiting', stage=stage,
                            reason='offline promotion exited; audit baseline next invocation',
                            child_exit=0, level4_count=level4_count))
                        return 0
                    save_status(root, private_status(
                        'blocked', stage=stage,
                        reason='offline promotion failed; manual audit required',
                        child_exit=child.returncode,
                        level4_count=level4_count))
                    return 2
                if defer_for_capacity(root, stage, level4_count):
                    return 0
                command = command_for(stage, next_number)
                save_status(root, private_status(
                    'running', stage=stage,
                    reason=f'one bounded batch; selected={total}',
                    level4_count=level4_count))
                log_path = runs / f'observed-stage.{stage}.{next_number:04d}.log'
                with log_path.open('x', encoding='utf-8') as log:
                    # Old auto controllers already time their collector child;
                    # an outer timeout could orphan it during a capacity wait.
                    # The level-four command is itself one bounded collector.
                    child = runner(command, cwd=PROJECT, check=False,
                                   timeout=(3600 if stage.startswith('level4-')
                                            else None), stdout=log,
                                   stderr=subprocess.STDOUT)
                accepted = ((0, 1) if stage.startswith('level4-') else (0, 4))
                if child.returncode in accepted:
                    save_status(root, private_status(
                        'waiting', stage=stage,
                        reason='batch finished; reauditing next invocation',
                        child_exit=child.returncode,
                        level4_count=level4_count))
                    return 0
                save_status(root, private_status(
                    'blocked', stage=stage,
                    reason='child failed or stopped; manual audit required',
                    child_exit=child.returncode,
                    level4_count=level4_count))
                return 2
            active_stage = 'private-normalization'
            source = normalization_source(root)
            output = root / NORMALIZER['OUTPUT_NAME']
            if output.exists():
                digest = normalized_output_digest(root, source)
                if normalization_source(root) != source:
                    raise RuntimeError('private normalization source changed during verification')
                active_stage = 'private-lossless-details'
                return start_lossless_build(root, runs, source, digest,
                                            level4_count, runner)
            save_status(root, private_status(
                'running', stage=active_stage,
                reason='derive private evidence from verified saved source',
                level4_count=level4_count, normalization=source))
            command = command_for(active_stage, 1)
            log_path = runs / 'observed-stage.private-normalization.log'
            with log_path.open('x', encoding='utf-8') as log:
                child = runner(command, cwd=PROJECT, check=False,
                               timeout=3600, stdout=log,
                               stderr=subprocess.STDOUT)
            if child.returncode == 0:
                save_status(root, private_status(
                    'waiting', stage=active_stage,
                    reason='private normalization exited cleanly; verify artifact next invocation',
                    child_exit=0, level4_count=level4_count,
                    normalization=source))
                return 0
            save_status(root, private_status(
                'blocked', stage=active_stage,
                reason='private normalization failed; manual audit required',
                child_exit=child.returncode, level4_count=level4_count,
                normalization=source))
            return 2
    except RecoveryAttestationError:
        # Preserve the suspect bytes; never launch a collector or rewrite proof.
        return 2
    except FETCHER['FetchError'] as error:
        if 'another MCA collector is already running' in str(error):
            # A second scheduler must not overwrite the active one's running
            # status: that would mask an interrupted child on the next tick.
            return 0
        save_status(root, private_status('blocked', reason=str(error),
                                         level4_count=level4_count))
        return 2
    except (RuntimeError, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError) as error:
        if (isinstance(error, RuntimeError)
                and str(error) == 'another tree controller is running'):
            save_status(root, private_status('waiting',
                                             reason='another MCA stage is active',
                                             level4_count=level4_count))
            return 0
        save_status(root, private_status(
            'blocked', stage=active_stage,
            reason=f'{type(error).__name__}: {error}',
            level4_count=level4_count))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
