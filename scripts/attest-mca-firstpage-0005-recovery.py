"""Offline, one-use review of first-page batch -0005's pre-POST clock failure.

The old clock error combines several HTTP outcomes. This attestation does not
claim which one occurred. It freezes the exact failed state, page cache, and
request ledger; a successor may start only after a separate controller review
and the normal site lock, hourly budget, and cooldown checks.
"""

from __future__ import annotations

import argparse
import base64
import binascii
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
COLLECTOR = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                           run_name='mca_firstpage_0005_audit_collector')
TREE_AUTO = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'),
                           run_name='mca_firstpage_0005_audit_lock')
OLD_RECOVERY = runpy.run_path(str(PROJECT / 'scripts/attest-mca-firstpage-0002-recovery.py'),
                              run_name='mca_firstpage_0005_prior_recovery')
PREFIX = 'firstpage-20261119-auto'
PRIOR = PREFIX + '-0004'
FAILED = PREFIX + '-0005'
SUCCESSOR = PREFIX + '-0006'
FAILURE = 'FetchError: server clock calibration failed: invalid or slow HTTP Date response'
CASE = {
    'priorStatusSha256': '509f529f94edadae8b471d375b3845fa7772125a57071df66daa4f9dcafe9bdc',
    'failedStatusSha256': '5ad79f4173ac4cc250357eec89c9537cacbeaf6203cd80ac60a3e4941e32df7a',
    'stageStatusSha256': 'de29ba4c337c0ee909b5fc1d066b6477b4047f55adc62f7f68d81ba917ce0db2',
    'manifestSha256': 'f9562486098a8f19b6f3528ab3f3ec80f5ec73b82f64862b609822df2a49bdd5',
    'ledgerSha256': 'd1390b3537a0320a4a830c8c7ec18bb73f604894f92cd39a6adfa1e54891b000',
    'seedSha256': 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
    'seedCount': 3289, 'priorReused': 50, 'priorSaved': 19,
    'priorRequests': 20, 'savedPageCount': 69, 'failedCode': '130600000000',
    'treeFinalRunId': 'tree-20261119-auto-023',
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def object_from(raw, label):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError) as error:
        raise RuntimeError(f'{label}: invalid JSON') from error
    if not isinstance(value, dict):
        raise RuntimeError(f'{label}: expected object')
    return value


def instant(value, label):
    if not isinstance(value, str):
        raise RuntimeError(f'{label}: missing timestamp')
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as error:
        raise RuntimeError(f'{label}: invalid timestamp') from error
    if moment.tzinfo is None:
        raise RuntimeError(f'{label}: missing timezone')
    return moment.astimezone(timezone.utc)


def attestation_path(root):
    return (Path(root) / 'national-area-first-pages-20261119/batch-runs' /
            f'{FAILED}.recovery.json')


def backup_path(root):
    return (Path(root) / 'task-backups' /
            ('stage-handoff-blocked-' + CASE['stageStatusSha256'][:16] + '.json'))


