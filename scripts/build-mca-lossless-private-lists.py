"""Build private, unmodified MCA list rows from an audited offline source chain.

This sidecar is separate from the verified detail artifact and never publishes
data. Source page files remain authoritative. Repeated observations of one ID
are retained in source order, including unknown and potentially private keys.
"""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
NORMALIZER = runpy.run_path(
    str(PROJECT / 'scripts/normalize-mca-observed-private.py'),
    run_name='mca_lossless_private_list_dependencies')
ROOT = NORMALIZER['ROOT']
BASE = NORMALIZER['BASE']
OVERLAY = NORMALIZER['OVERLAY']
GATE = NORMALIZER['GATE']
OUTPUT_NAME = 'national-observed-lossless-lists-private.v1.json'
PARTIAL_OUTPUT_NAME = 'national-partial-observed-lossless-lists-private.v1.json'


def reject(code):
    raise ValueError(code)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            reject('source_page_duplicate_key')
        result[key] = value
    return result


def page_loader(root):
    @lru_cache(maxsize=128)
    def load(value):
        path = NORMALIZER['source_path'](root, value)
        raw = path.read_bytes()
        try:
            wrapper = json.loads(raw, object_pairs_hook=unique_object,
                                 parse_constant=lambda _: reject('source_page_nonfinite'))
            rows = wrapper['response']['data']['records']
            if not isinstance(rows, list):
                reject('source_page_invalid')
        except (UnicodeError, json.JSONDecodeError, TypeError, KeyError) as error:
            raise ValueError('source_page_invalid') from error
        return path, wrapper, rows, NORMALIZER['sha256'](raw)
    return load


def observations_for_item(root, item, used, load):
    identifier = item.get('institutionId')
    references = item.get('sourcePages')
    if not isinstance(identifier, str) or not isinstance(references, list) or not references:
        reject('source_queue_item_invalid')
    coverage = NORMALIZER['checked_coverage'](
        item.get('listCoverageVerified'), item.get('listCoverageIssues'))
    observations = []
    reference_coverages = []
    for reference in references:
        if not isinstance(reference, dict):
            reject('source_queue_item_invalid')
        reference_coverage = NORMALIZER['checked_coverage'](
            reference.get('listCoverageVerified'), reference.get('areaIssues'))
        reference_coverages.append(reference_coverage)
        path, wrapper, rows, file_sha = load(reference['pagePath'])
        if (file_sha != reference['storedFileSha256']
                or wrapper.get('responseSha256') != reference['responseSha256']
                or wrapper.get('fetchedAtUtc') != reference['fetchedAtUtc']):
            reject('source_page_changed')
        matches = [(position, row) for position, row in enumerate(rows, 1)
                   if isinstance(row, dict) and row.get('axbe0001') == identifier]
        key = (str(path), identifier)
        offset = used[key]
        if offset >= len(matches):
            reject('source_page_row_missing')
        position, row = matches[offset]
        used[key] += 1
        requested, fetched = NORMALIZER['checked_source_times'](wrapper)
        observations.append({
            'source': {
                'endpoint': 'queryOrganizationDataList',
                'file': path.relative_to(root).as_posix(), 'fileSha256': file_sha,
                'responseSha256': wrapper['responseSha256'],
                'requestedAtUtc': requested, 'fetchedAtUtc': fetched,
                'areaCode': reference['areaCode'],
                'pageNumber': reference['pageNumber'], 'rowNumber': position,
                'listCoverageVerified': reference_coverage['verified'],
                'areaIssues': reference_coverage['issues'],
            },
            'row': row,
        })
    if (coverage['verified'] != all(entry['verified'] for entry in reference_coverages)
            or not set().union(*(entry['issues'] for entry in reference_coverages))
            <= set(coverage['issues'])):
        reject('source_list_coverage_invalid')
    return coverage, observations


def build_lossless_private_lists(root=ROOT):
    root = Path(root).resolve()
    if not root.is_dir() or root.is_relative_to((PROJECT / 'public').resolve()):
        reject('private_root_invalid')
    before, stages, owner, queue, metadata, expected = NORMALIZER['verified_chain'](root)
    target = 'mergedItems' if owner.name == OVERLAY else 'items'
    output = root / OUTPUT_NAME
    temporary = None
    count = 0
    observation_count = 0
    previous = ''
    used = Counter()
    load = page_loader(root)
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         prefix=OUTPUT_NAME + '.', suffix='.tmp',
                                         dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            header = {
                'schemaVersion': 1,
                'scope': 'verified_observed_mca_lossless_private_lists',
                'publishable': False, 'nationalComplete': False,
                'snapshotVerified': False, 'fieldSemantics': 'unreviewed',
                'privacyReview': 'required',
                'sourceInventorySha256': metadata['sourceInventorySha256'],
                'sourceInputFileSetSha256': before['inputFileSetSha256'],
                'sourceBatches': [{
                    'stage': name, 'detailCount': stages[name]['detailCount'],
                    'batchCount': stages[name]['batchCount'],
                } for name in (BASE, OVERLAY) if name in stages],
            }
            stream.write(json.dumps(header, ensure_ascii=False,
                                    separators=(',', ':'))[:-1])
            stream.write(',"records":[')
            for key, item, kind in GATE['queue_members'](queue):
                if kind != 'item' or key != target:
                    continue
                if not isinstance(item, dict):
                    reject('source_queue_item_invalid')
                identifier = item.get('institutionId')
                if not isinstance(identifier, str) or identifier <= previous:
                    reject('source_queue_order_invalid')
                coverage, observations = observations_for_item(root, item, used, load)
                if count:
                    stream.write(',')
                json.dump({'mcaId': identifier, 'listCoverage': coverage,
                           'listObservations': observations}, stream,
                          ensure_ascii=False, separators=(',', ':'), allow_nan=False)
                count += 1
                observation_count += len(observations)
                previous = identifier
            stream.write('],"recordCount":' + str(count) +
                         ',"observationCount":' + str(observation_count) + '}\n')
        if count != expected or observation_count != metadata['sourceObservationCount']:
            reject('source_queue_count_mismatch')
        after, later_stages, later_owner, later_queue, later_metadata, later_expected = (
            NORMALIZER['verified_chain'](root))
        if (after['inputFileSetSha256'] != before['inputFileSetSha256']
                or later_stages != stages or later_owner != owner or later_queue != queue
                or later_metadata['sourceInventorySha256'] != metadata['sourceInventorySha256']
                or later_expected != expected):
            reject('source_changed_during_normalization')
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {'recordCount': count, 'observationCount': observation_count,
            'output': str(output),
            'sourceInventorySha256': metadata['sourceInventorySha256'],
            'publishable': False}


