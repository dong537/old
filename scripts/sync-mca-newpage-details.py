"""Offline SHA-addressed mirror of sealed new-area-page MCA detail runs."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path, PurePosixPath
import re
import runpy


PROJECT = Path(__file__).resolve().parents[1]
BASE = runpy.run_path(str(PROJECT / 'scripts/sync-mca-newdata.py'))
DEFAULT_SOURCE = BASE['DEFAULT_SOURCE']
DEFAULT_TARGET = BASE['DEFAULT_TARGET']
load_latest = BASE['load_latest']

SCOPE = 'private-sealed-mca-new-area-page-detail-bytes-no-publish-claim'
FLAGS = ('nationalComplete', 'snapshotVerified', 'publishable')
SAFE_ID = re.compile(r'[A-Za-z0-9-]{1,40}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')


def run_root(source: Path) -> Path:
    return source.parent / 'mca-newpage-detail-collection' / 'runs'


def source_path(runs: Path, relative: str) -> Path:
    if not isinstance(relative, str):
        raise ValueError('new-page detail path invalid')
    parts = PurePosixPath(relative).parts
    if (len(parts) < 2 or SAFE_ID.fullmatch(parts[0]) is None or
            any(part in ('.', '..') or ':' in part or chr(92) in part
                for part in parts) or
            PurePosixPath(relative).as_posix() != relative or
            PurePosixPath(relative).suffix != '.json'):
        raise ValueError('new-page detail path invalid')
    if len(parts) == 2:
        if parts[1] not in ('plan.json', 'status.json', 'receipt.json'):
            raise ValueError('new-page run metadata path invalid')
    elif (len(parts) < 4 or parts[1] != 'items' or
          SAFE_ID.fullmatch(parts[2]) is None):
        raise ValueError('new-page item path invalid')
    path = runs.joinpath(*parts)
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError('new-page detail source symlink rejected')
    return path


def category(relative: str) -> str:
    parts = PurePosixPath(relative).parts
    if len(parts) == 2:
        return 'sealedNewPageDetailRun' + parts[1].split('.')[0].title()
    if parts[-1] == 'receipt.json':
        return 'sealedNewPageDetailItemReceipt'
    return 'sealedNewPageDetailItemEvidence'


def sealed_state(source: Path, verifier):
    """Reject every unsealed run and reread its full receipt inventory."""
    runs = run_root(source)
    if not runs.is_dir() or runs.is_symlink():
        raise ValueError('new-page detail runs missing or unsafe')
    selected = []
    seen_items = set()
    for folder in sorted(runs.iterdir(), key=lambda path: path.name):
        if (not folder.is_dir() or folder.is_symlink() or
                SAFE_ID.fullmatch(folder.name) is None):
            raise ValueError('unsafe new-page detail run folder')
        checked = verifier(source, folder.name)
        identifiers = checked.get('completedIds')
        if (checked.get('runId') != folder.name or
                checked.get('verified') is not True or
                checked.get('runCommitted') is not True or
                checked.get('phase') not in ('finished', 'waiting_capacity') or
                checked.get('error') is not None or
                any(checked.get(key) is not False for key in FLAGS) or
                not isinstance(identifiers, list) or
                len(identifiers) != len(set(identifiers)) or
                any(not isinstance(value, str) or SAFE_ID.fullmatch(value) is None
                    for value in identifiers)):
            raise RuntimeError('new-page detail run is not sealed and committed')
        if seen_items.intersection(identifiers):
            raise RuntimeError('duplicate new-page detail across sealed runs')
        seen_items.update(identifiers)
        status_raw = BASE['stable_read'](folder / 'status.json')
        status = json.loads(status_raw)
        if status.get('completedIds') != identifiers or status.get('phase') != checked['phase']:
            raise RuntimeError('new-page detail status changed')
        receipt_raw = BASE['stable_read'](folder / 'receipt.json')
        receipt = json.loads(receipt_raw)
        hashes = receipt.get('filesSha256')
        if (receipt.get('kind') != 'mca-newpage-detail-run-receipt' or
                receipt.get('runId') != folder.name or
                not isinstance(hashes, dict) or not hashes):
            raise RuntimeError('new-page detail run receipt invalid')
        expected = set(hashes) | {'receipt.json'}
        actual = {path.relative_to(folder).as_posix()
                  for path in folder.rglob('*.json')}
        if actual != expected:
            raise RuntimeError('new-page detail run inventory differs')
        if {path.name for path in (folder / 'items').iterdir()} != set(identifiers):
            raise RuntimeError('new-page detail item set differs')
        for relative, expected_sha in hashes.items():
            if not isinstance(expected_sha, str) or SHA.fullmatch(expected_sha) is None:
                raise RuntimeError('new-page detail receipt SHA invalid')
            path = source_path(runs, folder.name + '/' + relative)
            if BASE['digest'](BASE['stable_read'](path)) != expected_sha:
                raise RuntimeError('new-page detail receipt SHA differs')
        selected.append((folder.name, checked['phase'], tuple(identifiers),
                         BASE['digest'](status_raw), BASE['digest'](receipt_raw),
                         tuple(sorted(expected))))
    if not selected or not any(row[2] for row in selected):
        raise ValueError('no sealed new-page details to mirror')
    return selected


def rows_for(source: Path, sidecar: Path, selected):
    runs = run_root(source)
    rows, added = [], 0
    for run_id, _phase, _ids, _status_sha, _receipt_sha, paths in selected:
        for relative in paths:
            source_relative = run_id + '/' + relative
            raw = BASE['stable_read'](source_path(runs, source_relative))
            expected = BASE['digest'](raw)
            blob = Path('objects') / expected[:2] / (expected + '.json')
            added += BASE['put_immutable'](sidecar / blob, raw)
            rows.append({'sourceRelativePath': source_relative,
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(raw),
                         'category': category(source_relative)})
    return sorted(rows, key=lambda row: row['sourceRelativePath']), added


def verify_rows(source: Path, sidecar: Path, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('new-page detail snapshot rows invalid')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('new-page detail snapshot row invalid')
        relative, expected = row.get('sourceRelativePath'), row.get('sha256')
        if (relative in seen or not isinstance(expected, str) or
                SHA.fullmatch(expected) is None or
                type(row.get('bytes')) is not int or row['bytes'] < 0):
            raise ValueError('new-page detail snapshot identity invalid')
        seen.add(relative)
        original = source_path(run_root(source), relative)
        blob = Path('objects') / expected[:2] / (expected + '.json')
        if (row.get('objectRelativePath') != blob.as_posix() or
                row.get('category') != category(relative)):
            raise ValueError('new-page detail snapshot object path invalid')
        raw = BASE['stable_read'](original)
        copy = BASE['stable_read'](sidecar / blob)
        if len(raw) != row['bytes'] or BASE['digest'](raw) != expected or copy != raw:
            raise RuntimeError('new-page detail source or object SHA differs')


def sync_newpage_details(source: Path, target: Path, *, verifier=None):
    """Mirror only committed, independently verified new-page detail runs."""
    if source.is_symlink() or target.is_symlink():
        raise ValueError('new-page detail source or target symlink rejected')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('new-page detail source and mirror must be separate')
    runs = run_root(source)
    if runs == target or runs in target.parents or target in runs.parents:
        raise ValueError('new-page detail runs and mirror must be separate')
    if verifier is not None and source == DEFAULT_SOURCE.resolve():
        raise ValueError('production new-page verifier cannot be replaced')
    if verifier is None:
        collector = runpy.run_path(str(PROJECT / 'scripts/run-mca-newpage-detail-collection.py'))
        verifier = collector['verify_run']
    selected = sealed_state(source, verifier)
    sidecar = target / 'newpage-detail-collection'
    if sidecar.is_symlink():
        raise ValueError('new-page detail sidecar symlink rejected')
    sidecar.mkdir(parents=True, exist_ok=True)
    prior = load_latest(sidecar)
    if prior and (prior.get('sourceRoot') != str(source) or prior.get('scope') != SCOPE):
        raise ValueError('new-page detail sidecar belongs to another source')
    rows, added = rows_for(source, sidecar, selected)
    if selected != sealed_state(source, verifier):
        raise RuntimeError('sealed new-page detail set changed during sync')
    verify_rows(source, sidecar, rows)
    committed = sum(len(row[2]) for row in selected)
    if (prior and prior.get('files') == rows and
            prior.get('sealedRuns') == len(selected) and
            prior.get('committedItems') == committed):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'sealedRuns': len(selected), 'committedItems': committed,
                'fileCount': len(rows), 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': SCOPE,
                'sourceRoot': str(source),
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'sealedRuns': len(selected),
                'committedItems': committed, 'fileCount': len(rows),
                'files': rows}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = BASE['digest'](payload)
    BASE['put_immutable'](sidecar / 'snapshots' / f'{snapshot_sha}.json', payload)
    BASE['replace_pointer'](sidecar, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'sealedRuns': len(selected), 'committedItems': committed,
            'fileCount': len(rows), 'newObjects': added}


def verify_newpage_details(source: Path, target: Path, *, verifier=None):
    if source.is_symlink() or target.is_symlink():
        raise ValueError('new-page detail source or target symlink rejected')
    source, sidecar = source.resolve(), target.resolve() / 'newpage-detail-collection'
    if verifier is not None and source == DEFAULT_SOURCE.resolve():
        raise ValueError('production new-page verifier cannot be replaced')
    if verifier is None:
        collector = runpy.run_path(str(PROJECT / 'scripts/run-mca-newpage-detail-collection.py'))
        verifier = collector['verify_run']
    snapshot = load_latest(sidecar)
    if (snapshot is None or snapshot.get('sourceRoot') != str(source) or
            snapshot.get('scope') != SCOPE or
            any(snapshot.get(key) is not False for key in FLAGS) or
            type(snapshot.get('sealedRuns')) is not int or
            type(snapshot.get('committedItems')) is not int or
            type(snapshot.get('fileCount')) is not int or
            snapshot['fileCount'] != len(snapshot.get('files', []))):
        raise ValueError('new-page detail sidecar snapshot invalid')
    selected = sealed_state(source, verifier)
    paths = {run_id + '/' + relative
             for run_id, _phase, _ids, _status, _receipt, relatives in selected
             for relative in relatives}
    if (snapshot['sealedRuns'] != len(selected) or
            snapshot['committedItems'] != sum(len(row[2]) for row in selected) or
            paths != {row['sourceRelativePath'] for row in snapshot['files']}):
        raise RuntimeError('new-page detail snapshot is stale or sealed source differs')
    verify_rows(source, sidecar, snapshot['files'])
    return {'snapshotSha256': snapshot['snapshotSha256'],
            'sealedRuns': snapshot['sealedRuns'],
            'committedItems': snapshot['committedItems'],
            'fileCount': snapshot['fileCount'], 'verified': True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--sync', action='store_true')
    action.add_argument('--verify', action='store_true')
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--target', type=Path, default=DEFAULT_TARGET)
    args = parser.parse_args(argv)
    report = (sync_newpage_details(args.source, args.target)
              if args.sync else verify_newpage_details(args.source, args.target))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
