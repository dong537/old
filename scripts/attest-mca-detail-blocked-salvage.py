"""Zero-HTTP, one-time attestation for the frozen blocked MCA detail run.

--check reads evidence only; --attest exclusively writes one private salvage
receipt without changing the blocked run; --verify delegates to the collector's
independent salvage verifier. None of these actions starts collection.
"""

from __future__ import annotations

import argparse
from datetime import timedelta
import json
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'),
                      run_name='mca_detail_salvage_core')
ROOT = CORE['ROOT']
RUN_ID = 'detail-20261120-1322'
PREFIX = ('13651', '14294')
CANDIDATE = '00dd3f99b24948f38ae092930ca147c3'
ERROR = 'RuntimeError: item ledger transition differs'
SOURCE_INVENTORY_SHA = 'b53fa527ae22c708a2e4b1a438f64a420079110c08517cad491ac4a96fddc0f6'
STATUS_SHA = '64efa06f9f06c1a84ffabae13fa66ebb37918fb99f6b4b185dc87bb4fe271e02'
PLAN_SHA = '0d8687bc8a9eb2f9ce2682b80618196ef3306fb39b3a7a15156a0deb424eb394'
RUN_INVENTORY_SHA = '4a5656922ede20ea01fad8289a833c6383e7e82a4487e145bcbe63678b09315a'
FLAGS = CORE['FLAGS']


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise RuntimeError(reason)


def salvage_path(root: Path) -> Path:
    return CORE['safe'](root.parent / 'mca-detail-collection/salvages' /
                        f'{RUN_ID}.json')


def replay_ledger(before: dict, after: dict) -> list:
    """Replay each persisted request slot's hourly prune-and-append rule."""
    previous, current = CORE['slots'](before), CORE['slots'](after)
    require(len(current) >= 3 and len(previous) >= 1,
            'incident ledger is missing its three new slots')
    new = current[-3:]
    state = previous[:]
    for slot in new:
        require(not state or (slot - state[-1]).total_seconds() >= 60,
                'incident request interval is below 60 seconds')
        state = [old for old in state if old > slot - timedelta(hours=1)]
        require(len(state) < 60, 'incident hourly request budget exceeded')
        state.append(slot)
    require(state == current, 'incident ledger does not replay exactly')
    return new


