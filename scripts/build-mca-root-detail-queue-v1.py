"""Build a private, offline detail-ID queue from sealed MCA province-root pages.

This module never opens a network connection or publishes any institution data.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
RAW = runpy.run_path(str(PROJECT / 'scripts/run-mca-province-root-raw-v1.py'),
                     run_name='mca_root_queue_raw_source')
DETAIL = runpy.run_path(str(PROJECT / 'scripts/run-mca-detail-collection.py'),
                        run_name='mca_root_queue_legacy_details')
NEWPAGE = runpy.run_path(str(PROJECT / 'scripts/run-mca-newpage-detail-collection.py'),
                         run_name='mca_root_queue_newpage_details')
ID = runpy.run_path(str(PROJECT / 'scripts/mca-institution-id-v6.py'),
                    run_name='mca_root_queue_id_contract')
ROOT = RAW['ROOT']
RUNS_REL = RAW['RUNS_REL']
SNAPSHOTS_REL = Path('national-root-detail-queue-v1/snapshots')
SNAPSHOT_ID = re.compile(r'rootqueue-[0-9]{8}-[0-9]{4}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
CODE = re.compile(r'[0-9]{12}\Z')
PROBE_100 = 'deepprobe-20261120-0002'
PROBE_101 = 'deepprobe-20261120-0001'
RECOVERED_RUN = 'rootraw-20261120-0001'
FLAGS = {'nationalComplete': False, 'snapshotVerified': False,
         'publishable': False}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def guard(root, source_loader=None, completed_loader=None):
    root = Path(root)
    require(not root.is_symlink(), 'queue root symlink rejected')
    root = root.resolve()
    if root == ROOT:
        require(source_loader is None and completed_loader is None,
                'production queue injection rejected')
    else:
        require(Path(tempfile.gettempdir()).resolve() in root.parents
                and source_loader is not None and completed_loader is not None,
                'test queue requires temporary root and both loaders')
    return root


def page_source(root, path, *, run_id, code, page, expected_file_sha,
                baseline_total):
    """Read a sealed list original and retain source provenance, not business fields."""
    root = Path(root)
    path = Path(path)
    require(path.is_file() and not path.is_symlink()
            and root in path.parents, 'queue list original missing or outside root')
    raw = path.read_bytes()
    require(digest(raw) == expected_file_sha,
            'queue list original differs from sealed receipt')
    wrapper = json.loads(raw)
    RAW['inspect_response'](wrapper, code, page, baseline_total)
    return {'source': {
        'runId': run_id, 'areaCode': code, 'pageNumber': page,
        'pagePath': path.relative_to(root).as_posix(),
        'storedFileSha256': expected_file_sha,
        'sourceResponseSha256': wrapper['responseSha256'],
        'fetchedAtUtc': wrapper['fetchedAtUtc'],
    }, 'records': wrapper['response']['data']['records']}


def load_root_pages(root):
    """Accept only first pages, attested probes and fully sealed root runs."""
    root = Path(root)
    seed_sha, roots = RAW['load_sources'](root)
    gate = RAW['checked_gate'](
        RAW['load_gate'](root, PROBE_100, PROBE_101),
        PROBE_100, PROBE_101)
    observed = RAW['scan_runs'](root, roots, seed_sha, gate)
    by_code = {item['areaCode']: item for item in roots}
    pages = []
    for item in roots:
        code = item['areaCode']
        path = (root / 'national-area-first-pages-20261119'
                / f'area-{code}/pages/00001.json')
        pages.append(page_source(
            root, path, run_id=None, code=code, page=1,
            expected_file_sha=item['firstPageFileSha256'],
            baseline_total=item['reportedTotal']))

    for run_id, page in ((PROBE_100, 100), (PROBE_101, 101)):
        code = RAW['HENAN']
        folder = root / 'national-root-deep-page-probes-v1/runs' / run_id
        _raw, receipt = RAW['CORE']['read'](folder / 'receipt.json')
        relative = 'response.json'
        pages.append(page_source(
            root, folder / relative, run_id=run_id, code=code, page=page,
            expected_file_sha=receipt['filesSha256'][relative],
            baseline_total=by_code[code]['reportedTotal']))

    loaded = set()
    runs = root / RUNS_REL
    if runs.exists():
        for folder in sorted(runs.iterdir()):
            _raw, plan = RAW['CORE']['read'](folder / 'plan.json')
            _raw, status = RAW['CORE']['read'](folder / 'status.json')
            receipt = receipt_for_run(root, folder, status)
            for task in plan['selectedPages'][:len(status['completedPages'])]:
                code, page = task['areaCode'], task['pageNumber']
                key = (code, page)
                require(key in observed and key not in loaded,
                        'root queue page differs from sealed scan')
                relative = RAW['page_rel'](code, page)
                pages.append(page_source(
                    root, folder / relative, run_id=folder.name,
                    code=code, page=page,
                    expected_file_sha=receipt['filesSha256'][relative],
                    baseline_total=by_code[code]['reportedTotal']))
                loaded.add(key)
    require(loaded == set(observed),
            'root queue did not consume every sealed followup page')
    return seed_sha, pages


def receipt_for_run(root, folder, status):
    """Use RAW's constrained sidecar only for the one preserved blocked run."""
    if folder.name == RECOVERED_RUN and status.get('phase') == 'blocked':
        return RAW['verify_recovery'](root)
    _raw, receipt = RAW['CORE']['read'](folder / 'receipt.json')
    return receipt