def evidence(root, now, *, frozen_manifest=None, frozen_ledger=None,
             stage_bytes=None, allow_successor=False):
    """Recalculate only this reviewed failure's immutable evidence."""
    root = Path(root)
    output = root / 'national-area-first-pages-20261119'
    runs = output / 'batch-runs'
    prior_raw = (runs / f'{PRIOR}.status.json').read_bytes()
    failed_raw = (runs / f'{FAILED}.status.json').read_bytes()
    stage_raw = ((root / 'batch-runs/stage-handoff.status.json').read_bytes()
                 if stage_bytes is None else stage_bytes)
    if (digest(prior_raw) != CASE['priorStatusSha256']
            or digest(failed_raw) != CASE['failedStatusSha256']
            or digest(stage_raw) != CASE['stageStatusSha256']):
        raise RuntimeError('reviewed status bytes differ')
    prior = object_from(prior_raw, 'prior status')
    failed = object_from(failed_raw, 'failed status')
    stage = object_from(stage_raw, 'blocked stage status')
    old_sha = OLD_RECOVERY['verify_attestation'](root)
    if (prior.get('runId') != PRIOR or prior.get('phase') != 'finished'
            or prior.get('exitCode') != 1 or prior.get('rateLimited') is not False
            or prior.get('error') is not None or prior.get('requestBudgetReached') is not True
            or prior.get('sourceSeedSha256') != CASE['seedSha256']
            or prior.get('seedCount') != CASE['seedCount']
            or prior.get('reusedCache') != CASE['priorReused']
            or prior.get('newlySaved') != CASE['priorSaved']
            or prior.get('pendingAreas') != CASE['seedCount'] - CASE['savedPageCount']
            or prior.get('requestsThisRun') != CASE['priorRequests']
            or failed.get('runId') != FAILED or failed.get('phase') != 'finished'
            or failed.get('exitCode') != 2 or failed.get('rateLimited') is not False
            or failed.get('error') != FAILURE or failed.get('requestBudgetReached') is not False
            or failed.get('sourceSeedSha256') != CASE['seedSha256']
            or failed.get('seedCount') != CASE['seedCount']
            or failed.get('reusedCache') != CASE['savedPageCount']
            or failed.get('newlySaved') != 0 or failed.get('attemptedAreas') != 1
            or failed.get('pendingAreas') != CASE['seedCount'] - CASE['savedPageCount']
            or failed.get('requestsThisRun') != 1
            or failed.get('lastAreaCode') != CASE['failedCode']
            or stage.get('phase') != 'blocked' or stage.get('firstPageExitCode') != 2
            or stage.get('seedCount') != CASE['seedCount']
            or stage.get('firstPageBatchCeiling') != min(9999, max(200, CASE['seedCount'] * 2))
            or stage.get('treeFinalRunId') != CASE['treeFinalRunId']
            or stage.get('priorRecoveryAttestationSha256') != old_sha
            or stage.get('publishable') is not False):
        raise RuntimeError('failure is not the reviewed -0005 pre-POST clock case')
    prior_end = instant(prior.get('endedAtUtc'), 'prior end')
    start = instant(failed.get('startedAtUtc'), 'failed start')
    end = instant(failed.get('endedAtUtc'), 'failed end')
    stage_end = instant(stage.get('endedAtUtc'), 'stage end')
    if not prior_end <= start < end <= stage_end <= now:
        raise RuntimeError('failure timestamps out of order')
    successor_exists = (runs / f'{SUCCESSOR}.status.json').exists()
    if successor_exists and not allow_successor:
        raise RuntimeError('successor already exists; one-use recovery only')

    seed_path = root / 'national-area-tree-seeds-20261119.json'
    seeds, seed_sha = COLLECTOR['load_verified_seeds'](
        seed_path, root / 'area-tree-20261119')
    if seed_sha != CASE['seedSha256'] or seeds['seedCount'] != CASE['seedCount']:
        raise RuntimeError('official area seed changed')
    saved = COLLECTOR['scan_cache'](output, seeds['seeds'], seed_sha)
    codes = [seed['sbcode'] for seed in seeds['seeds'][:CASE['savedPageCount']]]
    if (seeds['seeds'][CASE['savedPageCount']]['sbcode'] != CASE['failedCode']
            or not set(codes) <= set(saved)
            or (not allow_successor and set(saved) != set(codes))):
        raise RuntimeError('cached area inventory differs from failed batch')
    selected = {code: saved[code] for code in codes}
    manifest_current = (output / 'manifest.json').read_bytes()
    manifest_raw = manifest_current if frozen_manifest is None else frozen_manifest
    if (digest(manifest_raw) != CASE['manifestSha256']
            or not allow_successor and manifest_current != manifest_raw):
        raise RuntimeError('first-page manifest moved or differs')
    expected = COLLECTOR['progress_document'](
        seed_path, seed_sha, seeds['seeds'], selected)
    manifest = object_from(manifest_raw, 'frozen manifest')
    manifest.pop('auditedAtUtc', None)
    expected.pop('auditedAtUtc', None)
    if manifest != expected:
        raise RuntimeError('frozen manifest differs from audited cache')

    ledger_current = (root / 'hourly-request-budget.json').read_bytes()
    ledger_raw = ledger_current if frozen_ledger is None else frozen_ledger
    if (digest(ledger_raw) != CASE['ledgerSha256']
            or not allow_successor and ledger_current != ledger_raw):
        raise RuntimeError('hourly request ledger moved or differs')
    ledger = object_from(ledger_raw, 'frozen ledger')
    if (ledger.get('schemaVersion') != 1 or ledger.get('windowSeconds') != 3600
            or ledger.get('limit') != 60
            or not isinstance(ledger.get('requestStartedAtUtc'), list)):
        raise RuntimeError('frozen ledger schema invalid')
    entries = [instant(value, 'ledger entry') for value in ledger['requestStartedAtUtc']]
    if (not entries or len(entries) > 60 or entries != sorted(set(entries))
            or any(value > now for value in entries)):
        raise RuntimeError('frozen ledger timestamps invalid')
    failed_slots = [value for value in entries if start <= value <= end]
    if len(failed_slots) != 1 or failed_slots[0] != entries[-1]:
        raise RuntimeError('failed batch has unexpected request-slot evidence')
    inventory = [{'areaCode': code, 'fileSha256': selected[code]['storedFileSha256']}
                 for code in codes]
    return {
        'schemaVersion': 1, 'kind': 'mca-reviewed-firstpage-0005-recovery',
        'failedRunId': FAILED, 'priorRunId': PRIOR,
        'allowedSuccessorRunId': SUCCESSOR,
        'priorStatusSha256': digest(prior_raw),
        'failedStatusSha256': digest(failed_raw),
        'stageStatusSha256': digest(stage_raw),
        'priorRecoveryAttestationSha256': old_sha,
        'seedSha256': seed_sha,
        'frozenManifestSha256': digest(manifest_raw),
        'frozenManifestBase64': base64.b64encode(manifest_raw).decode('ascii'),
        'frozenLedgerSha256': digest(ledger_raw),
        'frozenLedgerBase64': base64.b64encode(ledger_raw).decode('ascii'),
        'savedPageCount': len(codes), 'failedBatchReservedSlots': len(failed_slots),
        'savedPageFiles': inventory,
        'headOutcome': 'unknown_non_429_invalid_or_slow_date',
        'earliestResumeAtUtc': (end + timedelta(hours=1)).isoformat(),
        'nationalComplete': False, 'publishable': False,
    }


