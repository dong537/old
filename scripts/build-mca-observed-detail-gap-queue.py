"""Freeze missing-detail IDs from the current private MCA catalog, offline only.

The catalog is an observed subset, not a complete or publishable national list.
This command never contacts the official website or changes collection state.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
CATALOG = PROJECT / 'data/private/generated/mca-observed-catalog'
MIRROR = PROJECT.parent / 'newdata/mca-private-raw-20261119'
OUTPUT = PROJECT / 'data/private/generated/mca-observed-detail-gap-queue'
ID = re.compile(r'(?:[A-Za-z0-9_-]{7,64}|[0-9]{4,6})\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
OBSERVED_ID = re.compile(r'observed-[0-9a-f]{24}\Z')
QUEUE_ID = re.compile(r'gapqueue-[0-9]{8}-[0-9]{4}\Z')
LANES = ('base', 'province-root-pages', 'area-page-observations',
         'detail-collection', 'newpage-detail-collection',
         'unified-detail-collection')
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def read_file(path):
    require(path.is_file() and not path.is_symlink(), 'missing/unsafe file: ' + str(path))
    return path.read_bytes()


def read_json(path):
    result = json.loads(read_file(path).decode('utf-8'))
    require(type(result) is dict, 'expected JSON object: ' + str(path))
    return result


def relative(value):
    require(type(value) is str and value and '\\' not in value, 'invalid relative path')
    path = PurePosixPath(value)
    require(not path.is_absolute() and path.as_posix() == value
            and '.' not in path.parts and '..' not in path.parts,
            'unsafe relative path: ' + value)
    return path


def source_inventory(mirror, inputs):
    """Verify sealed mirror snapshot SHA receipts and index list objects."""
    inventory = {}
    require(type(inputs) is list and [item.get('lane') for item in inputs] == list(LANES),
            'catalog source lanes differ')
    for item in inputs:
        lane, sha = item['lane'], item.get('sha256')
        require(type(sha) is str and SHA.fullmatch(sha), 'invalid source SHA')
        base = mirror if lane == 'base' else mirror / lane
        require(base.is_dir() and not base.is_symlink(), 'mirror lane missing: ' + lane)
        raw = read_file(base / 'snapshots' / (sha + '.json'))
        require(digest(raw) == sha, 'mirror receipt SHA differs: ' + lane)
        snap = json.loads(raw)
        files = snap.get('files')
        require(snap.get('schemaVersion') == 1 and snap.get('publishable') is False
                and type(files) is list and snap.get('fileCount') == len(files),
                'invalid mirror receipt: ' + lane)
        for entry in files:
            if entry.get('category') not in ('institutionListPage',
                    'sealedRootPageResponse', 'sealedAreaPageResponse'):
                continue
            path = relative(entry.get('sourceRelativePath'))
            file_sha = entry.get('sha256')
            object_path = relative(entry.get('objectRelativePath'))
            require(type(file_sha) is str and SHA.fullmatch(file_sha)
                    and object_path.parts == ('objects', file_sha[:2], file_sha + '.json'),
                    'invalid mirror object identity')
            key = (lane, path.as_posix(), file_sha)
            require(key not in inventory, 'duplicate mirror list object')
            inventory[key] = (base.joinpath(*object_path.parts), entry.get('bytes'))
    return inventory


def verify_list_sources(items, inventory):
    """Bind each queued ID to its source row, not merely a textual name."""
    cache = {}
    for item in items:
        identifier = item['institutionId']
        for observation in item['listObservations']:
            source = observation['source']
            key = (source.get('mirror'), source.get('sourceRelativePath'),
                   source.get('fileSha256'))
            require(key in inventory, 'list source absent from receipt: ' + identifier)
            if key not in cache:
                path, size = inventory[key]
                raw = read_file(path)
                require(digest(raw) == key[2] and len(raw) == size,
                        'list source SHA/size differs: ' + identifier)
                wrapper = json.loads(raw)
                response = wrapper.get('response')
                data = response.get('data') if type(response) is dict else None
                rows = data.get('records') if type(data) is dict else None
                require(wrapper.get('httpStatus') == 200 and type(response) is dict
                        and response.get('code') in (0, '0') and type(rows) is list,
                        'list source unsuccessful: ' + identifier)
                cache[key] = wrapper, rows
            wrapper, rows = cache[key]
            number = source.get('rowNumber')
            require(type(number) is int and 1 <= number <= len(rows),
                    'list row number invalid: ' + identifier)
            row = rows[number - 1]
            require(type(row) is dict and row.get('axbe0001') == identifier
                    and row == observation.get('sourceFields')
                    and source.get('responseSha256') == wrapper.get('responseSha256')
                    and source.get('fetchedAtUtc') == wrapper.get('fetchedAtUtc'),
                    'list row evidence differs: ' + identifier)
    return len(cache)


def materialize(catalog=CATALOG, mirror=MIRROR):
    catalog, mirror = Path(catalog), Path(mirror)
    require(catalog.is_dir() and not catalog.is_symlink(), 'catalog root missing')
    pointer_raw = read_file(catalog / 'current.json')
    pointer = json.loads(pointer_raw)
    snapshot_id = pointer.get('snapshotId')
    require(pointer.get('schemaVersion') == 1 and type(snapshot_id) is str
            and OBSERVED_ID.fullmatch(snapshot_id), 'invalid current catalog pointer')
    folder = catalog / 'snapshots' / snapshot_id
    require(folder.is_dir() and not folder.is_symlink(), 'catalog snapshot missing')
    manifest_raw = read_file(folder / 'manifest.json')
    index_raw = read_file(folder / 'index.json')
    manifest, index = json.loads(manifest_raw), json.loads(index_raw)
    inputs, rows = manifest.get('sourceSnapshots'), index.get('records')
    require(index.get('schemaVersion') == manifest.get('schemaVersion') == 1
            and index.get('snapshotId') == manifest.get('snapshotId') == snapshot_id
            and index.get('publishable') is False
            and all(manifest.get(k) is v for k, v in FLAGS.items())
            and type(rows) is list and manifest.get('recordCount') == len(rows),
            'catalog manifest/index contract differs')
    inventory = source_inventory(mirror, inputs)
    fingerprint = digest(canonical({'transformVersion': 4,
        'sources': [{'lane': item['lane'], 'sha256': item['sha256']} for item in inputs]}))
    require(snapshot_id == 'observed-' + fingerprint[:24],
            'catalog ID differs from source receipt fingerprint')
    seen, missing, list_count, detail_count, detailed = set(), [], 0, 0, 0
    for row in rows:
        require(type(row) is dict, 'invalid index row')
        identifier = row.get('mcaId')
        require(type(identifier) is str and ID.fullmatch(identifier)
                and identifier not in seen, 'invalid/duplicate catalog ID')
        seen.add(identifier)
        relative_path = 'details/' + digest(identifier.encode('utf-8')) + '.json'
        require(row.get('detailPath') == relative_path, 'catalog detail path differs')
        detail = read_json(folder / relative_path)
        lists, details = detail.get('listObservations'), detail.get('detailObservations')
        require(detail.get('mcaId') == identifier and detail.get('publishable') is False
                and type(lists) is list and type(details) is list
                and row.get('listObservationCount') == len(lists)
                and row.get('detailObservationCount') == len(details)
                and row.get('hasDetail') is bool(details),
                'catalog detail/index differs: ' + identifier)
        list_count += len(lists)
        detail_count += len(details)
        detailed += bool(details)
        if not details:
            require(bool(lists), 'missing-detail ID has no list source')
            missing.append({'institutionId': identifier, 'name': row.get('name'),
                            'regionPath': row.get('regionPath'),
                            'listObservations': lists})
    require(manifest.get('listObservationCount') == list_count
            and manifest.get('detailObservationCount') == detail_count
            and manifest.get('withDetailCount') == detailed
            and len(list((folder / 'details').glob('*.json'))) == len(rows),
            'catalog counts/file set differ')
    page_count = verify_list_sources(missing, inventory)
    require(read_file(catalog / 'current.json') == pointer_raw
            and read_file(folder / 'manifest.json') == manifest_raw
            and read_file(folder / 'index.json') == index_raw,
            'catalog changed during offline audit')
    return {'schemaVersion': 1, 'scope': 'private-mca-observed-missing-detail-ids',
            'sourceCatalogSnapshotId': snapshot_id,
            'sourceManifestSha256': digest(manifest_raw),
            'sourceIndexSha256': digest(index_raw),
            'sourceSnapshots': inputs, 'observedIdCount': len(rows),
            'alreadyDetailedIdCount': detailed, 'pendingIdCount': len(missing),
            'verifiedListSourcePageCount': page_count,
            'items': sorted(missing, key=lambda item: item['institutionId']), **FLAGS}


def summary(queue):
    return {key: value for key, value in queue.items()
            if key not in ('items', 'sourceSnapshots')}


def verify_snapshot(snapshot_id, output=OUTPUT):
    require(type(snapshot_id) is str and QUEUE_ID.fullmatch(snapshot_id),
            'invalid queue snapshot ID')
    folder = Path(output) / 'snapshots' / snapshot_id
    require(folder.is_dir() and not folder.is_symlink(), 'queue snapshot missing')
    raw = read_file(folder / 'queue.json')
    receipt, queue = read_json(folder / 'receipt.json'), json.loads(raw)
    items = queue.get('items')
    require(type(items) is list, 'queue items missing')
    ids = [item.get('institutionId') for item in items]
    require(receipt.get('kind') == 'mca-observed-detail-gap-queue-receipt'
            and receipt.get('snapshotId') == snapshot_id
            and receipt.get('queueSha256') == digest(raw)
            and all(receipt.get(key) == queue.get(key)
                    for key in ('sourceCatalogSnapshotId', 'sourceManifestSha256',
                                'sourceIndexSha256'))
            and all(receipt.get(k) is v and queue.get(k) is v
                    for k, v in FLAGS.items())
            and queue.get('pendingIdCount') == len(items)
            and queue.get('observedIdCount') == len(items) + queue.get('alreadyDetailedIdCount')
            and all(type(key) is str and ID.fullmatch(key) for key in ids)
            and ids == sorted(set(ids)), 'queue receipt/count/ID differs')
    return queue


def build_snapshot(snapshot_id, output=OUTPUT, catalog=CATALOG, mirror=MIRROR):
    require(type(snapshot_id) is str and QUEUE_ID.fullmatch(snapshot_id),
            'invalid queue snapshot ID')
    queue = materialize(catalog, mirror)
    output = Path(output)
    require(not output.is_symlink(), 'unsafe queue output root')
    snapshots = output / 'snapshots'
    target = snapshots / snapshot_id
    require(not target.exists(), 'queue snapshot already exists')
    snapshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gapqueue-', dir=snapshots) as temporary:
        folder = Path(temporary)
        queue_raw = canonical(queue)
        (folder / 'queue.json').write_bytes(queue_raw)
        receipt = {'schemaVersion': 1, 'kind': 'mca-observed-detail-gap-queue-receipt',
                   'snapshotId': snapshot_id,
                   'createdAtUtc': datetime.now(timezone.utc).isoformat(),
                   'queueSha256': digest(queue_raw),
                   'sourceCatalogSnapshotId': queue['sourceCatalogSnapshotId'],
                   'sourceManifestSha256': queue['sourceManifestSha256'],
                   'sourceIndexSha256': queue['sourceIndexSha256'], **FLAGS}
        (folder / 'receipt.json').write_bytes(canonical(receipt))
        require(not target.exists(), 'queue snapshot already exists')
        os.rename(folder, target)
    verified = verify_snapshot(snapshot_id, output)
    return {'phase': 'saved', 'snapshotPath': str(target), **summary(verified)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--build', action='store_true')
    action.add_argument('--verify-snapshot')
    parser.add_argument('--snapshot-id')
    args = parser.parse_args(argv)
    try:
        if args.check:
            require(args.snapshot_id is None, '--snapshot-id requires --build')
            result = {'phase': 'ready', **summary(materialize())}
        elif args.build:
            result = build_snapshot(args.snapshot_id)
        else:
            require(args.snapshot_id is None, '--snapshot-id requires --build')
            result = {'phase': 'verified', **summary(verify_snapshot(args.verify_snapshot))}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({'phase': 'blocked', 'error': str(error), **FLAGS},
                         ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