def build_document(root=ROOT, *, queue_builder=None) -> dict:
    """Inspect exact frozen incident and construct, but do not write, proof."""
    root = CORE['guard'](root, {'queue_builder': queue_builder})
    folder = CORE['paths'](root) / RUN_ID
    inventory_before = CORE['inventory'](folder)
    status_raw, status = CORE['read'](folder / 'status.json')
    plan_raw, plan = CORE['read'](folder / 'plan.json')
    if root == ROOT:
        require(CORE['sha'](status_raw) == STATUS_SHA
                and CORE['sha'](plan_raw) == PLAN_SHA
                and CORE['sha'](CORE['canonical'](inventory_before))
                    == RUN_INVENTORY_SHA,
                'frozen incident status, plan, or full inventory SHA changed')
    require(status.get('phase') == 'blocked' and status.get('error') == ERROR
            and status.get('runId') == plan.get('runId') == RUN_ID
            and status.get('completedIds') == list(PREFIX)
            and status.get('requestsThisRun') == 9
            and all(status.get(key) is False and plan.get(key) is False
                    for key in FLAGS)
            and plan.get('maxIds') == 5 and plan.get('maxRequests') == 30
            and plan.get('selectedIds', [])[:3] == [*PREFIX, CANDIDATE]
            and len(plan['selectedIds']) == 5
            and not (folder / 'receipt.json').exists(),
            'blocked incident status, plan, or receipt differs')
    require(len(inventory_before) == 25 and set(inventory_before) >=
            {'plan.json', 'status.json'}, 'blocked incident file inventory differs')
    queue = CORE['checked_queue'](root, queue_builder)
    require(queue['sourceInventorySha256'] == plan.get('sourceInventorySha256')
            and queue['sourceFirstPageManifestSha256'] ==
                plan.get('sourceFirstPageManifestSha256')
            and (root != ROOT or queue['sourceInventorySha256'] ==
                 SOURCE_INVENTORY_SHA), 'blocked incident source queue differs')
    verified = CORE['verify_run'](root, RUN_ID, queue_builder=queue_builder)
    require(verified.get('phase') == 'blocked'
            and verified.get('runCommitted') is False
            and verified.get('verified') is True
            and verified.get('completedIds') == list(PREFIX)
            and verified.get('verifiedRequestSlots') == 6,
            'blocked incident committed prefix differs')
    item_root = folder / 'items'
    require({path.name for path in item_root.iterdir()} ==
            {*PREFIX, CANDIDATE} and
            all(path.is_dir() and not path.is_symlink()
                for path in item_root.iterdir()),
            'blocked incident item set differs')
    first, second = (item_root / identifier for identifier in PREFIX)
    candidate = item_root / CANDIDATE
    require(not (candidate / 'receipt.json').exists()
            and (first / 'ledger-after.json').read_bytes() ==
                (second / 'ledger-before.json').read_bytes()
            and (second / 'ledger-after.json').read_bytes() ==
                (candidate / 'ledger-before.json').read_bytes(),
            'candidate receipt exists or ledger chain differs')
    _raw, before = CORE['read'](candidate / 'ledger-before.json')
    _raw, after = CORE['read'](candidate / 'ledger-after.json')
    new = replay_ledger(before, after)
    require(CORE['moment'](status['endedAtUtc']) >= new[-1],
            'blocked incident ended before final request slot')
    candidate_receipt = {
        'schemaVersion': 1, 'kind': 'mca-detail-item-receipt',
        'institutionId': CANDIDATE, 'startedAtUtc': new[0].isoformat(),
        'endedAtUtc': status['endedAtUtc'], 'requestSlots': 3,
        'filesSha256': CORE['inventory'](candidate), **FLAGS,
    }
    require(CORE['verify_item'](candidate, queue, CANDIDATE,
                                candidate_receipt) == 3,
            'candidate detail cannot be verified')
    require(verified['verifiedRequestSlots'] + 3 == status['requestsThisRun'],
            'blocked incident total request slots differ')
    require(CORE['inventory'](folder) == inventory_before,
            'blocked incident changed during verification')
    return {
        'schemaVersion': 1, 'kind': 'mca-detail-blocked-run-salvage',
        'runId': RUN_ID, 'blockedStatusSha256': CORE['sha'](status_raw),
        'planSha256': CORE['sha'](plan_raw),
        'runFilesSha256': inventory_before,
        'queueSourceInventorySha256': queue['sourceInventorySha256'],
        'verifiedIds': [*PREFIX, CANDIDATE], 'verifiedRequestSlots': 9,
        'candidateReceipt': candidate_receipt, **FLAGS,
    }


def summary(document: dict) -> dict:
    return {'phase': 'verified_private_detail', 'runId': document['runId'],
            'verifiedIds': document['verifiedIds'],
            'verifiedRequestSlots': document['verifiedRequestSlots'],
            'attestationSha256': CORE['sha'](CORE['canonical'](document)),
            **FLAGS}


def attest(root=ROOT, *, queue_builder=None) -> dict:
    """Write only the new private salvage receipt, exclusively and once."""
    document = build_document(root, queue_builder=queue_builder)
    root = Path(root).resolve()
    target = salvage_path(root)
    CORE['write'](target, document)
    expected_sha = CORE['sha'](CORE['canonical'](document))
    _raw, saved = CORE['read'](target, expected_sha)
    require(saved == document, 'salvage receipt read-back differs')
    verified = verify(root, queue_builder=queue_builder)
    require(verified.get('attestationSha256') == expected_sha
            and verified.get('verifiedIds') == [*PREFIX, CANDIDATE]
            and verified.get('verifiedRequestSlots') == 9,
            'independent salvage verification differs')
    return verified


def verify(root=ROOT, *, queue_builder=None) -> dict:
    """Delegate independent receipt validation to the collector."""
    root = CORE['guard'](root, {'queue_builder': queue_builder})
    queue = CORE['checked_queue'](root, queue_builder)
    return CORE['verify_salvage'](root, RUN_ID, queue)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--check', action='store_true')
    actions.add_argument('--attest', action='store_true')
    actions.add_argument('--verify', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = (attest() if args.attest else verify() if args.verify
                  else summary(build_document()))
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except Exception as error:
        print(json.dumps({'phase': 'blocked',
                          'error': f'{type(error).__name__}: {error}', **FLAGS},
                         ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
