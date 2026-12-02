"""Losslessly mirror saved private MCA JSON and site scripts into newdata.

This script makes no network requests. Source files are never changed. Raw
bytes are stored by SHA-256 so a changed source path creates a new version,
while prior bytes and prior inventory snapshots remain available.
"""

from __future__ import annotations

import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import tempfile
import time


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT / 'data/private/mca-institutions-2026-11-18'
DEFAULT_TARGET = Path('C:/Users/Lenovo/Desktop/search/newdata/mca-private-raw-20261119')
SUFFIXES = {'.json', '.js'}
DETAIL_ENDPOINTS = ('orgBaseDetail', 'yangLaoOrgDetail')
DETAIL_SCOPE = 'private-committed-mca-detail-item-bytes-no-publish-claim'
AREA_SCOPE = 'private-sealed-mca-area-page-observation-bytes-no-publish-claim'
AREA_RUNS_REL = Path('national-area-page-observations-v1/runs')
ROOT_SCOPE = 'private-sealed-mca-province-root-page-bytes-no-publish-claim'
ROOT_RUNS_REL = Path('national-root-page-raw-v1/runs')
# Only blocked runs with an independently attested recovery are mirrorable.
# Keep this set aligned with RECOVERY_SPECS in run-mca-province-root-raw-v1.py.
ROOT_RECOVERY_IDS = frozenset({
    'rootraw-20261120-0001',
    'rootraw-20261120-0010',
})
UNIFIED_SCOPE = 'private-committed-mca-unified-detail-item-bytes-no-publish-claim'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def category(relative: Path) -> str:
    parts = relative.parts
    if 'detail-checkpoints' in parts:
        return 'detailEndpointCheckpoint'
    if 'details' in parts:
        return 'institutionDetailPair'
    if 'pages' in parts:
        return 'institutionListPage'
    if 'responses' in parts:
        return 'areaTreeResponse'
    if 'sources' in parts:
        return 'detailSourceBinding'
    if relative.suffix.lower() == '.js':
        return 'officialSiteScript'
    if relative.name == 'manifest.json' or 'run-manifests' in parts:
        return 'sourceManifest'
    if relative.name.endswith('.status.json'):
        return 'collectorStatus'
    if relative.name == 'queue.json' or 'seeds' in relative.name:
        return 'sourceQueueOrSeeds'
    return 'otherPrivateMetadata'


def inventory(root: Path) -> list[Path]:
    """Include every saved JSON and official JS; reject symlink traversal."""
    if not root.is_dir() or root.is_symlink():
        raise ValueError('MCA source root missing or unsafe')
    selected = []
    for path in root.rglob('*'):
        if path.is_symlink():
            raise ValueError('MCA source contains a symlink')
        if path.is_file() and path.suffix.lower() in SUFFIXES:
            selected.append(path.relative_to(root))
    return sorted(selected, key=lambda item: item.as_posix())


def stable_read(path: Path) -> bytes:
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    if (before.st_size != len(data) or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns):
        raise RuntimeError('MCA source changed during one file read; retry later')
    return data


def raw_evidence(wrapper) -> tuple[int, int, int]:
    """Count verified, missing and invalid original HTTP bodies; retain all."""
    if not isinstance(wrapper, dict):
        return 0, 0, 1
    encoded = wrapper.get('rawBodyBase64')
    if encoded is None:
        return 0, 1, 0
    try:
        raw = base64.b64decode(encoded, validate=True)
        valid = (digest(raw) == wrapper.get('responseSha256')
                 and json.loads(raw) == wrapper.get('response'))
    except (TypeError, ValueError, UnicodeDecodeError):
        valid = False
    return (1, 0, 0) if valid else (0, 0, 1)


def evidence_for(item, kind: str) -> dict:
    if kind in ('institutionListPage', 'detailEndpointCheckpoint',
                'areaTreeResponse'):
        verified, missing, invalid = raw_evidence(item)
        return {'endpointCount': 1, 'rawBodiesVerified': verified,
                'rawBodiesMissing': missing, 'rawBodiesInvalid': invalid}
    if kind == 'institutionDetailPair':
        endpoints = item.get('endpoints') if isinstance(item, dict) else None
        if not isinstance(endpoints, dict):
            return {'endpointCount': 0, 'rawBodiesVerified': 0,
                    'rawBodiesMissing': 0, 'rawBodiesInvalid': 2}
        counts = [raw_evidence(endpoints[name]) for name in DETAIL_ENDPOINTS
                  if name in endpoints]
        return {'endpointCount': len(counts),
                'rawBodiesVerified': sum(value[0] for value in counts),
                'rawBodiesMissing': sum(value[1] for value in counts),
                'rawBodiesInvalid': sum(value[2] for value in counts)
                                     + len(DETAIL_ENDPOINTS) - len(counts)}
    return {'endpointCount': 0, 'rawBodiesVerified': 0,
            'rawBodiesMissing': 0, 'rawBodiesInvalid': 0}


