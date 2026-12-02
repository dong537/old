"""Freeze and verify only the reviewed first-page -0002 clock failure.

This script is offline. It does not change the failed status or send requests.
An attestation authorizes exactly one successor batch, using the normal site
lock, cooldown, hourly ledger and collector. It does not certify coverage.
"""

from __future__ import annotations

import argparse
import base64
import binascii
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
COLLECTOR = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                           run_name='mca_firstpage_recovery_collector')
TREE_AUTO = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'),
                           run_name='mca_firstpage_recovery_lock')
PREFIX = 'firstpage-20261119-auto'
PRIOR = PREFIX + '-0001'
FAILED = PREFIX + '-0002'
SUCCESSOR = PREFIX + '-0003'
FAILURE = 'FetchError: server clock calibration failed: URLError'
CASE = {
    'priorStatusSha256': '8ef7a9f52415a5bfbbebbf38efbc9a861c1a53a8a59d4c3c9ddeda14158fc157',
    'failedStatusSha256': '3edf5563d2a04abfa0c9bf9e8989552d850fee247e281153933117cbe76590b2',
    'stageStatusSha256': 'e2b0f8c929ba7c02f9b8adc373c1545ad086852a92282d90b897cae260d4a55c',
    'manifestSha256': '003bd4e035a3915198c02d447f163f7a0f2f695331fe3a55b63e6e5e14da4e63',
    'seedSha256': 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
    'seedCount': 3289, 'priorSaved': 19, 'failedSaved': 12,
    'requestSlots': 15, 'failedCode': '659900000000',
    'treeFinalRunId': 'tree-20261119-auto-023',
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def timestamp(value, label):
    if not isinstance(value, str):
        raise RuntimeError(f'{label} missing')
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError as error:
        raise RuntimeError(f'{label} invalid') from error
    if stamp.tzinfo is None:
        raise RuntimeError(f'{label} lacks timezone')
    return stamp.astimezone(timezone.utc)


def document(raw, label):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError) as error:
        raise RuntimeError(f'{label} invalid JSON') from error
    if not isinstance(value, dict):
        raise RuntimeError(f'{label} is not an object')
    return value


def attestation_path(root):
    return Path(root) / 'national-area-first-pages-20261119/batch-runs' / f'{FAILED}.recovery.json'


def backup_path(root):
    return Path(root) / 'task-backups' / ('stage-handoff-blocked-' + CASE['stageStatusSha256'][:16] + '.json')


