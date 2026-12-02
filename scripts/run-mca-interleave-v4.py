"""One manual MCA list/detail grey batch after the frozen -0013 HEAD failure.

--check is read only. --once may send at most one new first-page request and
one dual-endpoint detail, under one controller/tree/site lock scope. It never
rearms V3 or schedules another batch; a second --once is always refused.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import runpy

PROJECT = Path(__file__).resolve().parents[1]
ATTEST = runpy.run_path(str(PROJECT / 'scripts/attest-mca-firstpage-0013-clock-v4.py'),
                        run_name='mca_v4_failure_proof')
LOCKED = runpy.run_path(str(PROJECT / 'scripts/collect-mca-v4-under-controller-lock.py'),
                        run_name='mca_v4_locked_collectors')
V3 = ATTEST['V3']
FIRST = ATTEST['FIRST']
ROOT = ATTEST['ROOT'].resolve()
STATUS_REL = Path('batch-runs/interleave-v4.status.json')
CHECKPOINT_REL = Path('batch-runs/interleave-v4-checkpoints/grey-0001.json')
FIRST_SNAPSHOT_REL = Path('batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json')
DETAIL_SNAPSHOT_REL = Path('batch-runs/interleave-v4-checkpoints/grey-0001.detail-manifest.json')
IMPLEMENTATION_FILES = (
    'attest-mca-firstpage-0013-clock-v4.py',
    'collect-mca-v4-under-controller-lock.py',
    'run-mca-interleave-v4.py',
)
STOP_FILES = (
    'batch-runs/stage-handoff.stop', 'batch-runs/interleave-v2.stop',
    'batch-runs/interleave-v3.stop', 'batch-runs/interleave-v4.stop',
    'national-area-first-pages-20261119/batch-runs/firstpage-20261119-auto.stop',
)


class Permit:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.active = False
        self.stage = None


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def implementation() -> dict[str, str]:
    return {name: digest((PROJECT / 'scripts' / name).read_bytes())
            for name in IMPLEMENTATION_FILES}


def read(path: Path) -> tuple[bytes, dict]:
    return V3['read_object'](path)


def safe_status(root: Path, status: dict, *, first=False) -> None:
    V3['save_status'](root / STATUS_REL, status, first=first)


def runtime_quiet(runtime=None) -> None:
    observe = runtime or ATTEST['RUNTIME']['RUNTIME']['_windows_observation']
    ATTEST['RUNTIME']['quiet_runtime'](observe())


def require_stops_clear(root: Path) -> None:
    if any((root / name).exists() for name in STOP_FILES):
        raise RuntimeError('MCA stop file present')


def ledger_slots(root: Path) -> tuple[bytes, list[datetime]]:
    FIRST['require_hourly_ledger'](root)
    raw, value = read(root / 'hourly-request-budget.json')
    entries = [ATTEST['moment'](item) for item in value['requestStartedAtUtc']]
    if entries != sorted(set(entries)) or len(entries) > 60:
        raise RuntimeError('shared request ledger order invalid')
    return raw, entries


def ledger_delta(before: list[datetime], after: list[datetime],
                 child: dict, *, cap: int) -> list[datetime]:
    """Allow only chronological pruning plus this child's booked slots."""
    count = child.get('requestsThisRun')
    if type(count) is not int or not 0 <= count <= cap or len(after) > 60:
        raise RuntimeError('child request count invalid')
    new = after[-count:] if count else []
    old = after[:-count] if count else after
    if (old != before[len(before) - len(old):] or len(old) > len(before)
            or new != sorted(set(new))
            or (new and before and new[0] <= before[-1])
            or (new and old and new[0] <= old[-1])
            or len(after) != len(old) + count):
        raise RuntimeError('shared ledger changed beyond chronological pruning')
    started = ATTEST['moment'](child['startedAtUtc'])
    ended = ATTEST['moment'](child['endedAtUtc'])
    if any(not started <= item <= ended for item in new):
        raise RuntimeError('new request slot outside child batch')
    return new


