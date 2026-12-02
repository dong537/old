"""Start the next private MCA collection stage only after a complete tree audit.

Designed for a periodic local task. A waiting check sends no network request.
The child first-page controller owns its own site lock, budget and stop file.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data' / 'private' / 'mca-institutions-2026-11-18'
TREE = ROOT / 'area-tree-20261119' / 'manifest.json'
STATUS = ROOT / 'batch-runs' / 'stage-handoff.status.json'
BUILDER = PROJECT / 'scripts' / 'build-mca-area-seeds.py'
FIRST_AUTO = PROJECT / 'scripts' / 'run-mca-area-first-pages-auto.py'
TREE_AUTO = runpy.run_path(str(PROJECT / 'scripts' / 'run-mca-tree-auto-resume.py'),
                           run_name='mca_stage_tree_auto')
RECAPTURE_SCRIPT = PROJECT / 'scripts' / 'recapture-mca-tree-roots.py'
ROOT_RECAPTURE = runpy.run_path(str(RECAPTURE_SCRIPT), run_name='mca_stage_root_recapture')
FIRSTPAGE_RECOVERY = runpy.run_path(
    str(PROJECT / 'scripts/attest-mca-firstpage-0002-recovery.py'),
    run_name='mca_stage_firstpage_recovery')
FIRSTPAGE_RECOVERY_0005 = runpy.run_path(
    str(PROJECT / 'scripts/attest-mca-firstpage-0005-recovery.py'),
    run_name='mca_stage_firstpage_second_recovery')

INTERLEAVE_ENABLE = 'batch-runs/interleave-enable-20261119.json'
INTERLEAVE_SCRIPTS = (
    'run-mca-stage-handoff.py', 'run-mca-area-first-pages-auto.py',
    'collect-mca-area-first-pages.py', 'collect-mca-incremental-details.py',
    'collect-mca-observed-details.py', 'mca-interleave-state.py',
    'fetch-mca-institutions.py', 'fetch-mca-area-tree.py',
    'build-mca-area-seeds.py', 'recapture-mca-tree-roots.py',
    'run-mca-tree-auto-resume.py', 'attest-mca-firstpage-0002-recovery.py',
    'attest-mca-firstpage-0005-recovery.py', 'sync-mca-newdata.py',
)


def interleave_modules():
    return {
        'first': runpy.run_path(str(FIRST_AUTO), run_name='mca_interleave_first'),
        'incremental': runpy.run_path(
            str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
            run_name='mca_interleave_details'),
        'checkpoint': runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'),
                                     run_name='mca_interleave_checkpoint'),
    }


def interleave_implementation():
    return {name: hashlib.sha256((PROJECT / 'scripts' / name).read_bytes()).hexdigest()
            for name in INTERLEAVE_SCRIPTS}


def _save_interleave_status(root, value):
    path = Path(root) / 'batch-runs/stage-handoff.status.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                         encoding='utf-8')
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _interleave_frozen_paths(root):
    return {
        'stage': Path(root) / 'batch-runs/stage-handoff.status.json',
        'ledger': Path(root) / 'hourly-request-budget.json',
        'firstManifest': Path(root) / 'national-area-first-pages-20261119/manifest.json',
        'seed': Path(root) / 'national-area-tree-seeds-20261119.json',
        'recovery0002': FIRSTPAGE_RECOVERY['attestation_path'](root),
        'recovery0005': FIRSTPAGE_RECOVERY_0005['attestation_path'](root),
    }


def _check_interleave_start(root, prior, resume_state, modules):
    """Inspect the exact reviewed waiting boundary without changing its bytes."""
    if (prior.get('phase') != 'waiting' or prior.get('stage') != 'first-page-controller'
            or prior.get('publishable') is not False
            or prior.get('recaptureImplementationSha256') != recapture_implementation_sha256()
            or prior.get('priorRecoveryAttestationSha256') !=
               FIRSTPAGE_RECOVERY['verify_attestation'](root)
            or prior.get('priorFirstPage0005RecoverySha256') !=
               FIRSTPAGE_RECOVERY_0005['verify_attestation'](root)):
        raise RuntimeError('interleave requires the exact reviewed waiting boundary')
    ready, final_run = readiness(root, resume_state)
    recapture = recapture_state(root)
    if (not ready or final_run != prior.get('treeFinalRunId')
            or not recapture['complete']
            or recapture['manifestSha256'] != prior.get('rootRecaptureManifestSha256')):
        raise RuntimeError('interleave upstream tree or root recapture differs')
    if (Path(root) / 'national-area-first-pages-20261119/batch-runs/'
            'firstpage-20261119-auto-0006.status.json').exists():
        raise RuntimeError('interleave activation must precede the reviewed -0006 successor')
    incremental = Path(root) / 'national-incremental-details-20261119'
    if any(incremental.rglob('*.json')):
        raise RuntimeError('interleave activation has unreviewed incremental traces')
    queue = modules['incremental']['build_partial_queue'](
        Path(root) / 'national-area-tree-seeds-20261119.json',
        Path(root) / 'area-tree-20261119',
        Path(root) / 'national-area-first-pages-20261119')
    if (queue['seedCount'] != prior.get('seedCount')
            or first_page_batch_ceiling(queue['seedCount']) != prior.get('firstPageBatchCeiling')):
        raise RuntimeError('interleave seed count differs from reviewed Stage')


def arm_interleave(root, prior, resume_state, modules):
    """Create one immutable, local-only activation proof; send zero requests."""
    path = Path(root) / INTERLEAVE_ENABLE
    if path.exists():
        raise RuntimeError('interleave activation already exists; no overwrite')
    with TREE_AUTO['controller_lock'](Path(root) / 'batch-runs'):
        with ROOT_RECAPTURE['CORE']['exclusive_run_lock'](root):
            _check_interleave_start(root, prior, resume_state, modules)
            ROOT_RECAPTURE['require_hourly_ledger'](root)
            ROOT_RECAPTURE['CORE']['enforce_site_cooldown'](root)
            paths = _interleave_frozen_paths(root)
            frozen = {}
            for name, source in paths.items():
                raw = source.read_bytes()
                frozen[name] = {'sha256': hashlib.sha256(raw).hexdigest(),
                                'base64': base64.b64encode(raw).decode('ascii')}
            if read_json(paths['stage']) != prior:
                raise RuntimeError('Stage changed during interleave activation')
            payload = {
                'schemaVersion': 1, 'kind': 'mca-reviewed-serial-interleave-enable',
                'createdAtUtc': datetime.now(timezone.utc).isoformat(),
                'allowedFirstRunId': 'firstpage-20261119-auto-0006',
                'allowedFirstDetailRunId': 'inc-20261119-0001',
                'reviewedRecaptureImplementationSha256':
                    prior['recaptureImplementationSha256'],
                'implementationSha256': interleave_implementation(),
                'frozen': frozen, 'nationalComplete': False, 'publishable': False,
            }
            raw = (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
            for name, source in paths.items():
                if hashlib.sha256(source.read_bytes()).hexdigest() != frozen[name]['sha256']:
                    raise RuntimeError('interleave source changed before activation write')
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
    return hashlib.sha256(raw).hexdigest()


def verify_interleave_enable(root, stage=None, *, initial=False):
    """Keep old recovery proofs intact, including their frozen-ledger ordering."""
    path = Path(root) / INTERLEAVE_ENABLE
    raw = path.read_bytes()
    value = read_json(path)
    if (value.get('schemaVersion') != 1
            or value.get('kind') != 'mca-reviewed-serial-interleave-enable'
            or value.get('allowedFirstRunId') != 'firstpage-20261119-auto-0006'
            or value.get('allowedFirstDetailRunId') != 'inc-20261119-0001'
            or value.get('implementationSha256') != interleave_implementation()
            or value.get('reviewedRecaptureImplementationSha256')
            != recapture_implementation_sha256()
            or value.get('nationalComplete') is not False
            or value.get('publishable') is not False):
        raise RuntimeError('interleave activation or implementation changed')
    frozen = value.get('frozen')
    paths = _interleave_frozen_paths(root)
    if not isinstance(frozen, dict) or set(frozen) != set(paths):
        raise RuntimeError('interleave frozen inventory differs')
    for name, source in paths.items():
        saved = base64.b64decode(frozen[name]['base64'], validate=True)
        if hashlib.sha256(saved).hexdigest() != frozen[name]['sha256']:
            raise RuntimeError('interleave frozen bytes changed')
        if (initial or name in ('seed', 'recovery0002', 'recovery0005')):
            if source.read_bytes() != saved:
                raise RuntimeError('interleave initial boundary or invariant changed')
    if stage is not None and not initial:
        if (stage.get('phase') != 'running'
                or stage.get('interleaveEnableSha256') != hashlib.sha256(raw).hexdigest()
                or stage.get('interleaveImplementationSha256') != value['implementationSha256']):
            raise RuntimeError('interleave active Stage link changed')
    if (FIRSTPAGE_RECOVERY['verify_attestation'](root) != frozen['recovery0002']['sha256']
            or FIRSTPAGE_RECOVERY_0005['verify_attestation'](root) != frozen['recovery0005']['sha256']):
        raise RuntimeError('interleave original recovery proof changed')
    return value


def interleave_next_first(root, modules):
    return modules['first']['resume_state'](
        Path(root) / 'national-area-first-pages-20261119',
        'firstpage-20261119-auto', first_page_batch_ceiling(
            read_json(Path(root) / 'national-area-tree-seeds-20261119.json')['seedCount']))


def audit_interleave_first(root, modules, *, run_id=None):
    collector = modules['first']['COLLECTOR']
    seed_path = Path(root) / 'national-area-tree-seeds-20261119.json'
    first_dir = Path(root) / 'national-area-first-pages-20261119'
    document, seed_sha = collector['load_verified_seeds'](seed_path, Path(root) / 'area-tree-20261119')
    observations = collector['scan_cache'](first_dir, document['seeds'], seed_sha)
    expected = collector['progress_document'](seed_path, seed_sha, document['seeds'], observations)
    manifest = read_json(first_dir / 'manifest.json')
    expected.pop('auditedAtUtc')
    manifest.pop('auditedAtUtc', None)
    if manifest != expected:
        raise RuntimeError('interleave first-page manifest differs from byte-audited cache')
    next_number, _complete, previous_sha = interleave_next_first(root, modules)
    actual_id = f'firstpage-20261119-auto-{next_number - 1:04d}'
    if run_id is not None and actual_id != run_id:
        raise RuntimeError('interleave first-page child sequence differs')
    status = read_json(first_dir / 'batch-runs' / f'{actual_id}.status.json')
    if (previous_sha != seed_sha or status.get('phase') != 'finished'
            or status.get('runId') != actual_id or status.get('error') is not None
            or status.get('rateLimited') is not False
            or status.get('exitCode') not in (0, 1)
            or status.get('pendingAreas') != expected['pendingAreaCount']
            or status.get('sourceSeedSha256') != seed_sha
            or status.get('seedCount') != document['seedCount']
            or status.get('reusedCache', -1) + status.get('newlySaved', -1) != len(observations)):
        raise RuntimeError('interleave first-page child differs from audited cache')
    return status


def audit_interleave_details(root, modules, run_id, *, previous_completed, max_ids, max_requests):
    incremental = modules['incremental']
    output = Path(root) / 'national-incremental-details-20261119'
    queue = incremental['build_partial_queue'](
        Path(root) / 'national-area-tree-seeds-20261119.json', Path(root) / 'area-tree-20261119',
        Path(root) / 'national-area-first-pages-20261119')
    completed, _attested = incremental['scan_incremental_cache'](output, queue)
    status = read_json(output / 'batch-runs' / f'{run_id}.status.json')
    manifest = read_json(output / 'manifest.json')
    if (status.get('phase') != 'finished' or status.get('runId') != run_id
            or status.get('exitCode') not in (0, 1) or status.get('error') is not None
            or status.get('rateLimited') is not False
            or type(status.get('requestsThisRun')) is not int
            or not 0 <= status['requestsThisRun'] <= max_requests
            or type(status.get('newlySavedDetails')) is not int
            or not 0 <= status['newlySavedDetails'] <= max_ids
            or status['newlySavedDetails'] != len(completed) - previous_completed
            or status.get('completedDetailCount') != len(completed)
            or status.get('sourceInventorySha256') != queue['sourceInventorySha256']
            or status.get('uniqueIdCount') != queue['uniqueIdCount']
            or (status['exitCode'] == 0) != (len(completed) == queue['uniqueIdCount'])):
        raise RuntimeError('interleave detail child differs from audited dual-endpoint cache')
    expected = {key: queue[key] for key in (
        'schemaVersion', 'scope', 'sourceSeedSha256', 'sourceInventorySha256',
        'sourceFirstPageManifestSha256', 'completedAreaCount', 'pendingAreaCount', 'uniqueIdCount')}
    expected.update(completedDetailCount=len(completed),
                    detailsCompleteForCurrentPartialObservation=len(completed) == queue['uniqueIdCount'],
                    nationalComplete=False, snapshotVerified=False, publishable=False)
    manifest.pop('auditedAtUtc', None)
    if manifest != expected:
        raise RuntimeError('interleave detail manifest differs from current source and raw cache')
    return status


def interleave_wait_capacity(root):
    stop = Path(root) / 'batch-runs/stage-handoff.stop'
    if not TREE_AUTO['wait_for_capacity'](root, stop):
        raise RuntimeError('interleave stop file present')
    if (Path(root) / 'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop').exists():
        raise RuntimeError('interleave first-page stop file present')


def run_interleave_cycles(root, prior, credential, enable_sha, *, runner, modules):
    """Run one serial list/detail cycle while holding the Stage singleton."""
    previous = None
    cycle = 1
    if prior.get('interleaveCheckpointName') is not None:
        checkpoint = modules['checkpoint']['verify_waiting'](
            root, prior,
            current_implementation_sha256=credential['implementationSha256'])
        if (type(prior.get('completedCycles')) is not int
                or prior['completedCycles'] != checkpoint['cycleNumber']
                or prior['completedCycles'] >= 9999):
            raise RuntimeError('interleave checkpoint cycle count differs or exhausted')
        previous = {'name': prior['interleaveCheckpointName'],
                    'sha256': prior['interleaveCheckpointSha256']}
        cycle = prior['completedCycles'] + 1
    stage = {**prior, 'phase': 'running', 'stage': 'first-page-controller',
             'interleaveEnableSha256': enable_sha,
             'interleaveImplementationSha256': credential['implementationSha256'],
             'interleaveStartedAtUtc': datetime.now(timezone.utc).isoformat(),
             'nationalComplete': False, 'publishable': False}
    try:
        _save_interleave_status(root, stage)
        while cycle <= 9999:
            verify_interleave_enable(root, stage)
            if previous is not None:
                modules['checkpoint']['_verify_chain'](root, previous['name'], previous['sha256'])
            interleave_wait_capacity(root)
            next_number, complete, _seed_sha = interleave_next_first(root, modules)
            if complete:
                raise RuntimeError('interleave cannot reuse a completed first-page run')
            first_id = f'firstpage-20261119-auto-{next_number:04d}'
            if cycle == 1 and first_id != credential['allowedFirstRunId']:
                raise RuntimeError('interleave first run differs from activation')
            stage.update(stage='first-page-controller', activeFirstPageRunId=first_id)
            _save_interleave_status(root, stage)
            verify_interleave_enable(root, stage)
            child = runner([sys.executable, str(FIRST_AUTO), '--batch-prefix',
                            'firstpage-20261119-auto', '--max-batches', str(prior['firstPageBatchCeiling']),
                            '--yield-after-clean-batches', '1', '--batch-max-areas',
                            '1' if cycle == 1 else '20', '--batch-max-requests',
                            '2' if cycle == 1 else '20'], cwd=PROJECT, check=False)
            if child.returncode not in (0, 5):
                stage['firstPageExitCode'] = child.returncode
                raise RuntimeError('interleave first-page child failed; no detail request')
            first = audit_interleave_first(root, modules, run_id=first_id)
            if child.returncode == 0:
                if first['exitCode'] != 0 or first['pendingAreas'] != 0:
                    raise RuntimeError('interleave terminal first-page result differs')
                verify_interleave_enable(root, stage)
                sync = runner([sys.executable, str(PROJECT / 'scripts/sync-mca-newdata.py')],
                              cwd=PROJECT, check=False)
                if sync.returncode != 0:
                    raise RuntimeError('interleave final local raw mirror failed')
                stage.update(phase='finished', stage='first-page-controller', firstPageExitCode=0,
                             endedAtUtc=datetime.now(timezone.utc).isoformat())
                _save_interleave_status(root, stage)
                return 0
            if first['exitCode'] != 1 or first['pendingAreas'] < 1:
                raise RuntimeError('interleave clean yield does not match first-page status')
            # No detail is allowed before the reviewed successor is clean and
            # its original cache has passed the independent audit above.
            interleave_wait_capacity(root)
            verify_interleave_enable(root, stage)
            incremental = modules['incremental']
            queue = incremental['build_partial_queue'](
                Path(root) / 'national-area-tree-seeds-20261119.json', Path(root) / 'area-tree-20261119',
                Path(root) / 'national-area-first-pages-20261119')
            done, _attested = incremental['scan_incremental_cache'](
                Path(root) / 'national-incremental-details-20261119', queue)
            previous_completed = len(done)
            detail_id = f'inc-20261119-{cycle:04d}'
            if cycle == 1 and detail_id != credential['allowedFirstDetailRunId']:
                raise RuntimeError('interleave first detail run differs from activation')
            max_ids, max_requests = (1, 6) if cycle == 1 else (12, 30)
            stage.update(stage='incremental-detail-controller', activeDetailRunId=detail_id)
            _save_interleave_status(root, stage)
            verify_interleave_enable(root, stage)
            detail_child = runner([sys.executable, str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
                                   '--run-id', detail_id, '--max-ids', str(max_ids),
                                   '--max-requests', str(max_requests), '--interval', '60', '--jitter', '10'],
                                  cwd=PROJECT, check=False)
            if detail_child.returncode not in (0, 1):
                stage['detailExitCode'] = detail_child.returncode
                raise RuntimeError('interleave detail child failed or rate limited')
            detail = audit_interleave_details(
                root, modules, detail_id, previous_completed=previous_completed,
                max_ids=max_ids, max_requests=max_requests)
            if detail['exitCode'] != detail_child.returncode:
                raise RuntimeError('interleave detail exit code differs from audited status')
            checkpoint = modules['checkpoint']['freeze_cycle'](
                root, cycle, first_run_id=first_id, detail_run_id=detail_id,
                implementation_sha256=credential['implementationSha256'],
                prior_recovery_sha256=stage.get('priorRecoveryAttestationSha256'),
                prior_0005_recovery_sha256=stage.get('priorFirstPage0005RecoverySha256'),
                previous_name=previous['name'] if previous else None,
                previous_sha256=previous['sha256'] if previous else None)
            previous = checkpoint
            no_progress = (first.get('newlySaved', 0) == 0
                           and detail.get('newlySavedDetails', 0) == 0)
            if (no_progress and not
                    (first.get('requestBudgetReached') or detail.get('requestBudgetReached'))):
                raise RuntimeError('interleave made no progress without budget exhaustion')
            stage.update(phase='waiting', stage='first-page-controller',
                         interleaveCheckpointName=checkpoint['name'],
                         interleaveCheckpointSha256=checkpoint['sha256'],
                         completedCycles=cycle,
                         reason=('shared hourly budget exhausted; next invocation reaudits'
                                 if no_progress else
                                 'clean serial list/detail cycle; next invocation reaudits'))
            _save_interleave_status(root, stage)
            modules['checkpoint']['verify_waiting'](
                root, stage,
                current_implementation_sha256=credential['implementationSha256'])
            sync = runner([sys.executable, str(PROJECT / 'scripts/sync-mca-newdata.py')],
                          cwd=PROJECT, check=False)
            if sync.returncode != 0:
                raise RuntimeError('interleave local raw mirror failed')
            print(json.dumps({'phase': 'running', 'cycle': cycle,
                              'firstPageRunId': first_id, 'detailRunId': detail_id,
                              'newListPages': first.get('newlySaved', 0),
                              'newCompleteDetails': detail.get('newlySavedDetails', 0),
                              'checkpointSha256': checkpoint['sha256'], 'publishable': False}), flush=True)
            return 0
        raise RuntimeError('interleave cycle ceiling reached')
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, subprocess.SubprocessError) as error:
        stage.update(phase='blocked', error=f'{type(error).__name__}: {error}',
                     endedAtUtc=datetime.now(timezone.utc).isoformat(), publishable=False)
        _save_interleave_status(root, stage)
        print(json.dumps({'phase': 'blocked', 'error': stage['error'],
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


def interleave_entry(args, root, resume_state, runner):
    try:
        prior = read_json(Path(root) / 'batch-runs/stage-handoff.status.json')
        modules = interleave_modules()
        if args.arm_interleave:
            sha = arm_interleave(root, prior, resume_state, modules)
            print(json.dumps({'phase': 'armed', 'interleaveEnableSha256': sha,
                              'requestsSent': 0, 'statusPreserved': True}), flush=True)
            return 0
        if prior.get('phase') != 'waiting' or prior.get('stage') != 'first-page-controller':
            raise RuntimeError('interleave prior running or blocked state requires manual review')
        if prior.get('interleaveCheckpointName') is None:
            credential = verify_interleave_enable(root, prior, initial=True)
            _check_interleave_start(root, prior, resume_state, modules)
        else:
            credential = verify_interleave_enable(root)
            frozen_sha = hashlib.sha256(
                (Path(root) / INTERLEAVE_ENABLE).read_bytes()).hexdigest()
            if prior.get('interleaveEnableSha256') != frozen_sha:
                raise RuntimeError('interleave Stage activation pointer changed')
            modules['checkpoint']['verify_waiting'](
                root, prior,
                current_implementation_sha256=credential['implementationSha256'])
        enable_sha = hashlib.sha256((Path(root) / INTERLEAVE_ENABLE).read_bytes()).hexdigest()
        return run_interleave_cycles(root, prior, credential, enable_sha,
                                     runner=runner, modules=modules)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                          'error': f'{type(error).__name__}: {error}'}, ensure_ascii=False), flush=True)
        return 2


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise RuntimeError(f'{path.name}: expected JSON object')
    return value


def save_status(value: dict) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATUS.with_suffix('.json.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n',
                         encoding='utf-8')
    os.chmod(temporary, 0o600)
    os.replace(temporary, STATUS)


def readiness(root: Path, resume_state) -> tuple[bool, str]:
    manifest = read_json(root / 'area-tree-20261119' / 'manifest.json')
    if (manifest.get('rateLimited') is True or manifest.get('lastError') is not None):
        raise RuntimeError('area tree failed or rate limited; no next-stage request')
    if manifest.get('treeWalkComplete') is not True:
        return False, 'area tree still incomplete'
    last_id, _next_batch, complete = resume_state(
        root, 'tree-20261119-a', 'tree-20261119-auto', 32)
    if not complete:
        raise RuntimeError('tree manifest complete but batch chain incomplete')
    last = read_json(root / 'batch-runs' / f'{last_id}.status.json')
    if (last.get('phase') != 'finished' or last.get('exitCode') != 0
            or last.get('treeWalkComplete') is not True
            or last.get('rateLimited') is not False
            or last.get('savedResponses') != manifest.get('savedResponses')):
        raise RuntimeError('completed tree status differs from manifest')
    shared = (root / 'area-tree-20261119/manifest.json').read_bytes()
    owned = (root / 'area-tree-20261119/run-manifests' / f'{last_id}.json').read_bytes()
    if (last.get('runId') != last_id or manifest.get('runId') != last_id
            or last.get('collectorExitCode') != 0
            or last.get('lastError') is not None or last.get('error') is not None
            or manifest.get('pendingParentIds') != [] or shared != owned
            or hashlib.sha256(owned).hexdigest() != last.get('collectorManifestSha256')):
        raise RuntimeError('completed tree owned manifest differs from final status')
    return True, last_id


def recapture_state(root):
    """Read the original source and strict recapture chain, never request data."""
    output = root / 'area-root-http-recapture-20261119'
    plan = ROOT_RECAPTURE['source_plan'](
        root / 'area-tree-20261119', ROOT_RECAPTURE['SEED'], ROOT_RECAPTURE['SEED_SHA256'])
    cache = ROOT_RECAPTURE['scan_cache'](plan, output)
    runs = output / 'batch-runs'
    paths = sorted(runs.iterdir()) if runs.exists() else []
    number = len(paths) + 1
    complete = False
    try:
        ROOT_RECAPTURE['prior_batch'](output, plan, cache, number)
    except RuntimeError as error:
        if str(error) != 'recapture already complete; no request sent':
            raise
        complete = True
    for path in paths:
        status = read_json(path)
        if (status.get('error') is not None or status.get('rateLimited') is not False
                or type(status.get('requestsThisRun')) is not int
                or not 0 <= status['requestsThisRun'] <= 2
                or not status.get('endedAtUtc')
                or (status.get('outcome') == 'partial'
                    and status.get('requestBudgetReached') is not True)):
            raise RuntimeError('recapture status is not a clean bounded batch')
    if cache['driftParents']:
        raise RuntimeError('recaptured root payload drifted; manual audit required')
    if complete and (cache['pendingParentIds'] or cache['savedResponses'] != 2):
        raise RuntimeError('terminal root recapture lacks two matching responses')
    if not complete and not cache['pendingParentIds']:
        raise RuntimeError('root cache has no verified terminal batch')
    manifest_path = output / 'manifest.json'
    if complete:
        manifest = read_json(manifest_path)
        expected = ROOT_RECAPTURE['progress'](plan, cache, len(paths))
        manifest.pop('auditedAtUtc', None)
        expected.pop('auditedAtUtc')
        if manifest != expected:
            raise RuntimeError('root recapture manifest differs from offline evidence')
    return {'complete': complete, 'nextBatchNumber': number,
            'manifestSha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            if manifest_path.exists() else None}


def first_page_batch_ceiling(seed_count):
    if type(seed_count) is not int or not 1 <= seed_count <= 9999:
        raise RuntimeError('seed inventory exceeds supported first-page batch ceiling')
    # HEAD/partial budget stops consume requests without necessarily saving a
    # page. Allow two batches per seed, bounded by the existing controller cap.
    return min(9999, max(200, seed_count * 2))


def prior_tree_block_is_recoverable(prior, root):
    """Recognize only the old pre-child tree error, with no downstream trace."""
    if (prior.get('error') !=
            'RuntimeError: area tree failed or rate limited; no next-stage request'
            or prior.get('publishable') is not False
            or not set(prior) <= {'phase', 'checkedAtUtc', 'error', 'publishable'}):
        return False
    return not any((root / name).exists() for name in (
        'area-root-http-recapture-20261119',
        'national-area-tree-seeds-20261119.json',
        'national-area-first-pages-20261119'))


def rearm_reviewed_firstpage_block(prior, root, resume_state, implementation, now):
    """One local-only transition; the next tick must reauditedly launch the child."""
    if (prior.get('phase') != 'blocked' or prior.get('firstPageExitCode') != 2
            or prior.get('publishable') is not False
            or (root / 'batch-runs/stage-handoff.stop').exists()
            or (root / 'national-area-first-pages-20261119/batch-runs/'
                'firstpage-20261119-auto.stop').exists()
            or (root / 'national-area-first-pages-20261119/batch-runs/'
                'firstpage-20261119-auto-0003.status.json').exists()):
        return False
    if prior.get('recaptureImplementationSha256') != implementation:
        return False
    raw = STATUS.read_bytes()
    recovery = FIRSTPAGE_RECOVERY
    if (hashlib.sha256(raw).hexdigest() != recovery['CASE']['stageStatusSha256']
            or recovery['backup_path'](root).read_bytes() != raw):
        return False
    with TREE_AUTO['controller_lock'](root / 'batch-runs'):
        with ROOT_RECAPTURE['CORE']['exclusive_run_lock'](root):
            attestation_sha = recovery['verify_attestation'](root)
            ready, final_run = readiness(root, resume_state)
            recapture = recapture_state(root)
            if (not ready or final_run != prior.get('treeFinalRunId')
                    or not recapture['complete']
                    or recapture['manifestSha256'] != prior.get('rootRecaptureManifestSha256')
                    or STATUS.read_bytes() != raw):
                return False
            save_status({
                'phase': 'waiting', 'stage': 'first-page-controller',
                'checkedAtUtc': now, 'reason': 'reviewed first-page -0002 recovery; next tick reaudits',
                'priorBlockedStatusSha256': hashlib.sha256(raw).hexdigest(),
                'priorRecoveryAttestationSha256': attestation_sha,
                'treeFinalRunId': final_run,
                'rootRecaptureManifestSha256': recapture['manifestSha256'],
                'recaptureImplementationSha256': implementation,
                'seedCount': prior['seedCount'],
                'firstPageBatchCeiling': prior['firstPageBatchCeiling'],
                'publishable': False,
            })
    return True


def rearm_reviewed_firstpage_0005_block(prior, root, resume_state,
                                         implementation, now):
    """Explicit local-only rearm; never launched by the periodic task alone."""
    if (prior.get('phase') != 'blocked' or prior.get('firstPageExitCode') != 2
            or prior.get('publishable') is not False
            or prior.get('recaptureImplementationSha256') != implementation
            or (root / 'batch-runs/stage-handoff.stop').exists()
            or (root / 'national-area-first-pages-20261119/batch-runs/'
                'firstpage-20261119-auto.stop').exists()
            or (root / 'national-area-first-pages-20261119/batch-runs/'
                'firstpage-20261119-auto-0006.status.json').exists()):
        return False
    recovery = FIRSTPAGE_RECOVERY_0005
    original = STATUS.read_bytes()
    if (hashlib.sha256(original).hexdigest() != recovery['CASE']['stageStatusSha256']
            or recovery['backup_path'](root).read_bytes() != original):
        return False
    attestation = read_json(recovery['attestation_path'](root))
    earliest = datetime.fromisoformat(attestation['earliestResumeAtUtc'])
    if earliest.tzinfo is None or datetime.fromisoformat(now) < earliest:
        return False
    with TREE_AUTO['controller_lock'](root / 'batch-runs'):
        with ROOT_RECAPTURE['CORE']['exclusive_run_lock'](root):
            attestation_sha = recovery['verify_attestation'](root)
            ready, final_run = readiness(root, resume_state)
            recapture = recapture_state(root)
            if (not ready or final_run != prior.get('treeFinalRunId')
                    or not recapture['complete']
                    or recapture['manifestSha256'] != prior.get('rootRecaptureManifestSha256')
                    or STATUS.read_bytes() != original):
                return False
            ROOT_RECAPTURE['require_hourly_ledger'](root)
            ROOT_RECAPTURE['CORE']['enforce_site_cooldown'](root)
            save_status({
                'phase': 'waiting', 'stage': 'first-page-controller',
                'checkedAtUtc': now,
                'reason': 'reviewed -0005 recovery; next tick reaudits',
                'priorBlockedStatusSha256': hashlib.sha256(original).hexdigest(),
                'priorRecoveryAttestationSha256': prior['priorRecoveryAttestationSha256'],
                'priorFirstPage0005RecoverySha256': attestation_sha,
                'treeFinalRunId': final_run,
                'rootRecaptureManifestSha256': recapture['manifestSha256'],
                'recaptureImplementationSha256': implementation,
                'seedCount': prior['seedCount'],
                'firstPageBatchCeiling': prior['firstPageBatchCeiling'],
                'publishable': False,
            })
    return True


def recapture_implementation_sha256():
    return {name: hashlib.sha256((PROJECT / 'scripts' / name).read_bytes()).hexdigest()
            for name in ('recapture-mca-tree-roots.py', 'fetch-mca-institutions.py',
                         'fetch-mca-area-tree.py', 'build-mca-area-seeds.py')}


def _advance(argv=None, *, root=ROOT, resume_state=None, runner=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch-prefix', default='firstpage-20261119-auto')
    parser.add_argument('--resume-reviewed-0005', action='store_true')
    interleave_action = parser.add_mutually_exclusive_group()
    interleave_action.add_argument('--arm-interleave', action='store_true')
    interleave_action.add_argument('--interleave-details', action='store_true')
    args = parser.parse_args(argv)
    if args.batch_prefix != 'firstpage-20261119-auto':
        parser.error('only the audited first-page batch prefix is accepted')
    resume_state = resume_state or TREE_AUTO['resume_state']
    runner = runner or subprocess.run
    if args.arm_interleave or args.interleave_details:
        return interleave_entry(args, root, resume_state, runner)
    if (Path(root) / INTERLEAVE_ENABLE).exists():
        print(json.dumps({'phase': 'waiting', 'statusPreserved': True,
                          'reason': 'interleave armed; explicit --interleave-details required',
                          'requestsSent': 0}), flush=True)
        return 0
    now = datetime.now(timezone.utc).isoformat()
    try:
        implementation = recapture_implementation_sha256()
        prior = read_json(STATUS) if STATUS.exists() and root == ROOT else None
        reviewed_0005_available = (prior is not None
            and prior.get('phase') == 'blocked'
            and prior.get('firstPageExitCode') == 2
            and FIRSTPAGE_RECOVERY_0005['attestation_path'](root).exists())
        if args.resume_reviewed_0005 or reviewed_0005_available:
            try:
                if prior is not None and rearm_reviewed_firstpage_0005_block(
                        prior, root, resume_state, implementation, now):
                    print(json.dumps({'phase': 'waiting', 'stage': 'first-page-controller',
                                      'reason': 'reviewed -0005 recovery armed; no request sent'}),
                          flush=True)
                    return 0
                if reviewed_0005_available:
                    saved = read_json(FIRSTPAGE_RECOVERY_0005['attestation_path'](root))
                    FIRSTPAGE_RECOVERY_0005['verify_attestation'](root)
                    earliest = datetime.fromisoformat(saved['earliestResumeAtUtc'])
                    if earliest.tzinfo is not None and datetime.fromisoformat(now) < earliest:
                        print(json.dumps({'phase': 'waiting', 'statusPreserved': True,
                                          'reason': 'reviewed -0005 one-hour hold',
                                          'resumeAtUtc': earliest.isoformat()}), flush=True)
                        return 0
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
                print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                                  'error': f'{type(error).__name__}: {error}'},
                                 ensure_ascii=False), flush=True)
                return 2
            print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                              'reason': 'reviewed -0005 recovery conditions not met'},
                             ensure_ascii=False), flush=True)
            return 2
        if (prior is not None and prior.get('phase') == 'blocked'
                and prior.get('firstPageExitCode') == 2):
            try:
                if rearm_reviewed_firstpage_block(
                        prior, root, resume_state, implementation, now):
                    print(json.dumps({'phase': 'waiting', 'stage': 'first-page-controller',
                                      'reason': 'reviewed recovery armed; no request sent'}), flush=True)
                    return 0
            except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
                print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                                  'error': f'{type(error).__name__}: {error}'},
                                 ensure_ascii=False), flush=True)
                return 2
            print(json.dumps({'phase': 'blocked', 'statusPreserved': True,
                              'reason': 'reviewed first-page recovery conditions not met'},
                             ensure_ascii=False), flush=True)
            return 2
        if prior is not None and prior.get('priorRecoveryAttestationSha256') is not None:
            if (prior.get('phase') != 'waiting'
                    or prior.get('stage') != 'first-page-controller'
                    or prior['priorRecoveryAttestationSha256'] !=
                    FIRSTPAGE_RECOVERY['verify_attestation'](root)):
                raise RuntimeError('reviewed first-page recovery chain changed')
        if prior is not None and prior.get('priorFirstPage0005RecoverySha256') is not None:
            if (prior.get('phase') != 'waiting'
                    or prior.get('stage') != 'first-page-controller'
                    or prior['priorFirstPage0005RecoverySha256'] !=
                    FIRSTPAGE_RECOVERY_0005['verify_attestation'](root)):
                raise RuntimeError('reviewed -0005 recovery chain changed')
        recovery_fields = ({'priorRecoveryAttestationSha256':
                            prior['priorRecoveryAttestationSha256']}
                           if prior is not None and
                           prior.get('priorRecoveryAttestationSha256') is not None else {})
        if prior is not None and prior.get('priorFirstPage0005RecoverySha256') is not None:
            recovery_fields['priorFirstPage0005RecoverySha256'] = (
                prior['priorFirstPage0005RecoverySha256'])
        recovering_tree_block = prior is not None and prior.get('phase') == 'blocked'
        if recovering_tree_block and not prior_tree_block_is_recoverable(prior, root):
            print(json.dumps(prior, ensure_ascii=False), flush=True)
            return 2
        if prior is not None and prior.get('phase') == 'running':
            raise RuntimeError('prior stage handoff requires manual review')
        if prior is not None and ('recaptureImplementationSha256' in prior
                or prior.get('stage') == 'root-http-recapture'):
            if prior.get('recaptureImplementationSha256') != implementation:
                raise RuntimeError('root recapture implementation changed; manual audit required')
        try:
            ready, reason = readiness(root, resume_state)
        except (OSError, ValueError, RuntimeError, TypeError, KeyError):
            if not recovering_tree_block:
                raise
            print(json.dumps(prior, ensure_ascii=False), flush=True)
            return 2
        if not ready:
            if recovering_tree_block:
                print(json.dumps(prior, ensure_ascii=False), flush=True)
                return 2
            print(json.dumps({'phase': 'waiting', 'checkedAtUtc': now,
                              'reason': reason}, ensure_ascii=False), flush=True)
            return 0
        # The tree controller can still be exiting after its final child status.
        try:
            with TREE_AUTO['controller_lock'](root / 'batch-runs'):
                with ROOT_RECAPTURE['CORE']['exclusive_run_lock'](root):
                    ready, reason = readiness(root, resume_state)
                    if not ready:
                        raise RuntimeError('completed tree changed during handoff')
                    reproduction = recapture_state(root)
        except RuntimeError as error:
            if str(error) not in ('another tree controller is running',
                                  'another MCA collector is already running'):
                raise
            print(json.dumps({'phase': 'waiting', 'checkedAtUtc': now,
                              'reason': 'tree controller still exiting'},
                             ensure_ascii=False), flush=True)
            return 0
        if root != ROOT:
            raise RuntimeError('test root cannot run production child commands')
        if (root / 'batch-runs/stage-handoff.stop').exists():
            print(json.dumps({'phase': 'waiting', 'reason': 'stop file present'}), flush=True)
            return 0
        if (root / 'national-area-first-pages-20261119/batch-runs/'
            'firstpage-20261119-auto.stop').exists():
            print(json.dumps({'phase': 'waiting', 'reason': 'first-page stop file present'}), flush=True)
            return 0
        if not reproduction['complete']:
            ROOT_RECAPTURE['require_hourly_ledger'](root)
            ROOT_RECAPTURE['CORE']['enforce_site_cooldown'](root)
            current = datetime.now(timezone.utc)
            if TREE_AUTO['next_available_utc'](root, current) > current:
                save_status({'phase': 'waiting', 'stage': 'root-http-recapture',
                             'recaptureImplementationSha256': implementation,
                             'checkedAtUtc': now, 'reason': 'shared hourly budget exhausted',
                             'treeFinalRunId': reason, 'publishable': False})
                return 0
            number = reproduction['nextBatchNumber']
            save_status({'phase': 'running', 'startedAtUtc': now,
                         'recaptureImplementationSha256': implementation,
                         'treeFinalRunId': reason, 'stage': 'root-http-recapture',
                         'recaptureBatchNumber': number, 'publishable': False})
            child = runner([sys.executable, str(RECAPTURE_SCRIPT), '--execute',
                            '--batch-number', str(number), '--max-requests', '2',
                            '--interval', '60', '--jitter', '10', '--timeout', '30'],
                           cwd=PROJECT, check=False, timeout=600)
            reproduction = recapture_state(root)
            if recapture_implementation_sha256() != implementation:
                raise RuntimeError('root recapture implementation changed during child')
            if (reproduction['nextBatchNumber'] != number + 1
                    or child.returncode != (0 if reproduction['complete'] else 1)):
                raise RuntimeError('root recapture exit and verified checkpoint disagree')
            if not reproduction['complete']:
                save_status({'phase': 'waiting', 'stage': 'root-http-recapture',
                             'recaptureImplementationSha256': implementation,
                             'checkedAtUtc': now, 'treeFinalRunId': reason,
                             'recaptureBatchNumber': number,
                             'reason': 'clean partial root recapture; continue next tick',
                             'publishable': False})
                return 0
        save_status({'phase': 'running', 'startedAtUtc': now,
                     'treeFinalRunId': reason, 'stage': 'build-area-seeds',
                     'recaptureImplementationSha256': implementation,
                     'publishable': False, **recovery_fields})
        build = runner([sys.executable, str(BUILDER)], cwd=PROJECT, check=False)
        if build.returncode != 0:
            raise RuntimeError(f'area seed audit exited {build.returncode}')
        seed_count = read_json(root / 'national-area-tree-seeds-20261119.json').get('seedCount')
        batch_ceiling = first_page_batch_ceiling(seed_count)
        save_status({'phase': 'running', 'startedAtUtc': now,
                     'treeFinalRunId': reason, 'stage': 'first-page-controller',
                     'rootRecaptureManifestSha256': reproduction['manifestSha256'],
                     'recaptureImplementationSha256': implementation,
                     'seedCount': seed_count, 'firstPageBatchCeiling': batch_ceiling,
                     'publishable': False, **recovery_fields})
        child = runner([sys.executable, str(FIRST_AUTO), '--batch-prefix',
                        args.batch_prefix, '--max-batches', str(batch_ceiling)],
                       cwd=PROJECT, check=False)
        result = {'phase': 'finished' if child.returncode == 0 else 'blocked',
                  'startedAtUtc': now,
                  'endedAtUtc': datetime.now(timezone.utc).isoformat(),
                  'treeFinalRunId': reason, 'firstPageExitCode': child.returncode,
                  'rootRecaptureManifestSha256': reproduction['manifestSha256'],
                  'recaptureImplementationSha256': implementation,
                  'seedCount': seed_count, 'firstPageBatchCeiling': batch_ceiling,
                  'publishable': False, **recovery_fields}
        save_status(result)
        return child.returncode
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        if root == ROOT:
            save_status({'phase': 'blocked', 'checkedAtUtc': now,
                         'error': f'{type(error).__name__}: {error}',
                         'publishable': False})
        print(json.dumps({'phase': 'blocked', 'error': str(error)},
                         ensure_ascii=False), flush=True)
        return 2


def main(argv=None, *, root=ROOT, resume_state=None, runner=None) -> int:
    # Separate lock spans all child lifetimes. A duplicate Windows task tick
    # must not overwrite the active scheduler's running checkpoint.
    try:
        with ROOT_RECAPTURE['CORE']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
            return _advance(argv, root=root, resume_state=resume_state, runner=runner)
    except ROOT_RECAPTURE['CORE']['FetchError'] as error:
        if str(error) != 'another MCA collector is already running':
            raise
        print(json.dumps({'phase': 'waiting', 'reason': 'another stage handoff is active'}), flush=True)
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
