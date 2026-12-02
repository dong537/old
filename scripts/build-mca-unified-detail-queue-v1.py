"""Merge three sealed MCA list-source queues into one private detail-ID snapshot.

No HTTP client is used. Business-field validation and public projection are deferred.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import runpy
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(
    str(PROJECT / 'scripts/build-mca-root-detail-queue-v1.py'),
    run_name='mca_unified_queue_sources')
ROOT = BASE['ROOT']
DETAIL = BASE['DETAIL']
NEWPAGE = BASE['NEWPAGE']
ID = BASE['ID']
ROOT_ID = re.compile(r'rootqueue-[0-9]{8}-[0-9]{4}\Z')
SNAPSHOT_ID = re.compile(r'unifiedqueue-[0-9]{8}-[0-9]{4}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
SNAPSHOTS_REL = Path('national-unified-detail-queue-v1/snapshots')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}
LANES = ('legacy-first-page', 'new-area-page', 'province-root')


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def guard(root, input_loader=None):
    root = Path(root)
    require(not root.is_symlink(), 'unified queue root symlink rejected')
    root = root.resolve()
    if root == ROOT:
        require(input_loader is None,
                'production unified queue input injection rejected')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and input_loader is not None,
                'temporary unified queue requires an explicit input loader')
    return root


def load_inputs(root, root_snapshot_id):
    """Reuse existing offline source and dual-endpoint receipt auditors."""
    require(type(root_snapshot_id) is str
            and ROOT_ID.fullmatch(root_snapshot_id),
            'invalid root detail snapshot ID')
    legacy = DETAIL['checked_queue'](root)
    preview = NEWPAGE['AREA']['handoff_preview'](root)
    new = NEWPAGE['candidate_queue'](preview)
    old_done = DETAIL['inspect'](root, legacy)
    adopted = DETAIL['verified_adoptions'](
        root, preview['legacyQueue'], with_runs=True)
    new_done = NEWPAGE['inspect'](
        root, new, NEWPAGE['observed_sources'](preview), adopted)
    root_queue = BASE['verify_snapshot'](root, root_snapshot_id)
    receipt_path = (Path(root) / BASE['SNAPSHOTS_REL']
                    / root_snapshot_id / 'receipt.json')
    require(receipt_path.is_file() and not receipt_path.is_symlink(),
            'root detail snapshot receipt missing')
    receipt_raw = receipt_path.read_bytes()
    return legacy, new, root_queue, old_done | new_done, digest(receipt_raw)


def build_document(legacy, new, root_queue, completed, root_receipt_sha,
                   root_snapshot_id):
    """Keep original IDs and each lane's sourcePage schema intact."""
    require(type(root_snapshot_id) is str
            and ROOT_ID.fullmatch(root_snapshot_id)
            and type(root_receipt_sha) is str
            and SHA.fullmatch(root_receipt_sha)
            and type(completed) is set
            and all(ID['is_supported_id'](item) for item in completed),
            'unified queue identity or root receipt invalid')
    queues = (legacy, new, root_queue)
    require(all(type(queue) is dict
                and all(queue.get(flag) is False for flag in FLAGS)
                and type(queue.get('items')) is list
                for queue in queues),
            'unified queue source shape or publication flags differ')
    seed = legacy.get('sourceSeedSha256')
    require(type(seed) is str and SHA.fullmatch(seed)
            and new.get('sourceSeedSha256') == seed
            and root_queue.get('sourceSeedSha256') == seed
            and all(type(queue.get('sourceInventorySha256')) is str
                    and SHA.fullmatch(queue['sourceInventorySha256'])
                    for queue in (legacy, new))
            and legacy.get('uniqueIdCount') == len(legacy['items'])
            and new.get('uniqueIdCount') == len(new['items'])
            and root_queue.get('pendingIdCount') == len(root_queue['items']),
            'unified queue source seed, inventory or counts differ')
    by_lane = {}
    for lane, queue in zip(LANES, queues):
        entries = {}
        for item in queue['items']:
            require(type(item) is dict
                    and ID['is_supported_id'](item.get('institutionId'))
                    and type(item.get('sourcePages')) is list
                    and item['sourcePages']
                    and all(type(page) is dict for page in item['sourcePages']),
                    'unified queue source item invalid')
            identifier = item['institutionId']
            require(identifier not in entries,
                    'duplicate ID within one unified queue lane')
            entries[identifier] = copy.deepcopy(item['sourcePages'])
        by_lane[lane] = entries
    require(not (set(by_lane[LANES[0]]) & set(by_lane[LANES[1]])),
            'new area queue overlaps legacy source contract')
    pending = {lane: set(entries) - completed
               for lane, entries in by_lane.items()}
    all_pending = set().union(*pending.values())
    extra = sum(map(len, pending.values())) - len(all_pending)
    items = []
    for identifier in sorted(all_pending):
        families = [{'lane': lane,
                     'sourcePages': by_lane[lane][identifier]}
                    for lane in LANES if identifier in pending[lane]]
        items.append({'institutionId': identifier,
                      'sourceFamilies': families})
    return {
        'schemaVersion': 1,
        'scope': 'sealed-three-lane-observed-detail-ids-only',
        'sourceSeedSha256': seed,
        'rootSnapshotId': root_snapshot_id,
        'rootSnapshotReceiptSha256': root_receipt_sha,
        'legacySourceInventorySha256': legacy['sourceInventorySha256'],
        'newAreaSourceInventorySha256': new['sourceInventorySha256'],
        'completedIdSetSha256': digest(canonical(sorted(completed))),
        'completedIdCount': len(completed),
        'sourceLaneCandidateCounts': {lane: len(by_lane[lane])
                                      for lane in LANES},
        'sourceLanePendingCounts': {lane: len(pending[lane])
                                    for lane in LANES},
        'pendingIdCount': len(items),
        'duplicateCandidateItemsAvoided': extra,
        'mandatoryPostRequestsAvoided': extra * 2,
        'potentialThreeSlotRequestsAvoided': extra * 3,
        'items': items, **FLAGS,
    }