def load_completed_ids(root):
    """Reuse existing read-only receipt audits for both established detail lanes."""
    legacy = DETAIL['checked_queue'](root)
    old_done = DETAIL['inspect'](root, legacy)
    preview = NEWPAGE['AREA']['handoff_preview'](root)
    new_queue = NEWPAGE['candidate_queue'](preview)
    adopted = DETAIL['verified_adoptions'](
        root, preview['legacyQueue'], with_runs=True)
    new_done = NEWPAGE['inspect'](
        root, new_queue, NEWPAGE['observed_sources'](preview), adopted)
    return old_done | new_done


def build_document(seed_sha, pages, completed_ids):
    """Deduplicate exact institution IDs while retaining every distinct source page."""
    require(type(seed_sha) is str and SHA.fullmatch(seed_sha)
            and type(pages) is list and type(completed_ids) is set
            and all(ID['is_supported_id'](value) for value in completed_ids),
            'root queue input contract invalid')
    observations = {}
    page_keys = set()
    rows = 0
    for page in pages:
        require(type(page) is dict and type(page.get('source')) is dict
                and type(page.get('records')) is list,
                'root queue page shape invalid')
        source = page['source']
        path = source.get('pagePath')
        relative = PurePosixPath(path) if type(path) is str else None
        code, number = source.get('areaCode'), source.get('pageNumber')
        require(type(code) is str and CODE.fullmatch(code)
                and type(number) is int and 1 <= number <= 5000
                and relative is not None and not relative.is_absolute()
                and '..' not in relative.parts and '\\' not in path
                and type(source.get('runId')) in (str, type(None))
                and all(type(source.get(key)) is str
                        and SHA.fullmatch(source[key]) for key in
                        ('storedFileSha256', 'sourceResponseSha256'))
                and type(source.get('fetchedAtUtc')) is str,
                'root queue source provenance invalid')
        try:
            require(datetime.fromisoformat(source['fetchedAtUtc']).tzinfo is not None,
                    'root queue source timestamp lacks timezone')
        except ValueError as error:
            raise RuntimeError('root queue source timestamp invalid') from error
        key = (code, number)
        require(key not in page_keys, 'duplicate root source page')
        page_keys.add(key)
        on_page = set()
        for row in page['records']:
            identifier = row.get('axbe0001') if type(row) is dict else None
            require(ID['is_supported_id'](identifier),
                    'unsupported institution ID in root original')
            require(identifier not in on_page, 'duplicate ID on one page')
            on_page.add(identifier)
            rows += 1
            observations.setdefault(identifier, []).append(source.copy())
    observed = set(observations)
    pending = sorted(observed - completed_ids)
    items = [{'institutionId': identifier,
              'sourcePages': sorted(observations[identifier],
                                    key=lambda item: (item['areaCode'],
                                                      item['pageNumber'],
                                                      item['runId'] or ''))}
             for identifier in pending]
    return {'schemaVersion': 1,
            'scope': 'sealed-province-root-observed-detail-ids-only',
            'sourceSeedSha256': seed_sha,
            'sourcePageCount': len(pages), 'observedRows': rows,
            'observedIdCount': len(observed),
            'alreadyCompletedIdCount': len(observed & completed_ids),
            'completedIdSetSha256': digest(canonical(sorted(completed_ids))),
            'pendingIdCount': len(items), 'items': items, **FLAGS}


