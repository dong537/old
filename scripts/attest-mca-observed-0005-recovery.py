"""Offline one-use recovery of the exact Observed handoff failure after -0005.

This tool never requests the MCA site. --apply changes only the local Observed
status at a clean Stage waiting boundary after preserving immutable evidence.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
STAGE = runpy.run_path(str(PROJECT / 'scripts/run-mca-stage-handoff.py'), run_name='observed_0005_stage')
OBSERVED = runpy.run_path(str(PROJECT / 'scripts/run-mca-observed-stage-handoff.py'), run_name='observed_0005_observed')
TREE = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'), run_name='observed_0005_tree')
CORE = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-institutions.py'), run_name='observed_0005_core')
STATE = runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'), run_name='observed_0005_checkpoint')
OBSERVED_REL = Path('batch-runs/observed-stage-handoff.status.json')
STAGE_REL = Path('batch-runs/stage-handoff.status.json')
FAILED_REL = Path('national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0005.status.json')
RECOVERY_REL = Path('national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto-0005.recovery.json')
OLD_STAGE_REL = Path('task-backups/stage-handoff-blocked-de29ba4c337c0ee9.json')
ENABLE_REL = Path('batch-runs/interleave-enable-20261119.json')
PROOF_REL = Path('batch-runs/observed-firstpage-0005.recovery.json')
STOP_PATHS = (
    Path('batch-runs/observed-stage-handoff.stop'),
    Path('batch-runs/stage-handoff.stop'),
    Path('national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop'),
)
CASE = {
    'observedStatusSha256': '8c4c699fa047a37e8894d562b478925ccc5706e068e1c7d69dfb70e3612afdf7',
    'failedStatusSha256': '5ad79f4173ac4cc250357eec89c9537cacbeaf6203cd80ac60a3e4941e32df7a',
    'stageStatusSha256': 'de29ba4c337c0ee909b5fc1d066b6477b4047f55adc62f7f68d81ba917ce0db2',
    'upstreamRecoverySha256': '4dd4a85104147ad569d76f90addebef8b8f6921319f541e232f985b441d61cf8',
}
OBSERVED_AT = '2026-11-19T08:44:50.359789+00:00'
CLOCK_FAILURE = 'FetchError: server clock calibration failed: invalid or slow HTTP Date response'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_object(path: Path, label: str) -> tuple[bytes, dict]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise RuntimeError(f'{label} must be an object')
    return raw, value


def timestamp(value: str, label: str) -> datetime:
    if not isinstance(value, str):
        raise RuntimeError(f'{label} timestamp missing')
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise RuntimeError(f'{label} timezone missing')
    return moment.astimezone(timezone.utc)


def backup_path(root: Path) -> Path:
    return Path(root) / 'task-backups' / f"observed-stage-handoff-blocked-{CASE['observedStatusSha256'][:16]}.json"


def proof_path(root: Path) -> Path:
    return Path(root) / PROOF_REL


def write_exclusive(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def evidence(root: Path, now: datetime) -> dict:
    root = Path(root).resolve()
    observed_raw, observed = read_object(root / OBSERVED_REL, 'reviewed Observed status')
    expected = {
        'schemaVersion': 1, 'phase': 'blocked', 'checkedAtUtc': OBSERVED_AT,
        'stage': None, 'reason': 'RuntimeError: first-page handoff failed or disagrees',
        'childExitCode': None, 'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False, 'knownLevel4NodeCount': None, 'coverageGaps': [],
    }
    if sha(observed_raw) != CASE['observedStatusSha256'] or observed != expected:
        raise RuntimeError('reviewed Observed blocked status differs')
    failed_raw, failed = read_object(root / FAILED_REL, 'historical first-page failure')
    old_stage_raw, old_stage = read_object(root / OLD_STAGE_REL, 'historical Stage failure')
    recovery_raw, _ = read_object(root / RECOVERY_REL, 'historical recovery proof')
    if (sha(failed_raw) != CASE['failedStatusSha256']
            or sha(old_stage_raw) != CASE['stageStatusSha256']
            or sha(recovery_raw) != CASE['upstreamRecoverySha256']
            or STAGE['FIRSTPAGE_RECOVERY_0005']['verify_attestation'](root) != CASE['upstreamRecoverySha256']
            or failed.get('runId') != 'firstpage-20261119-auto-0005'
            or failed.get('phase') != 'finished' or failed.get('exitCode') != 2
            or failed.get('error') != CLOCK_FAILURE or failed.get('requestsThisRun') != 1
            or failed.get('newlySaved') != 0 or failed.get('rateLimited') is not False
            or old_stage.get('phase') != 'blocked' or old_stage.get('firstPageExitCode') != 2
            or old_stage.get('publishable') is not False):
        raise RuntimeError('historical -0005 failure or recovery proof differs')
    if not (timestamp(failed.get('startedAtUtc'), 'failed start')
            < timestamp(failed.get('endedAtUtc'), 'failed end')
            <= timestamp(old_stage.get('endedAtUtc'), 'old Stage end')
            < timestamp(observed['checkedAtUtc'], 'Observed block') <= now):
        raise RuntimeError('historical failure time order differs')
    if not OBSERVED['no_observed_downstream_trace'](root):
        raise RuntimeError('Observed downstream trace exists')
    if any((root / relative).exists() for relative in STOP_PATHS):
        raise RuntimeError('MCA stop file present')
    stage_raw, stage = read_object(root / STAGE_REL, 'current Stage')
    if (stage.get('phase') != 'waiting' or stage.get('stage') != 'first-page-controller'
            or stage.get('publishable') is not False
            or type(stage.get('completedCycles')) is not int or stage['completedCycles'] < 1):
        raise RuntimeError('upstream Stage is not a clean waiting boundary')
    enable_raw, _ = read_object(root / ENABLE_REL, 'interleave activation')
    credential = STAGE['verify_interleave_enable'](root)
    if (stage.get('interleaveEnableSha256') != sha(enable_raw)
            or stage.get('interleaveImplementationSha256') != credential.get('implementationSha256')
            or stage.get('priorFirstPage0005RecoverySha256') != CASE['upstreamRecoverySha256']):
        raise RuntimeError('interleave activation or provenance differs')
    checkpoint = STATE['verify_waiting'](
        root, stage, current_implementation_sha256=credential['implementationSha256'])
    if checkpoint.get('cycleNumber') != stage['completedCycles']:
        raise RuntimeError('clean waiting checkpoint cycle differs')
    seed_raw, seed = read_object(root / 'national-area-tree-seeds-20261119.json', 'official area seed')
    tree_raw, tree = read_object(root / 'area-tree-20261119/manifest.json', 'official area tree')
    if (checkpoint.get('sourceSeedSha256') != sha(seed_raw)
            or seed.get('seedCount') != stage.get('seedCount')
            or tree.get('treeWalkComplete') is not True or tree.get('pendingParentIds') != []
            or tree.get('lastError') is not None or tree.get('rateLimited') is not False):
        raise RuntimeError('official tree or source seed differs')
    STAGE['ROOT_RECAPTURE']['require_hourly_ledger'](root)
    CORE['enforce_site_cooldown'](root)
    ledger_raw = (root / 'hourly-request-budget.json').read_bytes()
    cooldown = root / 'rate-limit.json'
    return {
        'observedStatusSha256': sha(observed_raw), 'failedStatusSha256': sha(failed_raw),
        'oldStageStatusSha256': sha(old_stage_raw), 'upstreamRecoverySha256': sha(recovery_raw),
        'currentStageStatusSha256': sha(stage_raw), 'interleaveEnableSha256': sha(enable_raw),
        'checkpointName': stage['interleaveCheckpointName'],
        'checkpointSha256': stage['interleaveCheckpointSha256'],
        'treeManifestSha256': sha(tree_raw), 'seedSha256': sha(seed_raw),
        'hourlyLedgerSha256': sha(ledger_raw),
        'rateLimitSha256': sha(cooldown.read_bytes()) if cooldown.exists() else None,
    }


def recover(root: Path = ROOT, *, apply: bool = False, now: datetime | None = None) -> dict:
    root = Path(root).resolve()
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise RuntimeError('review time must have timezone')
    now = now.astimezone(timezone.utc)
    if proof_path(root).exists():
        raise RuntimeError('Observed -0005 recovery proof already exists')
    if not apply:
        result = evidence(root, now)
        return {'state': 'eligible_at_read_time', 'requestsSent': 0,
                'observedStatusSha256': result['observedStatusSha256'],
                'checkpointSha256': result['checkpointSha256']}
    runs = root / 'batch-runs'
    with ExitStack() as locks:
        locks.enter_context(CORE['exclusive_run_lock'](runs / 'observed-stage-lock'))
        locks.enter_context(CORE['exclusive_run_lock'](runs / 'stage-handoff-lock'))
        locks.enter_context(TREE['controller_lock'](runs))
        locks.enter_context(CORE['exclusive_run_lock'](root))
        if proof_path(root).exists():
            raise RuntimeError('Observed -0005 recovery proof already exists')
        result = evidence(root, now)
        observed_raw = (root / OBSERVED_REL).read_bytes()
        backup = backup_path(root)
        if backup.exists():
            raise RuntimeError('reviewed Observed backup already exists')
        write_exclusive(backup, observed_raw)
        if backup.read_bytes() != observed_raw:
            raise RuntimeError('reviewed Observed backup differs')
        proof = {
            'schemaVersion': 1, 'kind': 'mca-reviewed-observed-0005-handoff-recovery',
            'attestedAtUtc': now.isoformat(),
            'backupPath': str(backup.relative_to(root)).replace('\\', '/'),
            'recoveryImplementationSha256': sha(Path(__file__).read_bytes()),
            **result, 'nationalComplete': False, 'publishable': False,
        }
        proof_raw = (json.dumps(proof, ensure_ascii=False, sort_keys=True,
                                separators=(',', ':')) + '\n').encode('utf-8')
        write_exclusive(proof_path(root), proof_raw)
        if evidence(root, now) != result or (root / OBSERVED_REL).read_bytes() != observed_raw:
            raise RuntimeError('recovery source changed before Observed migration')
        waiting = OBSERVED['private_status'](
            'waiting', stage='first-pages',
            reason='attested -0005 handoff failure; recheck upstream next tick')
        waiting['observed0005Recovery'] = {
            'path': str(PROOF_REL).replace('\\', '/'), 'sha256': sha(proof_raw)}
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('wb', dir=runs, prefix='observed-stage-handoff.',
                                             suffix='.tmp', delete=False) as stream:
                temporary = Path(stream.name)
                os.chmod(temporary, 0o600)
                stream.write((json.dumps(waiting, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
            if evidence(root, now) != result or (root / OBSERVED_REL).read_bytes() != observed_raw:
                raise RuntimeError('recovery source changed before atomic replace')
            os.replace(temporary, root / OBSERVED_REL)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        current = json.loads((root / OBSERVED_REL).read_bytes())
        if (current != waiting or sha(proof_path(root).read_bytes())
                != current['observed0005Recovery']['sha256'] or backup.read_bytes() != observed_raw):
            raise RuntimeError('Observed recovery write did not verify')
        return {'state': 'rearmed_waiting', 'requestsSent': 0,
                'observedStatusSha256': result['observedStatusSha256'],
                'checkpointSha256': result['checkpointSha256']}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='migrate only the exact reviewed blocked state')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(recover(apply=args.apply), ensure_ascii=False))
        return 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'state': 'blocked', 'reason': str(error), 'requestsSent': 0}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