def materialize(root, root_snapshot_id, input_loader=None):
    root = guard(root, input_loader)
    require(type(root_snapshot_id) is str
            and ROOT_ID.fullmatch(root_snapshot_id),
            'invalid root detail snapshot ID')
    values = (input_loader or load_inputs)(root, root_snapshot_id)
    require(type(values) in (tuple, list) and len(values) == 5,
            'unified input loader result invalid')
    return build_document(*values, root_snapshot_id)


def summary(document):
    return {key: value for key, value in document.items() if key != 'items'}


def check(root=ROOT, root_snapshot_id=None, *, input_loader=None):
    return {'phase': 'ready', **summary(materialize(root, root_snapshot_id,
                                                    input_loader))}


def verify_snapshot(root=ROOT, snapshot_id=None):
    root = Path(root)
    require(not root.is_symlink(), 'unified verification root symlink rejected')
    root = root.resolve()
    require(type(snapshot_id) is str and SNAPSHOT_ID.fullmatch(snapshot_id),
            'invalid unified snapshot ID')
    folder = root / SNAPSHOTS_REL / snapshot_id
    queue_path, receipt_path = folder / 'queue.json', folder / 'receipt.json'
    require(folder.is_dir() and not folder.is_symlink()
            and queue_path.is_file() and not queue_path.is_symlink()
            and receipt_path.is_file() and not receipt_path.is_symlink(),
            'unified snapshot files missing or symlinked')
    require({item.name for item in folder.iterdir()}
            == {'queue.json', 'receipt.json'},
            'unified snapshot file inventory differs')
    queue_raw = queue_path.read_bytes()
    receipt_raw = receipt_path.read_bytes()
    queue, receipt = json.loads(queue_raw), json.loads(receipt_raw)
    require(type(queue) is dict and type(receipt) is dict
            and receipt.get('kind') == 'mca-unified-detail-queue-receipt'
            and receipt.get('snapshotId') == snapshot_id
            and receipt.get('queueSha256') == digest(queue_raw)
            and receipt.get('rootSnapshotId')
                == queue.get('rootSnapshotId')
            and all(queue.get(flag) is False
                    and receipt.get(flag) is False for flag in FLAGS)
            and type(queue.get('items')) is list
            and queue.get('pendingIdCount') == len(queue['items'])
            and len({item['institutionId'] for item in queue['items']})
                == len(queue['items']),
            'unified snapshot receipt or count differs')
    return queue


def build_snapshot(root=ROOT, root_snapshot_id=None, snapshot_id=None, *,
                   input_loader=None):
    root = guard(root, input_loader)
    require(type(snapshot_id) is str and SNAPSHOT_ID.fullmatch(snapshot_id),
            'invalid unified snapshot ID')
    folder = root / SNAPSHOTS_REL / snapshot_id
    if folder.exists():
        raise FileExistsError('unified snapshot already exists')
    document = materialize(root, root_snapshot_id, input_loader)
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir(exist_ok=False)
    queue_raw = canonical(document)
    with (folder / 'queue.json').open('xb') as stream:
        stream.write(queue_raw)
    receipt = {'schemaVersion': 1,
               'kind': 'mca-unified-detail-queue-receipt',
               'snapshotId': snapshot_id,
               'rootSnapshotId': root_snapshot_id,
               'createdAtUtc': datetime.now(timezone.utc).isoformat(),
               'queueSha256': digest(queue_raw), **FLAGS}
    with (folder / 'receipt.json').open('xb') as stream:
        stream.write(canonical(receipt))
    verified = verify_snapshot(root, snapshot_id)
    return {'phase': 'saved', 'snapshotPath': str(folder),
            **summary(verified)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--check', action='store_true')
    actions.add_argument('--build', action='store_true')
    actions.add_argument('--verify-snapshot', action='store_true')
    parser.add_argument('--root-snapshot-id')
    parser.add_argument('--snapshot-id')
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.snapshot_id is None,
                    'check does not accept output snapshot ID')
            result = check(ROOT, args.root_snapshot_id)
        elif args.build:
            result = build_snapshot(ROOT, args.root_snapshot_id,
                                    args.snapshot_id)
        else:
            require(args.root_snapshot_id is None,
                    'verify does not accept input root snapshot ID')
            result = {'phase': 'verified',
                      **summary(verify_snapshot(ROOT, args.snapshot_id))}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True),
              flush=True)
        return 0
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'phase': 'blocked', 'errorType': type(error).__name__,
                          **FLAGS}, ensure_ascii=False, sort_keys=True),
              flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