def verify_attestation(root, failed_run_id=FAILED, *, now=None):
    if failed_run_id != FAILED:
        raise RuntimeError('no reviewed recovery for this first-page run')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    try:
        saved = object_from(attestation_path(root).read_bytes(), 'recovery attestation')
        attested = instant(saved.get('attestedAtUtc'), 'attested at')
        if (not isinstance(saved.get('authorization'), str)
                or not saved['authorization'].strip() or attested > now):
            raise RuntimeError('recovery review authorization or time invalid')
        manifest = base64.b64decode(saved['frozenManifestBase64'], validate=True)
        ledger = base64.b64decode(saved['frozenLedgerBase64'], validate=True)
        stage = backup_path(root).read_bytes()
        successor = (root / 'national-area-first-pages-20261119/batch-runs' /
                     f'{SUCCESSOR}.status.json').exists()
        current = evidence(root, attested, frozen_manifest=manifest,
                           frozen_ledger=ledger, stage_bytes=stage,
                           allow_successor=successor)
        if saved != {**current, 'attestedAtUtc': saved['attestedAtUtc'],
                     'authorization': saved['authorization']}:
            raise RuntimeError('frozen recovery evidence differs')
        return digest(attestation_path(root).read_bytes())
    except (OSError, ValueError, TypeError, KeyError, binascii.Error) as error:
        raise RuntimeError(f'first-page recovery cannot be verified: {error}') from error


def create_attestation(root, *, authorization, now=None):
    if not isinstance(authorization, str) or not authorization.strip():
        raise RuntimeError('explicit reviewed failure authorization required')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    path = attestation_path(root)
    with COLLECTOR['FETCHER']['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        with TREE_AUTO['controller_lock'](root / 'batch-runs'):
            with COLLECTOR['FETCHER']['exclusive_run_lock'](root):
                if path.exists():
                    raise RuntimeError('recovery attestation already exists; no overwrite')
                COLLECTOR['FETCHER']['enforce_site_cooldown'](root)
                if any((root / location).exists() for location in (
                        'batch-runs/stage-handoff.stop',
                        'national-area-first-pages-20261119/batch-runs/'
                        'firstpage-20261119-auto.stop')):
                    raise RuntimeError('stop file present')
                result = evidence(root, now)
                stage_raw = (root / 'batch-runs/stage-handoff.status.json').read_bytes()
                backup = backup_path(root)
                backup.parent.mkdir(parents=True, exist_ok=True)
                if backup.exists():
                    if backup.read_bytes() != stage_raw:
                        raise RuntimeError('existing stage backup differs')
                else:
                    with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
                        stream.write(stage_raw)
                if (root / 'batch-runs/stage-handoff.status.json').read_bytes() != stage_raw:
                    raise RuntimeError('stage status changed while freezing evidence')
                result.update(authorization=authorization.strip(),
                              attestedAtUtc=now.isoformat())
                path.parent.mkdir(parents=True, exist_ok=True)
                with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                               'w', encoding='utf-8') as stream:
                    json.dump(result, stream, ensure_ascii=False, indent=2)
                    stream.write('\n')
                return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorize-reviewed-recovery', required=True)
    args = parser.parse_args(argv)
    try:
        result = create_attestation(ROOT,
                                    authorization=args.authorize_reviewed_recovery)
        print(json.dumps({'failedRunId': result['failedRunId'],
                          'savedPageCount': result['savedPageCount'],
                          'earliestResumeAtUtc': result['earliestResumeAtUtc'],
                          'requestsSent': 0}))
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(json.dumps({'error': str(error), 'requestsSent': 0}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