def evidence(root, now, *, frozen_manifest=None, frozen_ledger=None,
             stage_bytes=None, allow_successor=False):
    """Recompute every frozen source field; future pages may only be appended."""
    root = Path(root)
    output = root / 'national-area-first-pages-20261119'
    runs = output / 'batch-runs'
    prior_raw = (runs / f'{PRIOR}.status.json').read_bytes()
    failed_raw = (runs / f'{FAILED}.status.json').read_bytes()
    stage_raw = (root / 'batch-runs/stage-handoff.status.json').read_bytes() if stage_bytes is None else stage_bytes
    if (digest(prior_raw) != CASE['priorStatusSha256']
            or digest(failed_raw) != CASE['failedStatusSha256']
            or digest(stage_raw) != CASE['stageStatusSha256']):
        raise RuntimeError('reviewed status bytes differ')
    prior, failed, stage = (document(raw, name) for raw, name in (
        (prior_raw, 'prior status'), (failed_raw, 'failed status'),
        (stage_raw, 'stage status')))
    if (prior.get('runId') != PRIOR or prior.get('phase') != 'finished'
            or prior.get('exitCode') != 1 or prior.get('rateLimited') is not False
            or prior.get('error') is not None or prior.get('requestBudgetReached') is not True
            or prior.get('reusedCache') != 0 or prior.get('newlySaved') != CASE['priorSaved']
            or prior.get('pendingAreas') != CASE['seedCount'] - CASE['priorSaved']
            or failed.get('runId') != FAILED or failed.get('phase') != 'finished'
            or failed.get('exitCode') != 2 or failed.get('rateLimited') is not False
            or failed.get('requestBudgetReached') is not False
            or failed.get('error') != FAILURE
            or failed.get('sourceSeedSha256') != CASE['seedSha256']
            or prior.get('sourceSeedSha256') != CASE['seedSha256']
            or failed.get('seedCount') != CASE['seedCount']
            or prior.get('seedCount') != CASE['seedCount']
            or failed.get('reusedCache') != CASE['priorSaved']
            or failed.get('newlySaved') != CASE['failedSaved']
            or failed.get('pendingAreas') != CASE['seedCount'] - CASE['priorSaved'] - CASE['failedSaved']
            or failed.get('requestsThisRun') != CASE['requestSlots']
            or failed.get('lastAreaCode') != CASE['failedCode']
            or stage.get('phase') != 'blocked' or stage.get('firstPageExitCode') != 2
            or stage.get('seedCount') != CASE['seedCount']
            or stage.get('firstPageBatchCeiling') != min(9999, max(200, CASE['seedCount'] * 2))
            or stage.get('treeFinalRunId') != CASE['treeFinalRunId']
            or stage.get('publishable') is not False):
        raise RuntimeError('failure is not the reviewed non-429 clock case')
    p_start, p_end = timestamp(prior.get('startedAtUtc'), 'prior start'), timestamp(prior.get('endedAtUtc'), 'prior end')
    start, end = timestamp(failed.get('startedAtUtc'), 'failed start'), timestamp(failed.get('endedAtUtc'), 'failed end')
    stage_end = timestamp(stage.get('endedAtUtc'), 'stage end')
    if not p_start <= p_end <= start <= end <= stage_end <= now:
        raise RuntimeError('reviewed batch time order invalid')
    successor_path = runs / f'{SUCCESSOR}.status.json'
    if not allow_successor and successor_path.exists():
        raise RuntimeError('successor already exists; attestation is one-use')

    seed_path = root / 'national-area-tree-seeds-20261119.json'
    seeds, seed_sha = COLLECTOR['load_verified_seeds'](seed_path, root / 'area-tree-20261119')
    if seed_sha != CASE['seedSha256'] or seeds['seedCount'] != CASE['seedCount']:
        raise RuntimeError('official area seed changed')
    observations = COLLECTOR['scan_cache'](output, seeds['seeds'], seed_sha)
    count = CASE['priorSaved'] + CASE['failedSaved']
    expected_codes = [item['sbcode'] for item in seeds['seeds'][:count]]
    if (seeds['seeds'][count]['sbcode'] != CASE['failedCode']
            or not set(expected_codes) <= set(observations)
            or (not allow_successor and set(observations) != set(expected_codes))
            or CASE['failedCode'] in observations and not allow_successor):
        raise RuntimeError('reviewed cached area inventory differs')
    selected = {code: observations[code] for code in expected_codes}
    current_manifest = (output / 'manifest.json').read_bytes()
    manifest_raw = current_manifest if frozen_manifest is None else frozen_manifest
    if digest(manifest_raw) != CASE['manifestSha256']:
        raise RuntimeError('reviewed manifest bytes differ')
    if not allow_successor and current_manifest != manifest_raw:
        raise RuntimeError('shared first-page manifest moved before recovery')
    manifest = document(manifest_raw, 'frozen manifest')
    expected = COLLECTOR['progress_document'](seed_path, seed_sha, seeds['seeds'], selected)
    manifest.pop('auditedAtUtc', None)
    expected.pop('auditedAtUtc')
    if manifest != expected:
        raise RuntimeError('frozen manifest differs from validated cache')
    inventory = [{'areaCode': code, 'fileSha256': selected[code]['storedFileSha256']}
                 for code in expected_codes]

    ledger_raw = (root / 'hourly-request-budget.json').read_bytes() if frozen_ledger is None else frozen_ledger
    ledger = document(ledger_raw, 'frozen hourly ledger')
    if (ledger.get('schemaVersion') != 1 or ledger.get('windowSeconds') != 3600
            or ledger.get('limit') != 60 or not isinstance(ledger.get('requestStartedAtUtc'), list)
            or len(ledger['requestStartedAtUtc']) > 60):
        raise RuntimeError('frozen hourly ledger schema invalid')
    entries = [timestamp(item, 'ledger entry') for item in ledger['requestStartedAtUtc']]
    if entries != sorted(set(entries)) or any(item > now for item in entries):
        raise RuntimeError('frozen hourly ledger sequence invalid')
    slots = [item for item in entries if start <= item <= end]
    if len(slots) != CASE['requestSlots']:
        raise RuntimeError('failed batch request-slot ledger differs')
    # The ledger counts reserved slots, not proved wire requests. Match saved
    # POST checkpoints; the remaining slots are not presented as responses.
    matched = set()
    for code in expected_codes[CASE['priorSaved']:]:
        wrapper = COLLECTOR['read_json'](output / f'area-{code}/pages/00001.json')
        requested = timestamp(wrapper.get('requestedAtUtc'), 'cached POST request')
        candidates = [index for index, item in enumerate(slots)
                      if index not in matched and 0 <= (requested - item).total_seconds() <= 5]
        if len(candidates) != 1:
            raise RuntimeError('saved POST and request-slot ledger differ')
        matched.add(candidates[0])
    if len(matched) != CASE['failedSaved'] or max(matched) == len(slots) - 1:
        raise RuntimeError('failed clock slot or saved POST cannot be isolated')
    return {
        'schemaVersion': 1, 'kind': 'mca-reviewed-firstpage-0002-recovery',
        'failedRunId': FAILED, 'priorRunId': PRIOR, 'allowedSuccessorRunId': SUCCESSOR,
        'priorStatusSha256': digest(prior_raw), 'failedStatusSha256': digest(failed_raw),
        'stageStatusSha256': digest(stage_raw), 'seedSha256': seed_sha,
        'frozenManifestSha256': digest(manifest_raw),
        'frozenManifestBase64': base64.b64encode(manifest_raw).decode('ascii'),
        'frozenLedgerSha256': digest(ledger_raw),
        'frozenLedgerBase64': base64.b64encode(ledger_raw).decode('ascii'),
        'savedPageCount': count, 'failedBatchReservedSlots': len(slots),
        'savedPageFiles': inventory, 'publishable': False,
    }