def put_immutable(path: Path, data: bytes) -> bool:
    """Install only absent objects via an atomic hardlink; never overwrite."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if stable_read(path) != data:
            raise RuntimeError('existing newdata object hash collision or corruption')
        return False
    descriptor, temporary_name = tempfile.mkstemp(prefix='.mca-', dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            if stable_read(path) != data:
                raise RuntimeError('newdata object changed during sync')
            return False
        return True
    finally:
        temporary.unlink(missing_ok=True)


def load_latest(target: Path):
    pointer = target / 'latest.json'
    if not pointer.exists():
        return None
    value = json.loads(stable_read(pointer))
    if (not isinstance(value, dict) or value.get('schemaVersion') != 1
            or not isinstance(value.get('snapshotSha256'), str)):
        raise ValueError('newdata latest pointer invalid')
    expected = value['snapshotSha256']
    if len(expected) != 64 or any(character not in '0123456789abcdef'
                                  for character in expected):
        raise ValueError('newdata snapshot SHA invalid')
    snapshot_raw = stable_read(target / 'snapshots' / f'{expected}.json')
    if digest(snapshot_raw) != expected:
        raise ValueError('newdata snapshot corrupted')
    snapshot = json.loads(snapshot_raw)
    if (not isinstance(snapshot, dict) or snapshot.get('schemaVersion') != 1
            or snapshot.get('sourceRoot') is None):
        raise ValueError('newdata snapshot invalid')
    return {**snapshot, 'snapshotSha256': expected}


def replace_pointer(target: Path, sha: str) -> None:
    payload = (json.dumps({'schemaVersion': 1, 'snapshotSha256': sha},
                          sort_keys=True) + '\n').encode('utf-8')
    descriptor, temporary_name = tempfile.mkstemp(prefix='.latest-', dir=target)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target / 'latest.json')
    finally:
        temporary.unlink(missing_ok=True)


def sync(source: Path, target: Path):
    if source.is_symlink():
        raise ValueError('MCA source root missing or unsafe')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('MCA source and newdata target must be separate')
    paths = inventory(source)
    if not paths:
        raise ValueError('MCA source has no saved JSON/JS evidence')
    target.mkdir(parents=True, exist_ok=True)
    prior = load_latest(target)
    if prior is not None and prior['sourceRoot'] != str(source):
        raise ValueError('newdata target belongs to a different source root')
    prior_by_path = {entry['sourceRelativePath']: entry['sha256']
                     for entry in prior['files']} if prior else {}
    rows = []
    counts = Counter()
    added_objects = 0
    changed_paths = 0
    for relative in paths:
        path = source / relative
        data = stable_read(path)
        kind = category(relative)
        item = (json.loads(data.decode('utf-8-sig'))
                if relative.suffix.lower() == '.json' else None)
        sha = digest(data)
        blob_relative = Path('objects') / sha[:2] / (sha + relative.suffix.lower())
        added_objects += put_immutable(target / blob_relative, data)
        name = relative.as_posix()
        changed_paths += name in prior_by_path and prior_by_path[name] != sha
        row = {'sourceRelativePath': name,
               'objectRelativePath': blob_relative.as_posix(),
               'category': kind, 'sha256': sha, 'bytes': len(data),
               **evidence_for(item, kind)}
        if isinstance(item, dict) and isinstance(item.get('fetchedAtUtc'), str):
            row['fetchedAtUtc'] = item['fetchedAtUtc']
        rows.append(row)
        counts[kind] += 1
    # Never publish a partial inventory if the collector adds/removes a path.
    # Already installed immutable objects remain valid and can be reused later.
    stable_inventory = paths == inventory(source)
    if not stable_inventory:
        raise RuntimeError('MCA source inventory changed during sync; retry later')
    previous_file_rows = prior.get('files') if prior else None
    if prior and previous_file_rows == rows and prior.get('sourceInventoryStable') and stable_inventory:
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'fileCount': len(rows), 'countsByCategory': dict(sorted(counts.items())),
                'newObjects': 0, 'changedSourcePaths': 0,
                'sourceInventoryStable': True}
    timestamp = datetime.now(timezone.utc).isoformat()
    snapshot = {
        'schemaVersion': 1, 'scope': 'private-saved-mca-bytes-no-dedup-or-publish-claim',
        'sourceRoot': str(source), 'capturedAtUtc': timestamp,
        'sourceInventoryStable': stable_inventory,
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False, 'fileCount': len(rows),
        'countsByCategory': dict(sorted(counts.items())),
        'rawBodyCounts': {
            key: sum(row[key] for row in rows) for key in
            ('endpointCount', 'rawBodiesVerified', 'rawBodiesMissing',
             'rawBodiesInvalid')},
        'newObjects': added_objects, 'changedSourcePaths': changed_paths,
        'files': rows,
    }
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = digest(payload)
    put_immutable(target / 'snapshots' / f'{snapshot_sha}.json', payload)
    replace_pointer(target, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'fileCount': len(rows), 'countsByCategory': snapshot['countsByCategory'],
            'rawBodyCounts': snapshot['rawBodyCounts'],
            'newObjects': added_objects, 'changedSourcePaths': changed_paths,
            'sourceInventoryStable': stable_inventory}


def detail_path(root: Path, relative: str) -> Path:
    """Confine a receipt path to a JSON file below its item folder."""
    if not isinstance(relative, str):
        raise ValueError('invalid detail receipt path')
    posix = PurePosixPath(relative)
    if (posix.is_absolute() or not posix.parts or
            any(part in ('.', '..') or ':' in part or '\\' in part
                for part in posix.parts) or
            posix.as_posix() != relative or posix.suffix != '.json' or
            relative == 'receipt.json'):
        raise ValueError('invalid detail receipt path')
    path = root.joinpath(*posix.parts)
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError('detail source contains a symlink')
    return path


def committed_state(source: Path, verifier, salvage_verifier=None):
    runs = source.parent / 'mca-detail-collection' / 'runs'
    if not runs.is_dir() or runs.is_symlink():
        raise ValueError('MCA detail runs missing or unsafe')
    selected = []
    excluded = 0
    for folder in sorted(runs.iterdir(), key=lambda path: path.name):
        if (folder.is_symlink() or not folder.is_dir() or
                re.fullmatch(r'[A-Za-z0-9-]{1,40}', folder.name) is None):
            raise ValueError('unsafe MCA detail run folder')
        checked = verifier(source, folder.name)
        identifiers = checked.get('completedIds')
        if (checked.get('runId') != folder.name or
                not isinstance(identifiers, list) or
                any(not isinstance(value, str) or not value for value in identifiers) or
                len(set(identifiers)) != len(identifiers)):
            raise RuntimeError('verified MCA detail run differs')
        items = folder / 'items'
        if not items.is_dir() or items.is_symlink():
            raise ValueError('MCA detail items missing or unsafe')
        actual = list(items.iterdir())
        if any(path.is_symlink() or not path.is_dir() for path in actual):
            raise ValueError('unsafe MCA detail item folder')
        salvage_id = None
        attestation_sha = None
        proof_path = runs.parent / 'salvages' / (folder.name + '.json')
        if proof_path.is_symlink():
            raise ValueError('MCA salvage proof symlink rejected')
        if proof_path.exists():
            if salvage_verifier is None:
                raise RuntimeError('MCA salvage proof requires verification')
            result = salvage_verifier(source, folder.name)
            verified = result.get('verifiedIds')
            attestation_sha = result.get('attestationSha256')
            if (result.get('phase') != 'salvaged' or
                    result.get('runId') != folder.name or
                    checked.get('phase') != 'blocked' or
                    not isinstance(verified, list) or
                    verified[:len(identifiers)] != identifiers or
                    len(verified) != len(identifiers) + 1 or
                    re.fullmatch(r'[0-9a-f]{64}', attestation_sha or '') is None):
                raise RuntimeError('MCA salvage verification differs')
            salvage_id = verified[-1]
            if salvage_id in identifiers or salvage_id not in {p.name for p in actual}:
                raise RuntimeError('MCA salvage item identity differs')
        included = set(identifiers) | ({salvage_id} if salvage_id else set())
        excluded += len(set(path.name for path in actual) - included)
        selected.append((folder.name, checked.get('phase'), tuple(identifiers),
                         salvage_id, attestation_sha))
    return selected, excluded


def detail_rows(source: Path, selected, sidecar: Path, *, runs_override=None):
    runs = runs_override or source.parent / 'mca-detail-collection' / 'runs'
    rows = []
    added = 0
    for run_id, _phase, identifiers, salvage_id, attestation_sha in selected:
        for identifier in identifiers:
            if not re.fullmatch(r'[A-Za-z0-9-]{1,40}', identifier):
                raise ValueError('unsafe MCA detail item ID')
            folder = runs / run_id / 'items' / identifier
            if not folder.is_dir() or folder.is_symlink():
                raise RuntimeError('verified item folder missing or unsafe')
            receipt_path = folder / 'receipt.json'
            if receipt_path.is_symlink():
                raise ValueError('detail receipt symlink rejected')
            receipt_raw = stable_read(receipt_path)
            receipt = json.loads(receipt_raw)
            hashes = receipt.get('filesSha256')
            if (receipt.get('kind') != 'mca-detail-item-receipt' or
                    receipt.get('institutionId') != identifier or
                    not isinstance(hashes, dict) or not hashes):
                raise RuntimeError('detail receipt contract differs')
            for relative, expected in sorted(hashes.items()):
                if (not isinstance(expected, str) or
                        re.fullmatch(r'[0-9a-f]{64}', expected) is None):
                    raise RuntimeError('detail receipt SHA invalid')
                path = detail_path(folder, relative)
                raw = stable_read(path)
                if digest(raw) != expected:
                    raise RuntimeError('detail receipt SHA differs from source')
                source_relative = path.relative_to(runs).as_posix()
                blob = Path('objects') / expected[:2] / (expected + '.json')
                added += put_immutable(sidecar / blob, raw)
                rows.append({'sourceRelativePath': source_relative,
                             'objectRelativePath': blob.as_posix(),
                             'sha256': expected, 'bytes': len(raw),
                             'category': 'committedDetailItemEvidence'})
            expected = digest(receipt_raw)
            source_relative = receipt_path.relative_to(runs).as_posix()
            blob = Path('objects') / expected[:2] / (expected + '.json')
            added += put_immutable(sidecar / blob, receipt_raw)
            rows.append({'sourceRelativePath': source_relative,
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(receipt_raw),
                         'category': 'committedDetailItemReceipt'})
        if salvage_id is None:
            continue
        if re.fullmatch(r'[A-Za-z0-9-]{1,40}', salvage_id) is None:
            raise ValueError('unsafe MCA salvage item ID')
        proof_path = runs.parent / 'salvages' / (run_id + '.json')
        if proof_path.is_symlink():
            raise ValueError('MCA salvage proof symlink rejected')
        proof_raw = stable_read(proof_path)
        if digest(proof_raw) != attestation_sha:
            raise RuntimeError('MCA salvage proof SHA differs')
        proof = json.loads(proof_raw)
        candidate = proof.get('candidateReceipt')
        hashes = candidate.get('filesSha256') if isinstance(candidate, dict) else None
        if (proof.get('kind') != 'mca-detail-blocked-run-salvage' or
                proof.get('runId') != run_id or
                candidate.get('institutionId') != salvage_id or
                not isinstance(hashes, dict) or not hashes):
            raise RuntimeError('MCA salvage candidate receipt differs')
        folder = runs / run_id / 'items' / salvage_id
        if not folder.is_dir() or folder.is_symlink() or (folder / 'receipt.json').exists():
            raise RuntimeError('MCA salvaged item must remain uncommitted')
        for relative, expected in sorted(hashes.items()):
            if (not isinstance(expected, str) or
                    re.fullmatch(r'[0-9a-f]{64}', expected) is None):
                raise RuntimeError('MCA salvage candidate SHA invalid')
            path = detail_path(folder, relative)
            raw = stable_read(path)
            if digest(raw) != expected:
                raise RuntimeError('MCA salvage source SHA differs')
            source_relative = path.relative_to(runs).as_posix()
            blob = Path('salvaged/objects') / expected[:2] / (expected + '.json')
            added += put_immutable(sidecar / blob, raw)
            rows.append({'sourceRelativePath': source_relative,
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(raw),
                         'category': 'salvagedDetailItemEvidence'})
        blob = Path('salvaged/attestations') / (attestation_sha + '.json')
        added += put_immutable(sidecar / blob, proof_raw)
        rows.append({'sourceRelativePath': 'salvages/' + run_id + '.json',
                     'objectRelativePath': blob.as_posix(),
                     'sha256': attestation_sha, 'bytes': len(proof_raw),
                     'category': 'salvageAttestation'})
    return sorted(rows, key=lambda row: row['sourceRelativePath']), added


def verify_detail_rows(source: Path, sidecar: Path, rows, *, runs_override=None):
    runs = runs_override or source.parent / 'mca-detail-collection' / 'runs'
    for row in rows:
        expected = row['sha256']
        if re.fullmatch(r'[0-9a-f]{64}', expected) is None:
            raise RuntimeError('detail snapshot SHA invalid')
        relative = row['sourceRelativePath']
        kind = row['category']
        if kind == 'salvageAttestation':
            parts = PurePosixPath(relative).parts
            if (len(parts) != 2 or parts[0] != 'salvages' or
                    re.fullmatch(r'[A-Za-z0-9-]{1,40}\.json', parts[1]) is None):
                raise ValueError('detail salvage proof path invalid')
            source_path = detail_path(runs.parent, relative)
            blob = Path('salvaged/attestations') / (expected + '.json')
        else:
            parts = PurePosixPath(relative).parts
            if (len(parts) < 4 or parts[1] != 'items' or
                    re.fullmatch(r'[A-Za-z0-9-]{1,40}', parts[0]) is None or
                    re.fullmatch(r'[A-Za-z0-9-]{1,40}', parts[2]) is None):
                raise ValueError('detail snapshot path invalid')
            source_path = detail_path(runs, relative)
            if kind == 'salvagedDetailItemEvidence':
                blob = Path('salvaged/objects') / expected[:2] / (expected + '.json')
            elif kind in ('committedDetailItemEvidence', 'committedDetailItemReceipt'):
                blob = Path('objects') / expected[:2] / (expected + '.json')
            else:
                raise ValueError('detail snapshot category invalid')
        if row['objectRelativePath'] != blob.as_posix():
            raise ValueError('detail object path invalid')
        raw = stable_read(source_path)
        object_raw = stable_read(sidecar / blob)
        if (len(raw) != row['bytes'] or digest(raw) != expected or
                object_raw != raw):
            raise RuntimeError('detail source or object SHA differs')


def sync_committed_details(source: Path, target: Path, *, verifier=None,
                           salvage_verifier=None):
    """Mirror individually sealed items, including from an incomplete run."""
    if source.is_symlink():
        raise ValueError('MCA source root missing or unsafe')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('MCA source and newdata target must be separate')
    runs = source.parent / 'mca-detail-collection' / 'runs'
    if runs == target or runs in target.parents or target in runs.parents:
        raise ValueError('MCA detail runs and newdata target must be separate')
    if (verifier is not None or salvage_verifier is not None) and source == DEFAULT_SOURCE.resolve():
        raise ValueError('production MCA source cannot replace verifier')
    if verifier is None:
        core = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'))
        verifier = core['verify_run']
        queue = core['checked_queue'](source)
        salvage_verifier = lambda root, run_id: core['verify_salvage'](root, run_id, queue)
    selected, excluded = committed_state(source, verifier, salvage_verifier)
    if not selected or not any(identifiers or salvage_id
                               for _, _, identifiers, salvage_id, _ in selected):
        raise ValueError('no committed MCA detail items to mirror')
    sidecar = target / 'detail-collection'
    sidecar.mkdir(parents=True, exist_ok=True)
    prior = load_latest(sidecar)
    if prior and (prior['sourceRoot'] != str(source) or prior.get('scope') != DETAIL_SCOPE):
        raise ValueError('MCA detail sidecar belongs to another source')
    rows, added = detail_rows(source, selected, sidecar)
    if (selected, excluded) != committed_state(source, verifier, salvage_verifier):
        raise RuntimeError('MCA detail committed set changed during sync')
    verify_detail_rows(source, sidecar, rows)
    count = sum(len(identifiers) for _, _, identifiers, _, _ in selected)
    salvages = [{'runId': run_id, 'attestationSha256': attestation_sha}
                for run_id, _, _, salvage_id, attestation_sha in selected
                if salvage_id is not None]
    if (prior and prior['files'] == rows and prior['committedItems'] == count
            and prior.get('salvages', []) == salvages):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'committedItems': count, 'salvagedItems': len(salvages),
                'fileCount': len(rows),
                'excludedUncommittedItems': excluded, 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': DETAIL_SCOPE,
                'sourceRoot': str(source),
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'committedItems': count,
                'salvagedItems': len(salvages), 'salvages': salvages,
                'excludedUncommittedItems': excluded,
                'fileCount': len(rows), 'files': rows}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = digest(payload)
    put_immutable(sidecar / 'snapshots' / f'{snapshot_sha}.json', payload)
    replace_pointer(sidecar, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'committedItems': count, 'salvagedItems': len(salvages),
            'fileCount': len(rows),
            'excludedUncommittedItems': excluded, 'newObjects': added}


def verify_committed_details(source: Path, target: Path, *, salvage_verifier=None):
    if source.is_symlink():
        raise ValueError('MCA source root missing or unsafe')
    source, sidecar = source.resolve(), target.resolve() / 'detail-collection'
    if salvage_verifier is not None and source == DEFAULT_SOURCE.resolve():
        raise ValueError('production MCA source cannot replace salvage verifier')
    snapshot = load_latest(sidecar)
    if (snapshot is None or snapshot['sourceRoot'] != str(source) or
            snapshot.get('scope') != DETAIL_SCOPE or
            snapshot['fileCount'] != len(snapshot['files'])):
        raise ValueError('MCA detail sidecar snapshot invalid')
    salvages = snapshot.get('salvages', [])
    if (not isinstance(salvages, list) or
            snapshot.get('salvagedItems', 0) != len(salvages) or
            len({item['runId'] for item in salvages}) != len(salvages)):
        raise ValueError('MCA detail salvage inventory invalid')
    proof_rows = {row['sourceRelativePath']: row['sha256']
                  for row in snapshot['files']
                  if row['category'] == 'salvageAttestation'}
    if proof_rows != {'salvages/' + item['runId'] + '.json': item['attestationSha256']
                      for item in salvages}:
        raise ValueError('MCA detail salvage proof inventory invalid')
    verify_detail_rows(source, sidecar, snapshot['files'])
    if salvages and salvage_verifier is None:
        core = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'))
        queue = core['checked_queue'](source)
        salvage_verifier = lambda root, run_id: core['verify_salvage'](root, run_id, queue)
    for item in salvages:
        checked = salvage_verifier(source, item['runId'])
        if (checked.get('phase') != 'salvaged' or
                checked.get('attestationSha256') != item['attestationSha256']):
            raise RuntimeError('MCA salvage attestation SHA differs')
    return {'snapshotSha256': snapshot['snapshotSha256'],
            'committedItems': snapshot['committedItems'],
            'salvagedItems': len(salvages),
            'fileCount': snapshot['fileCount'], 'verified': True}


def area_source_path(runs: Path, relative: str) -> Path:
    """Resolve a sealed run JSON path without escaping the observation root."""
    if not isinstance(relative, str):
        raise ValueError('invalid area-page source path')
    parts = PurePosixPath(relative).parts
    if (len(parts) < 2 or re.fullmatch(r'[A-Za-z0-9-]{1,40}', parts[0]) is None
            or any(part in ('.', '..') or ':' in part or '\\' in part
                   for part in parts) or PurePosixPath(relative).as_posix() != relative
            or PurePosixPath(relative).suffix != '.json'):
        raise ValueError('invalid area-page source path')
    if len(parts) == 2:
        if parts[1] not in ('plan.json', 'status.json', 'receipt.json'):
            raise ValueError('invalid area-page metadata path')
    elif (len(parts) != 4 or parts[1] != 'pages' or
          re.fullmatch(r'area-[0-9]{12}', parts[2]) is None or
          re.fullmatch(r'[0-9]{5}\.json', parts[3]) is None):
        raise ValueError('invalid area-page response path')
    path = runs.joinpath(*parts)
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError('area-page source contains a symlink')
    return path


def area_category(relative: str) -> str:
    if relative.startswith('national-area-first-pages-20261119/'):
        return 'attestedLegacyFirstPageRecapture'
    parts = PurePosixPath(relative).parts
    return ('sealedAreaPageResponse' if len(parts) == 4 else
            'sealedAreaPage' + parts[1].split('.')[0].title())


def area_mirror_source_path(source: Path, relative: str) -> Path:
    """Resolve either a sealed run file or a pinned legacy recapture."""
    if (isinstance(relative, str) and
            relative.startswith('national-area-first-pages-20261119/')):
        if re.fullmatch(
                r'national-area-first-pages-20261119/area-[0-9]{12}/pages/00001\.json',
                relative) is None:
            raise ValueError('invalid attested legacy recapture path')
        path = source.joinpath(*PurePosixPath(relative).parts)
        if any(parent.is_symlink() for parent in (path, *path.parents)):
            raise ValueError('attested legacy recapture contains a symlink')
        return path
    return area_source_path(source / AREA_RUNS_REL, relative)


def area_sealed_state(source: Path, checker):
    """Check every run through the list collector before selecting its bytes."""
    report = checker(source)
    if (not isinstance(report, dict) or
            any(report.get(key) is not False for key in
                ('nationalComplete', 'snapshotVerified', 'publishable')) or
            report.get('phase') != 'ready'):
        raise RuntimeError('area-page collector verification differs')
    runs = source / AREA_RUNS_REL
    if not runs.is_dir() or runs.is_symlink():
        raise ValueError('no sealed area-page runs to mirror')
    selected = []
    for folder in sorted(runs.iterdir(), key=lambda path: path.name):
        if (not folder.is_dir() or folder.is_symlink() or
                re.fullmatch(r'[A-Za-z0-9-]{1,40}', folder.name) is None):
            raise ValueError('unsafe area-page run folder')
        status_raw = stable_read(folder / 'status.json')
        status = json.loads(status_raw)
        if (status.get('phase') not in ('finished', 'yielded') or
                status.get('error') is not None or
                not isinstance(status.get('completedPages'), list)):
            raise RuntimeError('unsealed area-page run cannot be mirrored')
        completed = status['completedPages']
        expected = {'plan.json', 'status.json', 'receipt.json'}
        for key in completed:
            if (not isinstance(key, str) or
                    re.fullmatch(r'[0-9]{12}:[1-9][0-9]{0,3}', key) is None):
                raise RuntimeError('area-page completion key invalid')
            code, page = key.split(':')
            expected.add(f'pages/area-{code}/{int(page):05d}.json')
        actual = {path.relative_to(folder).as_posix()
                  for path in folder.rglob('*.json')}
        if actual != expected:
            raise RuntimeError('sealed area-page file inventory differs')
        receipt_raw = stable_read(folder / 'receipt.json')
        selected.append((folder.name, status['phase'], tuple(completed),
                         digest(status_raw), digest(receipt_raw),
                         tuple(sorted(expected))))
    if not selected:
        raise ValueError('no sealed area-page runs to mirror')
    overlaps = report.get('attestedOverlaps')
    if (not isinstance(overlaps, list) or
            len({item.get('areaCode') for item in overlaps
                 if isinstance(item, dict)}) != len(overlaps)):
        raise RuntimeError('attested area-page overlap report invalid')
    for item in overlaps:
        if (not isinstance(item, dict) or item.get('pageNumber') != 1 or
                item.get('isolatedRunId') not in {row[0] for row in selected} or
                not isinstance(item.get('areaCode'), str) or
                re.fullmatch(r'[0-9]{12}', item['areaCode']) is None or
                item.get('legacyPagePath') !=
                    (f'national-area-first-pages-20261119/'
                     f'area-{item["areaCode"]}/pages/00001.json') or
                item.get('isolatedPagePath') !=
                    (f'national-area-page-observations-v1/runs/'
                     f'{item["isolatedRunId"]}/pages/'
                     f'area-{item["areaCode"]}/00001.json') or
                not isinstance(item.get('legacyFileSha256'), str) or
                not isinstance(item.get('isolatedFileSha256'), str)):
            raise RuntimeError('attested area-page overlap source invalid')
    return selected, overlaps


def area_rows(source: Path, sidecar: Path, selected, overlaps=()):
    runs = source / AREA_RUNS_REL
    rows, added = [], 0
    for run_id, _phase, _completed, _status_sha, _receipt_sha, paths in selected:
        for relative in paths:
            source_relative = run_id + '/' + relative
            raw = stable_read(area_source_path(runs, source_relative))
            expected = digest(raw)
            blob = Path('objects') / expected[:2] / (expected + '.json')
            added += put_immutable(sidecar / blob, raw)
            rows.append({'sourceRelativePath': source_relative,
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(raw),
                         'category': area_category(source_relative)})
    for item in overlaps:
        relative = item['legacyPagePath']
        raw = stable_read(area_mirror_source_path(source, relative))
        expected = digest(raw)
        if expected != item['legacyFileSha256']:
            raise RuntimeError('attested legacy recapture SHA differs')
        isolated_relative = item['isolatedPagePath'].split(
            'national-area-page-observations-v1/runs/', 1)[1]
        isolated = area_source_path(source / AREA_RUNS_REL, isolated_relative)
        if digest(stable_read(isolated)) != item['isolatedFileSha256']:
            raise RuntimeError('attested isolated overlap SHA differs')
        blob = Path('objects') / expected[:2] / (expected + '.json')
        added += put_immutable(sidecar / blob, raw)
        rows.append({'sourceRelativePath': relative,
                     'objectRelativePath': blob.as_posix(),
                     'sha256': expected, 'bytes': len(raw),
                     'category': area_category(relative)})
    return sorted(rows, key=lambda row: row['sourceRelativePath']), added


def verify_area_rows(source: Path, sidecar: Path, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('area-page snapshot rows invalid')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('area-page snapshot row invalid')
        relative, expected = row.get('sourceRelativePath'), row.get('sha256')
        if (relative in seen or not isinstance(expected, str) or
                re.fullmatch(r'[0-9a-f]{64}', expected) is None or
                type(row.get('bytes')) is not int or row['bytes'] < 0):
            raise ValueError('area-page snapshot hash or path invalid')
        seen.add(relative)
        path = area_mirror_source_path(source, relative)
        blob = Path('objects') / expected[:2] / (expected + '.json')
        if (row.get('objectRelativePath') != blob.as_posix() or
                row.get('category') != area_category(relative)):
            raise ValueError('area-page snapshot object or category invalid')
        raw = stable_read(path)
        copied = stable_read(sidecar / blob)
        if (len(raw) != row['bytes'] or digest(raw) != expected or
                copied != raw):
            raise RuntimeError('area-page source or object SHA differs')


def sync_area_page_observations(source: Path, target: Path, *, checker=None):
    """Mirror only fully verified, sealed list-page runs to a sidecar."""
    if source.is_symlink() or target.is_symlink():
        raise ValueError('area-page source or target symlink rejected')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('area-page source and newdata target must be separate')
    if checker is not None and source == DEFAULT_SOURCE.resolve():
        raise ValueError('production area-page checker cannot be replaced')
    if checker is None:
        area = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'))
        checker = area['check']
    selected, overlaps = area_sealed_state(source, checker)
    sidecar = target / 'area-page-observations'
    if sidecar.is_symlink():
        raise ValueError('area-page sidecar symlink rejected')
    sidecar.mkdir(parents=True, exist_ok=True)
    prior = load_latest(sidecar)
    if prior and (prior['sourceRoot'] != str(source) or
                  prior.get('scope') != AREA_SCOPE):
        raise ValueError('area-page sidecar belongs to another source')
    rows, added = area_rows(source, sidecar, selected, overlaps)
    if (selected, overlaps) != area_sealed_state(source, checker):
        raise RuntimeError('sealed area-page set changed during sync')
    verify_area_rows(source, sidecar, rows)
    pages = sum(len(item[2]) for item in selected)
    recaptures = len(overlaps)
    if (prior and prior.get('files') == rows and
            prior.get('sealedRuns') == len(selected) and
            prior.get('observedPages') == pages and
            prior.get('attestedLegacyRecaptures', 0) == recaptures):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'sealedRuns': len(selected), 'observedPages': pages,
                'attestedLegacyRecaptures': recaptures,
                'fileCount': len(rows), 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': AREA_SCOPE,
                'sourceRoot': str(source),
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'sealedRuns': len(selected),
                'observedPages': pages,
                'attestedLegacyRecaptures': recaptures,
                'fileCount': len(rows), 'files': rows}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = digest(payload)
    put_immutable(sidecar / 'snapshots' / f'{snapshot_sha}.json', payload)
    replace_pointer(sidecar, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'sealedRuns': len(selected), 'observedPages': pages,
            'attestedLegacyRecaptures': recaptures,
            'fileCount': len(rows), 'newObjects': added}


def verify_area_page_observations(source: Path, target: Path):
    if source.is_symlink() or target.is_symlink():
        raise ValueError('area-page source or target symlink rejected')
    source, sidecar = source.resolve(), target.resolve() / 'area-page-observations'
    snapshot = load_latest(sidecar)
    if (snapshot is None or snapshot.get('sourceRoot') != str(source) or
            snapshot.get('scope') != AREA_SCOPE or
            any(snapshot.get(key) is not False for key in
                ('nationalComplete', 'snapshotVerified', 'publishable')) or
            type(snapshot.get('fileCount')) is not int or
            snapshot['fileCount'] != len(snapshot.get('files', [])) or
            type(snapshot.get('sealedRuns')) is not int or
            type(snapshot.get('observedPages')) is not int or
            type(snapshot.get('attestedLegacyRecaptures', 0)) is not int or
            snapshot.get('attestedLegacyRecaptures', 0) != sum(
                row.get('category') == 'attestedLegacyFirstPageRecapture'
                for row in snapshot['files'])):
        raise ValueError('area-page sidecar snapshot invalid')
    verify_area_rows(source, sidecar, snapshot['files'])
    return {'snapshotSha256': snapshot['snapshotSha256'],
            'sealedRuns': snapshot['sealedRuns'],
            'observedPages': snapshot['observedPages'],
            'attestedLegacyRecaptures': snapshot.get('attestedLegacyRecaptures', 0),
            'fileCount': snapshot['fileCount'], 'verified': True}


def root_source_path(source: Path, relative: str) -> Path:
    """Resolve one root-page run or recovery JSON without following symlinks."""
    parts = PurePosixPath(relative).parts if isinstance(relative, str) else ()
    if (len(parts) < 4 or parts[0] != 'national-root-page-raw-v1'
            or parts[1] not in ('runs', 'recoveries')
            or re.fullmatch(r'rootraw-[0-9]{8}-[0-9]{4}', parts[2]) is None):
        raise ValueError('invalid province root source path')
    if parts[1] == 'recoveries':
        if parts[3:] != ('receipt.json',):
            raise ValueError('invalid province root recovery path')
    elif len(parts) == 4:
        if parts[3] not in ('plan.json', 'status.json', 'receipt.json'):
            raise ValueError('invalid province root run metadata path')
    elif (len(parts) != 6 or parts[3] != 'pages'
          or re.fullmatch(r'area-[0-9]{12}', parts[4]) is None
          or re.fullmatch(r'[0-9]{5}\.json', parts[5]) is None):
        raise ValueError('invalid province root page path')
    return detail_path(source, relative)


def root_category(relative: str) -> str:
    parts = PurePosixPath(relative).parts
    if parts[1] == 'recoveries':
        return 'recoveredRootRunAttestation'
    if parts[3] == 'pages':
        return 'sealedRootPageResponse'
    return 'sealedRootRunMetadata'


def root_sealed_state(source: Path):
    """Select only whole root runs backed by a normal or recovery receipt."""
    runs = source / ROOT_RUNS_REL
    if not runs.is_dir() or runs.is_symlink():
        raise ValueError('province root runs missing or unsafe')
    selected, excluded = [], 0
    for folder in sorted(runs.iterdir(), key=lambda path: path.name):
        if (not folder.is_dir() or folder.is_symlink()
                or re.fullmatch(r'rootraw-[0-9]{8}-[0-9]{4}', folder.name)
                   is None):
            raise ValueError('unsafe province root run folder')
        status = json.loads(stable_read(folder / 'status.json'))
        if status.get('runId') != folder.name:
            raise RuntimeError('province root run identity differs')
        recovery = (source / 'national-root-page-raw-v1/recoveries' /
                    folder.name / 'receipt.json')
        phase = status.get('phase')
        if (phase == 'blocked' and recovery.is_file()
                and folder.name not in ROOT_RECOVERY_IDS):
            raise RuntimeError('province root recovery run is not approved')
        if phase not in ('finished', 'yielded') and not (
                phase == 'blocked' and recovery.is_file()):
            excluded += 1
            continue
        recovered = phase == 'blocked'
        receipt_path = recovery if recovered else folder / 'receipt.json'
        if receipt_path.is_symlink():
            raise ValueError('province root receipt symlink rejected')
        receipt = json.loads(stable_read(receipt_path))
        kind = ('mca-province-root-runtime-probe-recovery-receipt'
                if recovered else 'mca-province-root-raw-run-receipt')
        completed = status.get('completedPages')
        hashes = receipt.get('filesSha256')
        if (receipt.get('kind') != kind
                or receipt.get('runId') != folder.name
                or not isinstance(completed, list) or not completed
                or len(set(completed)) != len(completed)
                or (recovered and receipt.get('completedPages') != completed)
                or (not recovered and status.get('errorType') is not None)
                or not isinstance(hashes, dict)):
            raise RuntimeError('province root receipt contract differs')
        paths = {'plan.json', 'status.json'}
        for key in completed:
            if (not isinstance(key, str)
                    or re.fullmatch(r'[0-9]{12}:[1-9][0-9]{0,3}', key)
                       is None):
                raise RuntimeError('province root page key invalid')
            code, number = key.split(':')
            paths.add(f'pages/area-{code}/{int(number):05d}.json')
        if set(hashes) != paths:
            raise RuntimeError('province root receipt inventory differs')
        actual = set()
        for path in folder.rglob('*'):
            if path.is_symlink():
                raise ValueError('province root run contains a symlink')
            if path.is_file():
                actual.add(path.relative_to(folder).as_posix())
        if actual != paths | (set() if recovered else {'receipt.json'}):
            raise RuntimeError('province root run files differ from receipt')
        for relative, expected in hashes.items():
            if (not isinstance(expected, str)
                    or re.fullmatch(r'[0-9a-f]{64}', expected) is None):
                raise RuntimeError('province root receipt SHA invalid')
            path = root_source_path(
                source, f'national-root-page-raw-v1/runs/{folder.name}/{relative}')
            if digest(stable_read(path)) != expected:
                raise RuntimeError('province root receipt SHA differs')
        receipt_relative = receipt_path.relative_to(source).as_posix()
        selected.append((folder.name, tuple(sorted(paths)), receipt_relative,
                         len(completed), recovered))
    if not selected:
        raise ValueError('no sealed province root runs to mirror')
    return selected, excluded


def root_rows(source: Path, sidecar: Path, selected):
    rows, added = [], 0
    for run_id, paths, receipt_relative, _count, _recovered in selected:
        relatives = [f'national-root-page-raw-v1/runs/{run_id}/{name}'
                     for name in paths] + [receipt_relative]
        for relative in relatives:
            raw = stable_read(root_source_path(source, relative))
            expected = digest(raw)
            blob = Path('objects') / expected[:2] / (expected + '.json')
            added += put_immutable(sidecar / blob, raw)
            rows.append({'sourceRelativePath': relative,
                         'objectRelativePath': blob.as_posix(),
                         'sha256': expected, 'bytes': len(raw),
                         'category': root_category(relative)})
    return sorted(rows, key=lambda row: row['sourceRelativePath']), added


def verify_root_rows(source: Path, sidecar: Path, rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('province root snapshot rows invalid')
    seen = set()
    for row in rows:
        relative, expected = row['sourceRelativePath'], row['sha256']
        if (relative in seen or not isinstance(expected, str)
                or re.fullmatch(r'[0-9a-f]{64}', expected) is None
                or type(row.get('bytes')) is not int or row['bytes'] < 0):
            raise ValueError('province root snapshot row invalid')
        seen.add(relative)
        blob = Path('objects') / expected[:2] / (expected + '.json')
        if (row['objectRelativePath'] != blob.as_posix()
                or row['category'] != root_category(relative)):
            raise ValueError('province root snapshot object or category invalid')
        raw = stable_read(root_source_path(source, relative))
        if (len(raw) != row['bytes'] or digest(raw) != expected
                or stable_read(sidecar / blob) != raw):
            raise RuntimeError('province root source or object SHA differs')


def sync_province_root_pages(source: Path, target: Path):
    """Mirror sealed root list pages; omit an active run until it seals."""
    if source.is_symlink() or target.is_symlink():
        raise ValueError('province root source or target symlink rejected')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('province root source and target must be separate')
    selected, excluded = root_sealed_state(source)
    sidecar = target / 'province-root-pages'
    if sidecar.is_symlink():
        raise ValueError('province root sidecar symlink rejected')
    sidecar.mkdir(parents=True, exist_ok=True)
    prior = load_latest(sidecar)
    if prior and (prior['sourceRoot'] != str(source)
                  or prior.get('scope') != ROOT_SCOPE):
        raise ValueError('province root sidecar belongs to another source')
    rows, added = root_rows(source, sidecar, selected)
    if (selected, excluded) != root_sealed_state(source):
        raise RuntimeError('province root sealed set changed during sync')
    verify_root_rows(source, sidecar, rows)
    pages = sum(item[3] for item in selected)
    recovered = sum(item[4] for item in selected)
    if (prior and prior.get('files') == rows
            and prior.get('sealedRuns') == len(selected)
            and prior.get('observedPages') == pages
            and prior.get('recoveredRuns') == recovered):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'sealedRuns': len(selected), 'observedPages': pages,
                'recoveredRuns': recovered, 'excludedUnsealedRuns': excluded,
                'fileCount': len(rows), 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': ROOT_SCOPE,
                'sourceRoot': str(source),
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'sealedRuns': len(selected),
                'observedPages': pages, 'recoveredRuns': recovered,
                'excludedUnsealedRuns': excluded,
                'fileCount': len(rows), 'files': rows}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = digest(payload)
    put_immutable(sidecar / 'snapshots' / f'{snapshot_sha}.json', payload)
    replace_pointer(sidecar, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'sealedRuns': len(selected), 'observedPages': pages,
            'recoveredRuns': recovered, 'excludedUnsealedRuns': excluded,
            'fileCount': len(rows), 'newObjects': added}


def verify_province_root_pages(source: Path, target: Path):
    source, sidecar = source.resolve(), target.resolve() / 'province-root-pages'
    snapshot = load_latest(sidecar)
    if (snapshot is None or snapshot.get('sourceRoot') != str(source)
            or snapshot.get('scope') != ROOT_SCOPE
            or snapshot.get('fileCount') != len(snapshot.get('files', []))
            or snapshot.get('observedPages') != sum(
                row.get('category') == 'sealedRootPageResponse'
                for row in snapshot['files'])):
        raise ValueError('province root sidecar snapshot invalid')
    verify_root_rows(source, sidecar, snapshot['files'])
    return {'snapshotSha256': snapshot['snapshotSha256'],
            'sealedRuns': snapshot['sealedRuns'],
            'observedPages': snapshot['observedPages'],
            'recoveredRuns': snapshot['recoveredRuns'],
            'fileCount': snapshot['fileCount'], 'verified': True}


def unified_committed_state(source: Path):
    """Select completed item IDs even while their enclosing batch runs."""
    runs = source.parent / 'mca-unified-detail-raw-v1/runs'
    if not runs.is_dir() or runs.is_symlink():
        raise ValueError('unified detail runs missing or unsafe')
    selected, excluded = [], 0
    for folder in sorted(runs.iterdir(), key=lambda path: path.name):
        if (not folder.is_dir() or folder.is_symlink()
                or re.fullmatch(r'unifieddetail-[0-9]{8}-[0-9]{4}', folder.name)
                   is None):
            raise ValueError('unsafe unified detail run folder')
        plan = json.loads(stable_read(folder / 'plan.json'))
        status = json.loads(stable_read(folder / 'status.json'))
        planned = plan.get('selectedItems')
        completed = status.get('completedIds')
        phase = status.get('phase')
        if (plan.get('runId') != folder.name
                or status.get('runId') != folder.name
                or not isinstance(planned, list) or not planned
                or not isinstance(completed, list)
                or phase not in ('running', 'finished', 'waiting_capacity',
                                 'blocked') or
                any(not isinstance(item, dict)
                    or not isinstance(item.get('institutionId'), str)
                    for item in planned)):
            raise RuntimeError('unified detail run plan or status differs')
        planned_ids = [item['institutionId'] for item in planned]
        if (len(set(planned_ids)) != len(planned_ids)
                or completed != planned_ids[:len(completed)]):
            raise RuntimeError('unified detail completed IDs differ from plan')
        items = folder / 'items'
        if not items.is_dir() or items.is_symlink():
            raise ValueError('unified detail item folder missing or unsafe')
        actual_items = list(items.iterdir())
        if any(not path.is_dir() or path.is_symlink()
               for path in actual_items):
            raise ValueError('unsafe unified detail item folder')
        if not set(completed) <= {path.name for path in actual_items}:
            raise RuntimeError('completed unified detail item folder missing')
        for identifier in completed:
            item = items / identifier
            receipt_path = item / 'receipt.json'
            if receipt_path.is_symlink() or not receipt_path.is_file():
                raise RuntimeError('completed unified detail item receipt missing')
            receipt = json.loads(stable_read(receipt_path))
            hashes = receipt.get('filesSha256')
            if (receipt.get('kind') != 'mca-detail-item-receipt'
                    or receipt.get('institutionId') != identifier
                    or not isinstance(hashes, dict) or not hashes):
                raise RuntimeError('completed unified detail receipt differs')
            required = {'source.json', 'ledger-before.json',
                        'ledger-after.json', f'details/{identifier}.json',
                        f'detail-checkpoints/{identifier}/orgBaseDetail.json',
                        f'detail-checkpoints/{identifier}/yangLaoOrgDetail.json'}
            if not required <= set(hashes):
                raise RuntimeError('unified detail receipt lacks both endpoints')
            actual = set()
            for path in item.rglob('*'):
                if path.is_symlink():
                    raise ValueError('unified detail item contains a symlink')
                if path.is_file():
                    actual.add(path.relative_to(item).as_posix())
            if actual != set(hashes) | {'receipt.json'}:
                raise RuntimeError('unified detail item inventory differs')
        if phase in ('finished', 'waiting_capacity'):
            receipt_path = folder / 'receipt.json'
            if receipt_path.is_symlink() or not receipt_path.is_file():
                raise RuntimeError('sealed unified detail run receipt missing')
            receipt = json.loads(stable_read(receipt_path))
            if (receipt.get('kind') != 'mca-unified-detail-raw-run-receipt'
                    or receipt.get('runId') != folder.name):
                raise RuntimeError('sealed unified detail run receipt differs')
        excluded += len(set(path.name for path in actual_items) - set(completed))
        selected.append((folder.name, phase, tuple(completed), None, None))
    return selected, excluded


def sync_unified_details(source: Path, target: Path):
    """Mirror only item-receipted unified details, without field cleaning."""
    if source.is_symlink() or target.is_symlink():
        raise ValueError('unified detail source or target symlink rejected')
    source, target = source.resolve(), target.resolve()
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('unified detail source and target must be separate')
    runs = source.parent / 'mca-unified-detail-raw-v1/runs'
    if runs == target or runs in target.parents or target in runs.parents:
        raise ValueError('unified detail runs and target must be separate')
    selected, excluded = unified_committed_state(source)
    count = sum(len(item[2]) for item in selected)
    if not count:
        raise ValueError('no committed unified detail items to mirror')
    sidecar = target / 'unified-detail-collection'
    if sidecar.is_symlink():
        raise ValueError('unified detail sidecar symlink rejected')
    sidecar.mkdir(parents=True, exist_ok=True)
    prior = load_latest(sidecar)
    if prior and (prior['sourceRoot'] != str(source)
                  or prior.get('scope') != UNIFIED_SCOPE):
        raise ValueError('unified detail sidecar belongs to another source')
    rows, added = detail_rows(source, selected, sidecar,
                              runs_override=runs)
    # A newly committed item may arrive while copying. Keep copied objects but
    # do not publish a pointer to a mixed inventory; the next sync can retry.
    if (selected, excluded) != unified_committed_state(source):
        raise RuntimeError('unified detail committed set changed during sync')
    verify_detail_rows(source, sidecar, rows, runs_override=runs)
    if (prior and prior.get('files') == rows
            and prior.get('committedItems') == count):
        return {'unchanged': True, 'snapshotSha256': prior['snapshotSha256'],
                'committedItems': count,
                'excludedUncommittedItems': excluded,
                'fileCount': len(rows), 'newObjects': 0}
    snapshot = {'schemaVersion': 1, 'scope': UNIFIED_SCOPE,
                'sourceRoot': str(source),
                'capturedAtUtc': datetime.now(timezone.utc).isoformat(),
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False, 'committedItems': count,
                'excludedUncommittedItems': excluded,
                'fileCount': len(rows), 'files': rows}
    payload = (json.dumps(snapshot, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':')) + '\n').encode('utf-8')
    snapshot_sha = digest(payload)
    put_immutable(sidecar / 'snapshots' / f'{snapshot_sha}.json', payload)
    replace_pointer(sidecar, snapshot_sha)
    return {'unchanged': False, 'snapshotSha256': snapshot_sha,
            'committedItems': count,
            'excludedUncommittedItems': excluded,
            'fileCount': len(rows), 'newObjects': added}


def verify_unified_details(source: Path, target: Path):
    source, sidecar = source.resolve(), target.resolve() / 'unified-detail-collection'
    snapshot = load_latest(sidecar)
    if (snapshot is None or snapshot.get('sourceRoot') != str(source)
            or snapshot.get('scope') != UNIFIED_SCOPE
            or snapshot.get('fileCount') != len(snapshot.get('files', []))
            or snapshot.get('committedItems') != sum(
                row.get('category') == 'committedDetailItemReceipt'
                for row in snapshot['files'])):
        raise ValueError('unified detail sidecar snapshot invalid')
    verify_detail_rows(source, sidecar, snapshot['files'],
                       runs_override=source.parent /
                           'mca-unified-detail-raw-v1/runs')
    return {'snapshotSha256': snapshot['snapshotSha256'],
            'committedItems': snapshot['committedItems'],
            'fileCount': snapshot['fileCount'], 'verified': True}


def watch_national_raw(source: Path, target: Path, *, interval_seconds=600,
                       max_cycles=9999, sleeper=None):
    """Low-frequency local mirror; never requests the government website."""
    if (type(interval_seconds) is not int or not 60 <= interval_seconds <= 3600
            or type(max_cycles) is not int or not 1 <= max_cycles <= 9999):
        raise ValueError('national raw sync watch limits invalid')
    source, target = source.resolve(), target.resolve()
    stop = target / 'mca-national-raw-sync.stop'
    sleeper = sleeper or time.sleep
    last = None
    for cycle in range(1, max_cycles + 1):
        if stop.exists():
            return {'phase': 'stopped', 'completedCycles': cycle - 1,
                    'lastCycle': last}
        reports = {}
        for name, syncer, race in (
                ('provinceRootPages', sync_province_root_pages,
                 'province root sealed set changed during sync'),
                ('unifiedDetails', sync_unified_details,
                 'unified detail committed set changed during sync')):
            try:
                reports[name] = syncer(source, target)
            except RuntimeError as error:
                if str(error) != race:
                    raise
                # The source advanced while this read-only copy ran. No new
                # pointer was written for that sidecar; retry next cycle.
                reports[name] = {'phase': 'source_advanced_retry_next_cycle'}
        last = {'cycle': cycle,
                'atUtc': datetime.now(timezone.utc).isoformat(), **reports}
        print(json.dumps(last, ensure_ascii=False, sort_keys=True), flush=True)
        if cycle < max_cycles:
            sleeper(interval_seconds)
    return {'phase': 'cycle_limit_reached', 'completedCycles': max_cycles,
            'lastCycle': last}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--committed-details', action='store_true')
    action.add_argument('--verify-committed-details', action='store_true')
    action.add_argument('--area-pages', action='store_true')
    action.add_argument('--verify-area-pages', action='store_true')
    action.add_argument('--province-root-pages', action='store_true')
    action.add_argument('--verify-province-root-pages', action='store_true')
    action.add_argument('--unified-details', action='store_true')
    action.add_argument('--verify-unified-details', action='store_true')
    action.add_argument('--watch-national-raw', action='store_true')
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    parser.add_argument('--target', type=Path, default=DEFAULT_TARGET)
    parser.add_argument('--interval-seconds', type=int, default=600)
    parser.add_argument('--max-cycles', type=int, default=9999)
    args = parser.parse_args(argv)
    if args.committed_details:
        report = sync_committed_details(args.source, args.target)
    elif args.verify_committed_details:
        report = verify_committed_details(args.source, args.target)
    elif args.area_pages:
        report = sync_area_page_observations(args.source, args.target)
    elif args.verify_area_pages:
        report = verify_area_page_observations(args.source, args.target)
    elif args.province_root_pages:
        report = sync_province_root_pages(args.source, args.target)
    elif args.verify_province_root_pages:
        report = verify_province_root_pages(args.source, args.target)
    elif args.unified_details:
        report = sync_unified_details(args.source, args.target)
    elif args.verify_unified_details:
        report = verify_unified_details(args.source, args.target)
    elif args.watch_national_raw:
        report = watch_national_raw(args.source, args.target,
                                    interval_seconds=args.interval_seconds,
                                    max_cycles=args.max_cycles)
    else:
        report = sync(args.source, args.target)
    # Never print individual institution IDs, names, addresses or contacts.
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