@lru_cache(maxsize=1)
def partial_dependencies():
    return runpy.run_path(
        str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
        run_name='mca_lossless_private_partial_list_dependencies')


def build_partial_lossless_private_lists(root=ROOT):
    """Export only currently audited first pages, without requiring details.

    This explicit partial mode has a distinct scope, filename and row-oriented
    schema. It never substitutes for the fully verified final artifact.
    """
    root = Path(root).resolve()
    if not root.is_dir() or root.is_relative_to((PROJECT / 'public').resolve()):
        reject('private_root_invalid')
    dependencies = partial_dependencies()
    seed = root / 'national-area-tree-seeds-20261119.json'
    tree = root / 'area-tree-20261119'
    first = root / 'national-area-first-pages-20261119'
    before = dependencies['build_partial_queue'](seed, tree, first)
    manifest = NORMALIZER['read_json'](first / 'manifest.json')
    if NORMALIZER['sha256']((first / 'manifest.json').read_bytes()) != before[
            'sourceFirstPageManifestSha256']:
        reject('source_changed_during_normalization')
    output = root / PARTIAL_OUTPUT_NAME
    load = page_loader(root)
    pages = []
    observations = []
    ids = set()
    for code in manifest['completedAreaCodes']:
        reference = manifest['observations'][code]
        path, wrapper, rows, file_sha = load(str(
            first / f'area-{code}' / 'pages/00001.json'))
        if (file_sha != reference['storedFileSha256']
                or wrapper['responseSha256'] != reference['sourceResponseSha256']
                or wrapper['fetchedAtUtc'] != reference['fetchedAtUtc']):
            reject('source_page_changed')
        fetched = wrapper['fetchedAtUtc']
        requested = wrapper.get('requestedAtUtc')
        if 'requestedAtUtc' in wrapper:
            if NORMALIZER['utc_time'](requested) > NORMALIZER['utc_time'](fetched):
                reject('source_time_invalid')
        source = {
            'endpoint': 'queryOrganizationDataList',
            'file': path.relative_to(root).as_posix(), 'fileSha256': file_sha,
            'responseSha256': wrapper['responseSha256'],
            'requestedAtUtc': requested,
            'requestedAtState': 'present' if 'requestedAtUtc' in wrapper else 'absent',
            'fetchedAtUtc': fetched, 'areaCode': code, 'pageNumber': 1,
            'listCoverageVerified': False,
        }
        pages.append({**source, 'rowCount': len(rows),
                      'reportedTotal': wrapper['response']['data']['total']})
        for position, row in enumerate(rows, 1):
            identifier = row['axbe0001']
            ids.add(identifier)
            observations.append({'mcaId': identifier,
                                 'source': {**source, 'rowNumber': position},
                                 'row': row})
    if (len(observations) != before['sourceObservationCount']
            or len(ids) != before['uniqueIdCount']
            or len(pages) != before['completedAreaCount']):
        reject('source_queue_count_mismatch')
    document = {
        'schemaVersion': 1, 'scope': 'partial_first_page_mca_lossless_private_lists',
        'partialObservation': True,
        'publishable': False, 'nationalComplete': False, 'snapshotVerified': False,
        'fieldSemantics': 'unreviewed', 'privacyReview': 'required',
        **{key: before[key] for key in (
            'sourceSeedSha256', 'sourceFirstPageManifestSha256',
            'sourceInventorySha256', 'seedCount', 'completedAreaCount',
            'pendingAreaCount', 'uniqueIdCount')},
        'pages': pages, 'records': observations,
        'recordCount': len(observations), 'observationCount': len(observations),
    }
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         prefix=PARTIAL_OUTPUT_NAME + '.', suffix='.tmp',
                                         dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            json.dump(document, stream, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False)
            stream.write('\n')
        after = dependencies['build_partial_queue'](seed, tree, first)
        if after != before:
            reject('source_changed_during_normalization')
        os.replace(temporary, output)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {'output': str(output), 'recordCount': len(observations),
            'observationCount': len(observations), 'uniqueIdCount': len(ids),
            'completedAreaCount': len(pages),
            'pendingAreaCount': before['pendingAreaCount'],
            'partialObservation': True, 'publishable': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial-observation', action='store_true',
                        help='export currently audited first pages to a separate private file')
    args = parser.parse_args(argv)
    try:
        result = (build_partial_lossless_private_lists(ROOT) if args.partial_observation
                  else build_lossless_private_lists(ROOT))
    except (OSError, ValueError, TypeError, KeyError) as error:
        code = (str(error) if isinstance(error, ValueError)
                and str(error).replace('_', '').isalnum()
                else 'private_lossless_list_failed')
        print(json.dumps({'code': code, 'publishable': False}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