def verify_attestation(root, failed_run_id=FAILED, *, now=None):
    if failed_run_id != FAILED:
        raise RuntimeError('no reviewed first-page recovery for this run')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    try:
        raw = attestation_path(root).read_bytes()
        saved = document(raw, 'recovery attestation')
        attested = timestamp(saved.get('attestedAtUtc'), 'attestation time')
        if not isinstance(saved.get('authorization'), str) or not saved['authorization'].strip() or attested > now:
            raise RuntimeError('reviewed recovery authorization or time invalid')
        backup = backup_path(root).read_bytes()
        manifest = base64.b64decode(saved['frozenManifestBase64'], validate=True)
        ledger = base64.b64decode(saved['frozenLedgerBase64'], validate=True)
        has_successor = (root / 'national-area-first-pages-20261119/batch-runs' /
                         f'{SUCCESSOR}.status.json').exists()
        current = evidence(root, attested, frozen_manifest=manifest,
                           frozen_ledger=ledger, stage_bytes=backup,
                           allow_successor=has_successor)
        if saved != {**current, 'attestedAtUtc': saved['attestedAtUtc'],
                     'authorization': saved['authorization']}:
            raise RuntimeError('frozen recovery evidence differs')
        return digest(raw)
    except (OSError, ValueError, TypeError, KeyError, binascii.Error) as error:
        raise RuntimeError(f'first-page recovery evidence cannot be verified: {error}') from error


def create_attestation(root, *, authorization, now=None):
    if not isinstance(authorization, str) or not authorization.strip():
        raise RuntimeError('explicit reviewed-failure authorization required')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    path = attestation_path(root)
    with TREE_AUTO['controller_lock'](root / 'batch-runs'), COLLECTOR['FETCHER']['exclusive_run_lock'](root):
        if path.exists():
            raise RuntimeError('recovery attestation already exists; no overwrite')
        COLLECTOR['FETCHER']['enforce_site_cooldown'](root)
        result = evidence(root, now)
        stage_raw = (root / 'batch-runs/stage-handoff.status.json').read_bytes()
        backup = backup_path(root)
        backup.parent.mkdir(parents=True, exist_ok=True)
        if backup.exists():
            if backup.read_bytes() != stage_raw:
                raise RuntimeError('existing stage status backup differs')
        else:
            with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
                stream.write(stage_raw)
        if (root / 'batch-runs/stage-handoff.status.json').read_bytes() != stage_raw:
            raise RuntimeError('stage status changed during evidence freeze')
        result.update(authorization=authorization.strip(), attestedAtUtc=now.isoformat())
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorize-reviewed-recovery', required=True)
    args = parser.parse_args(argv)
    try:
        result = create_attestation(ROOT, authorization=args.authorize_reviewed_recovery)
        print(json.dumps({'failedRunId': result['failedRunId'],
                          'savedPageCount': result['savedPageCount'], 'requestsSent': 0}))
        return 0
    except (RuntimeError, OSError, ValueError) as error:
        print(json.dumps({'error': str(error), 'requestsSent': 0}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
