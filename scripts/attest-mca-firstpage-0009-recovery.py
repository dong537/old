"""Freeze one reviewed MCA first-page POST disconnect for a separate V2 chain.

This module never contacts the site, repairs a failed status, or changes the
existing V1 interleave activation. A successful attestation is private evidence,
not proof that the missing POST returned a valid response or that a national
snapshot is complete.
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
                           run_name='mca_0009_audit_collector')
TREE_AUTO = runpy.run_path(str(PROJECT / 'scripts/run-mca-tree-auto-resume.py'),
                           run_name='mca_0009_audit_lock')
V1_STAGE = runpy.run_path(str(PROJECT / 'scripts/run-mca-stage-handoff.py'),
                          run_name='mca_0009_v1_stage')
V1_CHECKPOINT = runpy.run_path(str(PROJECT / 'scripts/mca-interleave-state.py'),
                               run_name='mca_0009_v1_checkpoint')
PREFIX = 'firstpage-20261119-auto-'
PRIOR = PREFIX + '0008'
FAILED = PREFIX + '0009'
SUCCESSOR = PREFIX + '0010'
DETAIL_SUCCESSOR = 'inc-20261119-0004'
FAILURE = 'RemoteDisconnected: Remote end closed connection without response'
CASE = {
    'priorStatusSha256': 'c0bd0bb0d65891ec7c1c5424d271d445428590fd5e4b7b4132d3c06051884d4f',
    'failedStatusSha256': '3f53d5dcb92097b0f6158d18e2ec35edfeb791046e757c2737835d07bf5a0128',
    'stageStatusSha256': '952f412362857eda4acb81565a9d45b5e08a31eabba8918d9ddf125f3454ead2',
    'oldEnableSha256': 'b5be22b6703868dd1a1c090ec4520ab4d0aa7ad221d9c7701ea4d5c4de4c0c58',
    'oldCheckpointSha256': 'd651fbc7c27cc26a021296695cadec0f1d0b96745e189ace56ad3916e64f47a9',
    'manifestSha256': 'dac4942aff718c65d7578cde555b6b2eebe85d1167c0d6d8b67ea8c68b15ad2e',
    'ledgerSha256': 'c73e758959b2c538dea51442a287293f1709fb3df5431b392ad7d5dee38d73c5',
    'seedSha256': 'a452763d87e4fd46b43c2a3219d209911cad5fd4351a9ace8e7a254774d7b094',
    'seedCount': 3289, 'priorPageCount': 108, 'savedPageCount': 119,
    'failedCode': '220700000000', 'requestsThisRun': 13,
    'ledgerEntryCount': 55,
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def document(raw, label):
    try:
        value = json.loads(raw)
    except (ValueError, TypeError) as error:
        raise RuntimeError(f'{label}: invalid JSON') from error
    if not isinstance(value, dict):
        raise RuntimeError(f'{label}: expected object')
    return value


def instant(value, label):
    if not isinstance(value, str):
        raise RuntimeError(f'{label}: timestamp missing')
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise RuntimeError(f'{label}: invalid timestamp') from error
    if parsed.tzinfo is None:
        raise RuntimeError(f'{label}: timezone missing')
    return parsed.astimezone(timezone.utc)


def attestation_path(root):
    return (Path(root) / 'national-area-first-pages-20261119/batch-runs' /
            f'{FAILED}.recovery-v2.json')


def _paths(root):
    root = Path(root)
    first = root / 'national-area-first-pages-20261119'
    return {
        'prior': first / 'batch-runs' / f'{PRIOR}.status.json',
        'failed': first / 'batch-runs' / f'{FAILED}.status.json',
        'stage': root / 'batch-runs/stage-handoff.status.json',
        'enable': root / 'batch-runs/interleave-enable-20261119.json',
        'checkpoint': root / 'batch-runs/interleave-checkpoints/cycle-0003.json',
        'manifest': first / 'manifest.json',
        'ledger': root / 'hourly-request-budget.json',
        'seed': root / 'national-area-tree-seeds-20261119.json',
        'successor': first / 'batch-runs' / f'{SUCCESSOR}.status.json',
        'detailSuccessor': root / 'national-incremental-details-20261119/batch-runs' /
                           f'{DETAIL_SUCCESSOR}.status.json',
    }


def evidence(root, now, *, frozen_manifest=None, frozen_ledger=None,
             frozen_stage=None, allow_successor=False):
    """Recompute the reviewed case from old bytes and verified cached pages."""
    root = Path(root)
    paths = _paths(root)
    prior_raw, failed_raw = paths['prior'].read_bytes(), paths['failed'].read_bytes()
    live_stage = paths['stage'].read_bytes()
    stage_raw = live_stage if frozen_stage is None else frozen_stage
    enable_raw, checkpoint_raw = paths['enable'].read_bytes(), paths['checkpoint'].read_bytes()
    if (digest(prior_raw) != CASE['priorStatusSha256']
            or digest(failed_raw) != CASE['failedStatusSha256']
            or digest(live_stage) != CASE['stageStatusSha256']
            or digest(stage_raw) != CASE['stageStatusSha256']
            or digest(enable_raw) != CASE['oldEnableSha256']
            or digest(checkpoint_raw) != CASE['oldCheckpointSha256']
            or digest(paths['seed'].read_bytes()) != CASE['seedSha256']):
        raise RuntimeError('reviewed V1 status, activation, checkpoint or seed bytes differ')
    if (paths['successor'].exists() or paths['detailSuccessor'].exists()) and not allow_successor:
        raise RuntimeError('successor already exists; one-use recovery only')
    prior = document(prior_raw, 'prior status')
    failed = document(failed_raw, 'failed status')
    stage = document(stage_raw, 'old Stage status')
    checkpoint = document(checkpoint_raw, 'old checkpoint')
    enable = V1_STAGE['verify_interleave_enable'](root)
    if enable != document(enable_raw, 'old enable'):
        raise RuntimeError('old activation changed during audit')
    if V1_CHECKPOINT['_verify_chain'](root, 'cycle-0003.json',
                                       CASE['oldCheckpointSha256']) != 3:
        raise RuntimeError('old interleave checkpoint chain incomplete')
    if (checkpoint.get('firstPageRunId') != PRIOR
            or checkpoint.get('detailRunId') != 'inc-20261119-0003'
            or checkpoint.get('implementationSha256') != enable['implementationSha256']
            or prior.get('runId') != PRIOR or prior.get('phase') != 'finished'
            or prior.get('exitCode') != 1 or prior.get('error') is not None
            or prior.get('rateLimited') is not False
            or prior.get('pendingAreas') != CASE['seedCount'] - CASE['priorPageCount']
            or failed.get('runId') != FAILED or failed.get('phase') != 'finished'
            or failed.get('exitCode') != 2 or failed.get('error') != FAILURE
            or failed.get('rateLimited') is not False
            or failed.get('sourceSeedSha256') != CASE['seedSha256']
            or failed.get('seedCount') != CASE['seedCount']
            or failed.get('reusedCache') != CASE['priorPageCount']
            or failed.get('newlySaved') != CASE['savedPageCount'] - CASE['priorPageCount']
            or failed.get('attemptedAreas') != failed['newlySaved'] + 1
            or failed.get('pendingAreas') != CASE['seedCount'] - CASE['savedPageCount']
            or failed.get('requestsThisRun') != CASE['requestsThisRun']
            or failed.get('requestBudgetReached') is not False
            or failed.get('lastAreaCode') != CASE['failedCode']
            or stage.get('phase') != 'blocked'
            or stage.get('stage') != 'first-page-controller'
            or stage.get('activeFirstPageRunId') != FAILED
            or stage.get('firstPageExitCode') != 2
            or stage.get('interleaveEnableSha256') != CASE['oldEnableSha256']
            or stage.get('interleaveCheckpointName') != 'cycle-0003.json'
            or stage.get('interleaveCheckpointSha256') != CASE['oldCheckpointSha256']
            or stage.get('interleaveImplementationSha256') != enable['implementationSha256']
            or stage.get('completedCycles') != 3
            or stage.get('seedCount') != CASE['seedCount']
            or stage.get('publishable') is not False):
        raise RuntimeError('failed batch is not the reviewed -0009 POST-disconnect case')
    prior_end = instant(prior.get('endedAtUtc'), 'prior end')
    start = instant(failed.get('startedAtUtc'), 'failed start')
    end = instant(failed.get('endedAtUtc'), 'failed end')
    stage_end = instant(stage.get('endedAtUtc'), 'stage end')
    if not prior_end <= start < end <= stage_end <= now:
        raise RuntimeError('failure timestamps out of order')

    seeds, seed_sha = COLLECTOR['load_verified_seeds'](
        paths['seed'], root / 'area-tree-20261119')
    if seed_sha != CASE['seedSha256'] or seeds['seedCount'] != CASE['seedCount']:
        raise RuntimeError('official area seed differs')
    ordered = [seed['sbcode'] for seed in seeds['seeds']]
    expected_codes = ordered[:CASE['savedPageCount']]
    if ordered[CASE['savedPageCount']] != CASE['failedCode']:
        raise RuntimeError('failed area is not next in official seed order')
    first = root / 'national-area-first-pages-20261119'
    saved = COLLECTOR['scan_cache'](first, seeds['seeds'], seed_sha)
    if (not set(expected_codes) <= set(saved)
            or not allow_successor and set(saved) != set(expected_codes)):
        raise RuntimeError('cached first-page inventory differs from failed batch')
    selected = {code: saved[code] for code in expected_codes}
    manifest_live = paths['manifest'].read_bytes()
    manifest_raw = manifest_live if frozen_manifest is None else frozen_manifest
    if (digest(manifest_raw) != CASE['manifestSha256']
            or not allow_successor and manifest_live != manifest_raw):
        raise RuntimeError('frozen first-page manifest moved or differs')
    manifest = document(manifest_raw, 'frozen first-page manifest')
    expected = COLLECTOR['progress_document'](
        paths['seed'], seed_sha, seeds['seeds'], selected)
    manifest.pop('auditedAtUtc', None)
    expected.pop('auditedAtUtc', None)
    if manifest != expected:
        raise RuntimeError('frozen manifest differs from verified raw page cache')
    inventory = [{'areaCode': code, 'fileSha256': selected[code]['storedFileSha256']}
                 for code in expected_codes]

    ledger_live = paths['ledger'].read_bytes()
    ledger_raw = ledger_live if frozen_ledger is None else frozen_ledger
    if (digest(ledger_raw) != CASE['ledgerSha256']
            or not allow_successor and ledger_live != ledger_raw):
        raise RuntimeError('frozen hourly request ledger moved or differs')
    ledger = document(ledger_raw, 'frozen hourly ledger')
    if (ledger.get('schemaVersion') != 1 or ledger.get('windowSeconds') != 3600
            or ledger.get('limit') != 60
            or not isinstance(ledger.get('requestStartedAtUtc'), list)
            or len(ledger['requestStartedAtUtc']) != CASE['ledgerEntryCount']):
        raise RuntimeError('frozen hourly ledger schema or count differs')
    entries = [instant(value, 'ledger slot') for value in ledger['requestStartedAtUtc']]
    if (entries != sorted(set(entries)) or any(value > now for value in entries)):
        raise RuntimeError('frozen hourly ledger order or time invalid')
    slots = [value for value in entries if start <= value <= end]
    if len(slots) != CASE['requestsThisRun'] or slots[-1] != entries[-1]:
        raise RuntimeError('failed batch request slots differ from ledger')
    for index, code in enumerate(expected_codes[CASE['priorPageCount']:]):
        page = document((first / f'area-{code}/pages/00001.json').read_bytes(),
                        'newly saved first page')
        requested = instant(page.get('requestedAtUtc'), 'saved POST request')
        fetched = instant(page.get('fetchedAtUtc'), 'saved POST response')
        if (abs((requested - slots[index + 1]).total_seconds()) > 5
                or not requested <= fetched <= end):
            raise RuntimeError('saved POST requests do not match middle ledger slots')
    last_page = document((first / f'area-{expected_codes[-1]}/pages/00001.json').read_bytes(),
                         'last saved page')
    if slots[-1] <= instant(last_page.get('fetchedAtUtc'), 'last saved response'):
        raise RuntimeError('failed request slot does not follow saved POST responses')
    if not allow_successor and CASE['failedCode'] in saved:
        raise RuntimeError('failed POST unexpectedly has a cached response')
    return {
        'schemaVersion': 1, 'kind': 'mca-reviewed-firstpage-0009-v2-migration',
        'failedRunId': FAILED, 'priorRunId': PRIOR,
        'allowedSuccessorRunId': SUCCESSOR,
        'allowedDetailSuccessorRunId': DETAIL_SUCCESSOR,
        'oldEnableSha256': digest(enable_raw),
        'oldCheckpointName': 'cycle-0003.json',
        'oldCheckpointSha256': digest(checkpoint_raw),
        'priorStatusSha256': digest(prior_raw),
        'failedStatusSha256': digest(failed_raw),
        'oldStageStatusSha256': digest(stage_raw),
        'frozenStageBase64': base64.b64encode(stage_raw).decode('ascii'),
        'seedSha256': seed_sha,
        'frozenManifestSha256': digest(manifest_raw),
        'frozenManifestBase64': base64.b64encode(manifest_raw).decode('ascii'),
        'frozenLedgerSha256': digest(ledger_raw),
        'frozenLedgerBase64': base64.b64encode(ledger_raw).decode('ascii'),
        'savedPageCount': len(expected_codes),
        'savedPageFiles': inventory,
        'failedBatchReservedSlots': len(slots),
        'failedCode': CASE['failedCode'],
        'failureClass': 'likely_read_only_list_post_disconnected_unknown_response',
        'earliestResumeAtUtc': (end + timedelta(hours=1)).isoformat(),
        'nationalComplete': False, 'publishable': False,
    }


def verify_attestation(root, *, now=None):
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    try:
        raw = attestation_path(root).read_bytes()
        saved = document(raw, 'recovery attestation')
        attested = instant(saved.get('attestedAtUtc'), 'attestation time')
        if (not isinstance(saved.get('authorization'), str)
                or not saved['authorization'].strip() or attested > now):
            raise RuntimeError('recovery authorization or time invalid')
        manifest = base64.b64decode(saved['frozenManifestBase64'], validate=True)
        ledger = base64.b64decode(saved['frozenLedgerBase64'], validate=True)
        stage = base64.b64decode(saved['frozenStageBase64'], validate=True)
        paths = _paths(root)
        successor = paths['successor'].exists() or paths['detailSuccessor'].exists()
        current = evidence(root, attested, frozen_manifest=manifest,
                           frozen_ledger=ledger, frozen_stage=stage,
                           allow_successor=successor)
        if saved != {**current, 'attestedAtUtc': saved['attestedAtUtc'],
                     'authorization': saved['authorization']}:
            raise RuntimeError('frozen recovery evidence differs')
        return digest(raw)
    except (OSError, ValueError, TypeError, KeyError, binascii.Error) as error:
        raise RuntimeError(f'first-page -0009 recovery cannot be verified: {error}') from error


def create_attestation(root, *, authorization, now=None):
    if not isinstance(authorization, str) or not authorization.strip():
        raise RuntimeError('explicit reviewed-failure authorization required')
    root = Path(root)
    now = now or datetime.now(timezone.utc)
    path = attestation_path(root)
    fetcher = COLLECTOR['FETCHER']
    with fetcher['exclusive_run_lock'](root / 'batch-runs/stage-handoff-lock'):
        with TREE_AUTO['controller_lock'](root / 'batch-runs'):
            with fetcher['exclusive_run_lock'](root):
                if path.exists():
                    raise RuntimeError('recovery attestation already exists; no overwrite')
                fetcher['enforce_site_cooldown'](root)
                if any((root / location).exists() for location in (
                        'batch-runs/stage-handoff.stop',
                        'national-area-first-pages-20261119/batch-runs/'
                        'firstpage-20261119-auto.stop')):
                    raise RuntimeError('stop file present')
                result = evidence(root, now)
                result.update(authorization=authorization.strip(),
                              attestedAtUtc=now.isoformat())
                path.parent.mkdir(parents=True, exist_ok=True)
                with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                               'w', encoding='utf-8') as stream:
                    json.dump(result, stream, ensure_ascii=False, indent=2)
                    stream.write('\n')
                    stream.flush()
                    os.fsync(stream.fileno())
                return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true',
                        help='Offline read-only evidence or attestation verification')
    action.add_argument('--authorize-reviewed-recovery')
    args = parser.parse_args(argv)
    try:
        if args.check:
            if attestation_path(ROOT).exists():
                sha = verify_attestation(ROOT)
                print(json.dumps({'phase': 'attested',
                                  'attestationSha256': sha, 'requestsSent': 0}))
            else:
                result = evidence(ROOT, datetime.now(timezone.utc))
                print(json.dumps({'phase': 'evidence-valid',
                                  'savedPageCount': result['savedPageCount'],
                                  'failedBatchReservedSlots': result['failedBatchReservedSlots'],
                                  'failedCode': result['failedCode'],
                                  'earliestResumeAtUtc': result['earliestResumeAtUtc'],
                                  'requestsSent': 0}))
            return 0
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