def old_sources_unchanged(root: Path, proof: dict) -> None:
    paths = proof['sourceSha256']
    for name in (
            'batch-runs/interleave-v3.status.json',
            'national-area-first-pages-20261119/batch-runs/' +
            ATTEST['FAILED_ID'] + '.status.json',
            'batch-runs/interleave-v3-checkpoints/cycle-0002.json'):
        if digest((root / name).read_bytes()) != paths[name]:
            raise RuntimeError('frozen V3 failure evidence changed')
    checkpoint, first_snapshot, detail_snapshot = V3['checkpoint_paths'](root, 2)
    if (digest(checkpoint.read_bytes()) != ATTEST['CASE']['checkpoint']
            or digest(first_snapshot.read_bytes()) != paths['frozenFirstManifest']
            or digest(detail_snapshot.read_bytes()) != paths['frozenDetailManifest']
            or digest((root / ATTEST['PROOF_REL']).read_bytes())
            != proof['v4ProofSha256']):
        raise RuntimeError('V3 snapshot or V4 proof changed')


def audit_first(root: Path, proof: dict, before: dict, child: dict) -> tuple[bytes, dict]:
    first_dir = root / V3['FIRST_REL']
    raw, saved = read(first_dir / 'batch-runs' /
                      (ATTEST['FIRST_SUCCESSOR'] + '.status.json'))
    if saved != child:
        raise RuntimeError('first-page child status differs from persisted bytes')
    seeds, seed_sha = FIRST['load_verified_seeds'](
        root / 'national-area-tree-seeds-20261119.json', root / 'area-tree-20261119')
    observations = FIRST['scan_cache'](first_dir, seeds['seeds'], seed_sha)
    ordered = [seed['sbcode'] for seed in seeds['seeds']]
    if (child.get('runId') != ATTEST['FIRST_SUCCESSOR']
            or child.get('phase') != 'finished' or child.get('exitCode') != 1
            or child.get('error') is not None or child.get('rateLimited') is not False
            or child.get('requestBudgetReached') is not False
            or child.get('sourceSeedSha256') != proof['seedSha256']
            or child.get('seedCount') != 3289
            or child.get('reusedCache') != proof['savedPageCount']
            or child.get('attemptedAreas') != 1 or child.get('newlySaved') != 1
            or child.get('pendingAreas') != 3289 - proof['savedPageCount'] - 1
            or child.get('lastAreaCode') != ATTEST['FAILED_CODE']
            or type(child.get('requestsThisRun')) is not int
            or not 1 <= child['requestsThisRun'] <= 2
            or len(observations) != proof['savedPageCount'] + 1
            or set(observations) != set(ordered[:proof['savedPageCount'] + 1])
            or any(observations.get(code) != item for code, item in before.items())):
        raise RuntimeError('V4 first-page grey batch failed audit; detail not started')
    manifest_raw, manifest = read(first_dir / 'manifest.json')
    expected = FIRST['progress_document'](
        root / 'national-area-tree-seeds-20261119.json', seed_sha,
        seeds['seeds'], observations)
    manifest = dict(manifest)
    manifest.pop('auditedAtUtc', None)
    expected.pop('auditedAtUtc')
    if manifest != expected:
        raise RuntimeError('V4 first-page manifest differs from raw pages')
    old_sources_unchanged(root, proof)
    return manifest_raw, saved


def checkpoint(root: Path, proof: dict, first: dict, detail: dict,
               first_manifest: bytes, detail_manifest: bytes,
               ledger: bytes) -> tuple[str, str]:
    first_raw = (root / V3['FIRST_REL'] / 'batch-runs' /
                 (ATTEST['FIRST_SUCCESSOR'] + '.status.json')).read_bytes()
    detail_raw = (root / V3['DETAIL_REL'] / 'batch-runs' /
                  (ATTEST['DETAIL_SUCCESSOR'] + '.status.json')).read_bytes()
    payload = {
        'schemaVersion': 1, 'kind': 'mca-interleave-v4-one-shot-grey',
        'v4ProofSha256': proof['v4ProofSha256'],
        'priorV3CheckpointSha256': ATTEST['CASE']['checkpoint'],
        'firstRunId': ATTEST['FIRST_SUCCESSOR'],
        'detailRunId': ATTEST['DETAIL_SUCCESSOR'],
        'newListPages': first['newlySaved'],
        'newCompleteDetails': detail['newlySavedDetails'],
        'fileSha256': {'firstStatus': digest(first_raw),
                       'detailStatus': digest(detail_raw),
                       'firstManifest': digest(first_manifest),
                       'detailManifest': digest(detail_manifest),
                       'hourlyLedger': digest(ledger)},
        'nationalComplete': False, 'publishable': False,
    }
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    V3['exclusive'](root / FIRST_SNAPSHOT_REL, first_manifest)
    V3['exclusive'](root / DETAIL_SNAPSHOT_REL, detail_manifest)
    V3['exclusive'](root / CHECKPOINT_REL, raw)
    return CHECKPOINT_REL.name, digest(raw)


