"""Immutable offline checkpoints for a future serial MCA list/detail scheduler.

The caller holds the Stage singleton lock. This module never requests the site.
A cycle freezes mutable live manifests before the next child can change them.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


FIRST_PREFIX = 'firstpage-20261119-auto-'
DETAIL_PREFIX = 'inc-20261119-'
CHECKPOINT_DIR = Path('batch-runs/interleave-checkpoints')


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _valid_sha(value):
    return (isinstance(value, str) and len(value) == 64
            and all(character in '0123456789abcdef' for character in value))


def _run_number(value, prefix):
    if (not isinstance(value, str) or not value.startswith(prefix)
            or len(value) != len(prefix) + 4
            or not value[-4:].isascii() or not value[-4:].isdigit()
            or int(value[-4:]) < 1):
        raise ValueError('invalid child run ID')
    return int(value[-4:])


def _checkpoint_number(value):
    if (not isinstance(value, str) or len(value) != len('cycle-0001.json')
            or not value.startswith('cycle-') or not value.endswith('.json')
            or not value[6:10].isascii() or not value[6:10].isdigit()
            or int(value[6:10]) < 1):
        raise ValueError('invalid interleave checkpoint name')
    return int(value[6:10])


def _read(path):
    raw = Path(path).read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f'{Path(path).name}: expected JSON object')
    return raw, value


def _exclusive(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def _paths(root, number, first_run_id, detail_run_id):
    _run_number(first_run_id, FIRST_PREFIX)
    _run_number(detail_run_id, DETAIL_PREFIX)
    root = Path(root)
    prefix = root / CHECKPOINT_DIR / f'cycle-{number:04d}'
    return {
        'firstStatus': root / 'national-area-first-pages-20261119/batch-runs' /
                       f'{first_run_id}.status.json',
        'firstLiveManifest': root / 'national-area-first-pages-20261119/manifest.json',
        'firstSnapshot': prefix.with_name(prefix.name + '.first-manifest.json'),
        'detailStatus': root / 'national-incremental-details-20261119/batch-runs' /
                        f'{detail_run_id}.status.json',
        'detailLiveManifest': root / 'national-incremental-details-20261119/manifest.json',
        'detailSnapshot': prefix.with_name(prefix.name + '.detail-manifest.json'),
        'checkpoint': prefix.with_suffix('.json'),
    }


def _checked_pair(paths, *, snapshots):
    keys = ('firstStatus', 'firstSnapshot' if snapshots else 'firstLiveManifest',
            'detailStatus', 'detailSnapshot' if snapshots else 'detailLiveManifest')
    files = {key: _read(paths[key]) for key in keys}
    first_raw, first = files[keys[0]]
    first_manifest_raw, first_manifest = files[keys[1]]
    detail_raw, detail = files[keys[2]]
    detail_manifest_raw, detail_manifest = files[keys[3]]
    pending = first.get('pendingAreas')
    first_exit = first.get('exitCode')
    if (first.get('phase') != 'finished' or first_exit not in (0, 1)
            or first.get('error') is not None or first.get('rateLimited') is not False
            or type(pending) is not int or pending < 0
            or (first_exit == 0) != (pending == 0)
            or type(first.get('requestsThisRun')) is not int
            or not 0 <= first['requestsThisRun'] <= 20
            or not _valid_sha(first.get('sourceSeedSha256'))):
        raise ValueError('first-page child is not a clean bounded result')
    if (first_manifest.get('sourceSeedSha256') != first['sourceSeedSha256']
            or first_manifest.get('pendingAreaCount') != pending
            or first_manifest.get('allFirstPagesCached') is not (pending == 0)
            or first_manifest.get('nationalComplete') is not False
            or first_manifest.get('publishable') is not False
            or type(first_manifest.get('completedAreaCount')) is not int
            or first_manifest['completedAreaCount'] < 1):
        raise ValueError('first-page manifest differs from child status')
    completed = detail.get('completedDetailCount')
    if (detail.get('phase') != 'finished' or detail.get('exitCode') not in (0, 1)
            or detail.get('error') is not None or detail.get('rateLimited') is not False
            or type(detail.get('requestsThisRun')) is not int
            or not 0 <= detail['requestsThisRun'] <= 30
            or type(detail.get('newlySavedDetails')) is not int
            or not 0 <= detail['newlySavedDetails'] <= 12
            or type(completed) is not int or completed < 0
            or not _valid_sha(detail.get('sourceInventorySha256'))):
        raise ValueError('detail child is not a clean bounded result')
    if (detail_manifest.get('sourceSeedSha256') != first['sourceSeedSha256']
            or detail_manifest.get('sourceInventorySha256')
            != detail['sourceInventorySha256']
            or detail_manifest.get('sourceFirstPageManifestSha256')
            != _sha(first_manifest_raw)
            or detail_manifest.get('completedAreaCount')
            != first_manifest['completedAreaCount']
            or detail_manifest.get('pendingAreaCount') != pending
            or detail_manifest.get('completedDetailCount') != completed
            or detail_manifest.get('nationalComplete') is not False
            or detail_manifest.get('publishable') is not False):
        raise ValueError('detail manifest differs from first-page source or child')
    return {
        'firstStatusSha256': _sha(first_raw),
        'firstManifestSnapshotSha256': _sha(first_manifest_raw),
        'detailStatusSha256': _sha(detail_raw),
        'detailManifestSnapshotSha256': _sha(detail_manifest_raw),
    }, first, detail, first_manifest


def _verify_checkpoint(root, name, wanted_sha):
    number = _checkpoint_number(name)
    if not _valid_sha(wanted_sha):
        raise ValueError('interleave checkpoint SHA invalid')
    path = Path(root) / CHECKPOINT_DIR / name
    raw, checkpoint = _read(path)
    if (_sha(raw) != wanted_sha or checkpoint.get('schemaVersion') != 1
            or checkpoint.get('kind') != 'mca-serial-firstpage-detail-cycle'
            or checkpoint.get('cycleNumber') != number
            or checkpoint.get('nationalComplete') is not False
            or checkpoint.get('publishable') is not False):
        raise ValueError('interleave checkpoint changed or invalid')
    first_id = checkpoint.get('firstPageRunId')
    detail_id = checkpoint.get('detailRunId')
    paths = _paths(root, number, first_id, detail_id)
    hashes, first, detail, first_manifest = _checked_pair(paths, snapshots=True)
    if (checkpoint.get('fileSha256') != hashes
            or first.get('runId') != first_id or detail.get('runId') != detail_id
            or checkpoint.get('sourceSeedSha256') != first['sourceSeedSha256']
            or checkpoint.get('sourceInventorySha256')
            != detail['sourceInventorySha256']):
        raise ValueError('interleave checkpoint source snapshot changed')
    return checkpoint, paths, first, detail, first_manifest


def _verify_chain(root, name, wanted_sha):
    seen = set()
    last = None
    while name is not None:
        if name in seen:
            raise ValueError('interleave checkpoint cycle')
        seen.add(name)
        checkpoint, paths, first, detail, manifest = _verify_checkpoint(
            root, name, wanted_sha)
        if last is not None:
            if (last['cycleNumber'] != checkpoint['cycleNumber'] + 1
                    or last.get('implementationSha256')
                    != checkpoint.get('implementationSha256')
                    or last.get('priorRecoveryAttestationSha256')
                    != checkpoint.get('priorRecoveryAttestationSha256')
                    or last.get('priorFirstPage0005RecoverySha256')
                    != checkpoint.get('priorFirstPage0005RecoverySha256')
                    or last.get('sourceSeedSha256')
                    != checkpoint.get('sourceSeedSha256')
                    or _run_number(last['firstPageRunId'], FIRST_PREFIX)
                    <= _run_number(checkpoint['firstPageRunId'], FIRST_PREFIX)
                    or _run_number(last['detailRunId'], DETAIL_PREFIX)
                    <= _run_number(checkpoint['detailRunId'], DETAIL_PREFIX)
                    or last['pendingAreas'] > first['pendingAreas']
                    or last['completedDetailCount'] < detail['completedDetailCount']):
                raise ValueError('interleave checkpoint order or progress invalid')
        last = checkpoint
        name = checkpoint.get('previousCheckpointName')
        wanted_sha = checkpoint.get('previousCheckpointSha256')
        if name is None:
            if wanted_sha is not None or checkpoint['cycleNumber'] != 1:
                raise ValueError('interleave checkpoint predecessor missing')
        elif _checkpoint_number(name) != checkpoint['cycleNumber'] - 1:
            raise ValueError('interleave checkpoint predecessor invalid')
    return len(seen)


def freeze_cycle(root, number, *, first_run_id, detail_run_id,
                 implementation_sha256, prior_recovery_sha256,
                 prior_0005_recovery_sha256, previous_name=None,
                 previous_sha256=None):
    """Freeze two mutable manifests after clean serial child batches."""
    if type(number) is not int or not 1 <= number <= 9999:
        raise ValueError('invalid cycle number')
    if (not isinstance(implementation_sha256, dict) or not implementation_sha256
            or any(not _valid_sha(value) for value in implementation_sha256.values())
            or any(value is not None and not _valid_sha(value) for value in
                   (prior_recovery_sha256, prior_0005_recovery_sha256))):
        raise ValueError('implementation or recovery SHA invalid')
    if number == 1:
        if previous_name is not None or previous_sha256 is not None:
            raise ValueError('first cycle cannot have predecessor')
    else:
        if (_checkpoint_number(previous_name) != number - 1
                or not _valid_sha(previous_sha256)):
            raise ValueError('previous checkpoint link invalid')
        previous, _paths_prior, old_first, old_detail, _old_manifest = _verify_checkpoint(
            root, previous_name, previous_sha256)
        if (previous.get('implementationSha256') != implementation_sha256
                or previous.get('priorRecoveryAttestationSha256')
                != prior_recovery_sha256
                or previous.get('priorFirstPage0005RecoverySha256')
                != prior_0005_recovery_sha256):
            raise ValueError('interleave implementation or recovery changed')
        if (_run_number(first_run_id, FIRST_PREFIX)
                <= _run_number(previous['firstPageRunId'], FIRST_PREFIX)
                or _run_number(detail_run_id, DETAIL_PREFIX)
                <= _run_number(previous['detailRunId'], DETAIL_PREFIX)):
            raise ValueError('new child run IDs must advance')
        _verify_chain(root, previous_name, previous_sha256)
    paths = _paths(root, number, first_run_id, detail_run_id)
    if any(paths[key].exists() for key in ('checkpoint', 'firstSnapshot', 'detailSnapshot')):
        raise ValueError('cycle files already exist; review incomplete checkpoint')
    hashes, first, detail, _manifest = _checked_pair(paths, snapshots=False)
    if first.get('runId') != first_run_id or detail.get('runId') != detail_run_id:
        raise ValueError('child run ID mismatch')
    if number > 1 and (first['pendingAreas'] > old_first['pendingAreas']
                       or detail['completedDetailCount'] < old_detail['completedDetailCount']
                       or first['sourceSeedSha256'] != previous['sourceSeedSha256']):
        raise ValueError('new child progress regressed')
    first_raw = paths['firstLiveManifest'].read_bytes()
    detail_raw = paths['detailLiveManifest'].read_bytes()
    if (_sha(first_raw) != hashes['firstManifestSnapshotSha256']
            or _sha(detail_raw) != hashes['detailManifestSnapshotSha256']):
        raise ValueError('live manifest changed during cycle validation')
    # If a crash leaves only one snapshot, the next invocation blocks for review.
    _exclusive(paths['firstSnapshot'], first_raw)
    _exclusive(paths['detailSnapshot'], detail_raw)
    if (_sha(paths['firstLiveManifest'].read_bytes()) != _sha(first_raw)
            or _sha(paths['detailLiveManifest'].read_bytes()) != _sha(detail_raw)):
        raise ValueError('live manifest changed while freezing cycle')
    payload = {
        'schemaVersion': 1, 'kind': 'mca-serial-firstpage-detail-cycle',
        'cycleNumber': number, 'previousCheckpointName': previous_name,
        'previousCheckpointSha256': previous_sha256,
        'firstPageRunId': first_run_id, 'detailRunId': detail_run_id,
        'pendingAreas': first['pendingAreas'],
        'completedDetailCount': detail['completedDetailCount'],
        'sourceSeedSha256': first['sourceSeedSha256'],
        'sourceInventorySha256': detail['sourceInventorySha256'],
        'fileSha256': hashes, 'implementationSha256': implementation_sha256,
        'priorRecoveryAttestationSha256': prior_recovery_sha256,
        'priorFirstPage0005RecoverySha256': prior_0005_recovery_sha256,
        'nationalComplete': False, 'publishable': False,
    }
    raw = (json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')) + '\n').encode('utf-8')
    _exclusive(paths['checkpoint'], raw)
    return {'name': paths['checkpoint'].name, 'sha256': _sha(raw), 'payload': payload}


def verify_waiting(root, stage, *, current_implementation_sha256):
    """Reject stale, broken or partially written waiting-boundary evidence."""
    if (not isinstance(stage, dict) or stage.get('phase') != 'waiting'
            or stage.get('stage') != 'first-page-controller'
            or stage.get('publishable') is not False
            or stage.get('interleaveImplementationSha256')
            != current_implementation_sha256):
        raise ValueError('interleave Stage waiting state invalid')
    name = stage.get('interleaveCheckpointName')
    wanted_sha = stage.get('interleaveCheckpointSha256')
    checkpoint, paths, _first, _detail, _manifest = _verify_checkpoint(
        root, name, wanted_sha)
    if (checkpoint.get('implementationSha256') != current_implementation_sha256
            or checkpoint.get('priorRecoveryAttestationSha256')
            != stage.get('priorRecoveryAttestationSha256')
            or checkpoint.get('priorFirstPage0005RecoverySha256')
            != stage.get('priorFirstPage0005RecoverySha256')):
        raise ValueError('interleave Stage provenance differs')
    _verify_chain(root, name, wanted_sha)
    for live, snapshot in (('firstLiveManifest', 'firstSnapshot'),
                           ('detailLiveManifest', 'detailSnapshot')):
        if _sha(paths[live].read_bytes()) != _sha(paths[snapshot].read_bytes()):
            raise ValueError('live manifest changed before next batch')
    return checkpoint