def materialize(root, source_loader=None, completed_loader=None):
    root = guard(root, source_loader, completed_loader)
    seed_sha, pages = (source_loader or load_root_pages)(root)
    completed = (completed_loader or load_completed_ids)(root)
    return build_document(seed_sha, pages, completed)


def summary(queue):
    return {key: value for key, value in queue.items() if key != 'items'}


def check(root=ROOT, *, source_loader=None, completed_loader=None):
    return {'phase': 'ready', **summary(materialize(root, source_loader,
                                                  completed_loader))}


def build_snapshot(root=ROOT, snapshot_id=None, *, source_loader=None,
                   completed_loader=None):
    root = guard(root, source_loader, completed_loader)
    require(type(snapshot_id) is str and SNAPSHOT_ID.fullmatch(snapshot_id),
            'invalid root detail queue snapshot ID')
    folder = root / SNAPSHOTS_REL / snapshot_id
    if folder.exists():
        raise FileExistsError('root detail queue snapshot already exists')
    queue = materialize(root, source_loader, completed_loader)
    folder.mkdir(parents=True, exist_ok=False)
    queue_raw = canonical(queue)
    with (folder / 'queue.json').open('xb') as stream:
        stream.write(queue_raw)
    receipt = {'schemaVersion': 1,
               'kind': 'mca-root-detail-queue-snapshot-receipt',
               'snapshotId': snapshot_id,
               'createdAtUtc': datetime.now(timezone.utc).isoformat(),
               'queueSha256': digest(queue_raw), **FLAGS}
    with (folder / 'receipt.json').open('xb') as stream:
        stream.write(canonical(receipt))
    verified = verify_snapshot(root, snapshot_id)
    return {'phase': 'saved', 'snapshotPath': str(folder), **summary(verified)}


def verify_snapshot(root=ROOT, snapshot_id=None):
    root = Path(root).resolve()
    require(type(snapshot_id) is str and SNAPSHOT_ID.fullmatch(snapshot_id),
            'invalid root detail queue snapshot ID')
    folder = root / SNAPSHOTS_REL / snapshot_id
    require(folder.is_dir() and not folder.is_symlink(),
            'root detail queue snapshot missing')
    queue_raw = (folder / 'queue.json').read_bytes()
    receipt = json.loads((folder / 'receipt.json').read_bytes())
    queue = json.loads(queue_raw)
    require(receipt.get('kind') == 'mca-root-detail-queue-snapshot-receipt'
            and receipt.get('snapshotId') == snapshot_id
            and receipt.get('queueSha256') == digest(queue_raw)
            and all(receipt.get(key) is False and queue.get(key) is False
                    for key in FLAGS)
            and queue.get('pendingIdCount') == len(queue.get('items', []))
            and len({item['institutionId'] for item in queue['items']})
                == queue['pendingIdCount'],
            'root detail queue snapshot receipt or item count differs')
    return queue


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--build', action='store_true')
    action.add_argument('--verify-snapshot')
    parser.add_argument('--snapshot-id')
    args = parser.parse_args(argv)
    try:
        if args.build:
            result = build_snapshot(snapshot_id=args.snapshot_id)
        elif args.check:
            require(args.snapshot_id is None,
                    '--snapshot-id requires --build')
            result = check()
        else:
            require(args.snapshot_id is None,
                    '--snapshot-id requires --build')
            queue = verify_snapshot(snapshot_id=args.verify_snapshot)
            result = {'phase': 'verified', **summary(queue)}
        print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)
        return 0
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'phase': 'blocked', 'errorType': type(error).__name__,
                          'error': str(error), **FLAGS},
                         ensure_ascii=False, sort_keys=True), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