def check(root: Path = ROOT, *, runtime=None) -> dict:
    root = Path(root).resolve()
    if root != ROOT:
        raise RuntimeError('V4 root differs from reviewed private source')
    if (root / STATUS_REL).exists():
        raise RuntimeError('V4 grey batch already started; no repeat')
    runtime_quiet(runtime)
    require_stops_clear(root)
    proof = ATTEST['check'](root)
    FIRST['FETCHER']['enforce_site_cooldown'](root)
    ledger, slots = ledger_slots(root)
    if digest(ledger) != proof['proof']['sourceSha256']['hourlyLedger']:
        raise RuntimeError('shared ledger changed since V4 proof')
    now = datetime.now(timezone.utc)
    if sum(item > now - timedelta(hours=1) for item in slots) > 52:
        raise RuntimeError('insufficient shared hourly budget for grey list/detail')
    return {'phase': 'ready', 'proofSha256': proof['proofSha256'],
            'priorPages': proof['proof']['savedPageCount'],
            'priorDetails': proof['proof']['completedDetailCount'],
            'requestCap': 8, 'publishable': False}


def run_once(root: Path = ROOT, *, runtime=None, first_runner=None,
             detail_runner=None) -> dict:
    """Hold all three locks across preflight, both children and final audit."""
    root = Path(root).resolve()
    if root != ROOT or (root / STATUS_REL).exists():
        raise RuntimeError('V4 root differs or one-shot batch already started')
    modules = V3['modules']()
    lock = modules['fetcher']['exclusive_run_lock']
    tree_lock = modules['tree']['controller_lock']
    with lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with lock(root):
                # The second runtime read is inside the full lock scope.
                ready = check(root, runtime=runtime)
                proof = dict(ATTEST['check'](root)['proof'])
                proof['v4ProofSha256'] = ready['proofSha256']
                seeds, seed_sha = FIRST['load_verified_seeds'](
                    root / 'national-area-tree-seeds-20261119.json',
                    root / 'area-tree-20261119')
                prior_pages = FIRST['scan_cache'](
                    root / V3['FIRST_REL'], seeds['seeds'], seed_sha)
                old_modules = V3['modules']()
                prior_proof, _ = V3['verify_migration'](root, old_modules)
                queue, done = V3['_detail_cache'](root, old_modules, prior_proof)
                if len(prior_pages) != 158 or len(done) != 40:
                    raise RuntimeError('V4 source moved after attested preflight')
                ledger_before_raw, before_slots = ledger_slots(root)
                if digest(ledger_before_raw) != proof['sourceSha256']['hourlyLedger']:
                    raise RuntimeError('V4 ledger changed before first request')
                state = {
                    'schemaVersion': 1, 'kind': 'mca-reviewed-interleave-v4',
                    'phase': 'running', 'stage': 'first-page-controller',
                    'startedAtUtc': now_utc(), 'endedAtUtc': None,
                    'proofSha256': ready['proofSha256'],
                    'implementationSha256': implementation(),
                    'activeFirstPageRunId': ATTEST['FIRST_SUCCESSOR'],
                    'activeDetailRunId': None,
                    'ledgerBeforeSha256': digest(ledger_before_raw),
                    'nationalComplete': False, 'publishable': False,
                }
                safe_status(root, state, first=True)
                permit = Permit(root)
                permit.active = True
                try:
                    permit.stage = 'first-page-controller'
                    if state['implementationSha256'] != implementation():
                        raise RuntimeError('V4 implementation changed before first request')
                    first = (first_runner or LOCKED['first_page'])(
                        root, ATTEST['FIRST_SUCCESSOR'], permit=permit)
                    if first.get('exitCode') != 1 or first.get('error') is not None:
                        raise RuntimeError('V4 first-page child failed; detail not started')
                    first_manifest, first_saved = audit_first(
                        root, proof, prior_pages, first)
                    ledger_first_raw, after_first_slots = ledger_slots(root)
                    first_new = ledger_delta(before_slots, after_first_slots,
                                             first_saved, cap=2)
                    if len(first_new) != first_saved['requestsThisRun']:
                        raise RuntimeError('V4 first request ledger mismatch')
                    runtime_quiet(runtime)
                    require_stops_clear(root)
                    FIRST['FETCHER']['enforce_site_cooldown'](root)
                    state.update(stage='incremental-detail-controller',
                                 activeDetailRunId=ATTEST['DETAIL_SUCCESSOR'],
                                 firstStatusSha256=digest((root / V3['FIRST_REL'] /
                                     'batch-runs' / (ATTEST['FIRST_SUCCESSOR'] +
                                                    '.status.json')).read_bytes()),
                                 firstManifestSha256=digest(first_manifest),
                                 ledgerAfterFirstSha256=digest(ledger_first_raw))
                    safe_status(root, state)
                    permit.stage = 'incremental-detail-controller'
                    if state['implementationSha256'] != implementation():
                        raise RuntimeError('V4 implementation changed before detail request')
                    detail = (detail_runner or LOCKED['detail'])(
                        root, ATTEST['DETAIL_SUCCESSOR'], permit=permit)
                    if detail.get('exitCode') not in (0, 1) or detail.get('error') is not None:
                        raise RuntimeError('V4 detail child failed')
                    audited = V3['audit_detail_batch'](
                        root, old_modules, ATTEST['DETAIL_SUCCESSOR'],
                        previous_completed=len(done), max_ids=1, max_requests=6)
                    if (audited != detail or audited.get('newlySavedDetails') != 1
                            or audited.get('rateLimited') is not False):
                        raise RuntimeError('V4 detail source or child status invalid')
                    if (root / V3['FIRST_REL'] / 'manifest.json').read_bytes() != first_manifest:
                        raise RuntimeError('first-page manifest changed during detail batch')
                    detail_manifest = (root / V3['DETAIL_REL'] / 'manifest.json').read_bytes()
                    ledger_final_raw, final_slots = ledger_slots(root)
                    detail_new = ledger_delta(after_first_slots, final_slots,
                                              audited, cap=6)
                    if len(detail_new) != audited['requestsThisRun']:
                        raise RuntimeError('V4 detail request ledger mismatch')
                    if state['implementationSha256'] != implementation():
                        raise RuntimeError('V4 implementation changed during grey batch')
                    old_sources_unchanged(root, proof)
                    name, checkpoint_sha = checkpoint(
                        root, proof, first_saved, audited, first_manifest,
                        detail_manifest, ledger_final_raw)
                    finished = {**state, 'phase': 'finished',
                                'endedAtUtc': now_utc(),
                                'checkpointName': name,
                                'checkpointSha256': checkpoint_sha,
                                'newListPages': 1, 'newCompleteDetails': 1,
                                'ledgerFinalSha256': digest(ledger_final_raw)}
                    safe_status(root, finished)
                    return {'phase': 'finished', 'newListPages': 1,
                            'newCompleteDetails': 1,
                            'checkpointSha256': checkpoint_sha,
                            'publishable': False}
                except Exception as error:
                    blocked = {**state, 'phase': 'blocked', 'endedAtUtc': now_utc(),
                               'error': f'{type(error).__name__}: {error}',
                               'publishable': False}
                    safe_status(root, blocked)
                    return {'phase': 'blocked', 'error': blocked['error'],
                            'publishable': False}
                finally:
                    permit.active = False
                    permit.stage = None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--once', action='store_true')
    args = parser.parse_args(argv)
    try:
        value = check() if args.check else run_once()
        print(json.dumps(value, ensure_ascii=False), flush=True)
        return 2 if value.get('phase') == 'blocked' else 0
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        failure = {'phase': 'blocked',
                   'error': f'{type(error).__name__}: {error}',
                   'publishable': False}
        # --once can fail after an HTTP reservation or after a status-write
        # error; without a persisted audit, claiming zero requests is unsafe.
        if args.check:
            failure['requestsSent'] = 0
        print(json.dumps(failure, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
