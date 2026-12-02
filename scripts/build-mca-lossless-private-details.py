"""Build a lossless, private MCA detail view from an audited offline source chain.

The source detail files remain authoritative. This JSON view retains every
observed detail key, including unknown, null and potentially personal values.
It does not assign field meanings or authorize publication.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import runpy
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
NORMALIZER = runpy.run_path(
    str(PROJECT / 'scripts/normalize-mca-observed-private.py'),
    run_name='mca_lossless_private_dependencies')
ROOT = NORMALIZER['ROOT']
BASE = NORMALIZER['BASE']
OVERLAY = NORMALIZER['OVERLAY']
GATE = NORMALIZER['GATE']
OUTPUT_NAME = 'national-observed-lossless-details-private.v1.json'


def reject(code):
    raise ValueError(code)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            reject('source_detail_duplicate_key')
        result[key] = value
    return result


def load_detail(root, identifier):
    if not isinstance(identifier, str) or not identifier or Path(identifier).name != identifier:
        reject('source_queue_id_invalid')
    base = root / BASE / 'details' / f'{identifier}.json'
    overlay = root / OVERLAY / 'details' / f'{identifier}.json'
    if base.is_file() and overlay.is_file():
        reject('detail_owner_ambiguous')
    path = overlay if overlay.is_file() else base
    path = NORMALIZER['source_path'](root, str(path))
    raw = path.read_bytes()
    try:
        detail = json.loads(raw, object_pairs_hook=unique_object,
                            parse_constant=lambda _: reject('source_detail_nonfinite'))
        if not isinstance(detail, dict) or detail.get('institutionId') != identifier:
            reject('source_detail_identity_mismatch')
        endpoints = detail['endpoints']
        if not isinstance(endpoints, dict):
            reject('source_detail_invalid')
        for endpoint in ('orgBaseDetail', 'yangLaoOrgDetail'):
            wrapper = endpoints[endpoint]
            data = wrapper['response']['data']
            if not isinstance(data, dict):
                reject('source_detail_invalid')
            if data.get('axbe0001', identifier) != identifier:
                reject('source_detail_identity_mismatch')
            NORMALIZER['checked_source_times'](wrapper)
    except (UnicodeError, json.JSONDecodeError, TypeError, KeyError, AttributeError) as error:
        raise ValueError('source_detail_invalid') from error
    return {
        'mcaId': identifier,
        'source': {
            'file': path.relative_to(root).as_posix(),
            'fileSha256': NORMALIZER['sha256'](raw),
        },
        'detail': detail,
    }


def build_lossless_private_details(root=ROOT):
    root = Path(root).resolve()
    if not root.is_dir() or root.is_relative_to((PROJECT / 'public').resolve()):
        reject('private_root_invalid')
    before, stages, owner, queue, metadata, expected = NORMALIZER['verified_chain'](root)
    target = 'mergedItems' if owner.name == OVERLAY else 'items'
    output = root / OUTPUT_NAME
    temporary = None
    count = 0
    previous = ''
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         prefix=OUTPUT_NAME + '.', suffix='.tmp',
                                         dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            os.chmod(temporary, 0o600)
            header = {
                'schemaVersion': 1,
                'scope': 'verified_observed_mca_lossless_private_details',
                'publishable': False, 'nationalComplete': False,
                'snapshotVerified': False,
                'fieldSemantics': 'unreviewed', 'privacyReview': 'required',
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
                record = load_detail(root, identifier)
                if count:
                    stream.write(',')
                json.dump(record, stream, ensure_ascii=False,
                          separators=(',', ':'), allow_nan=False)
                count += 1
                previous = identifier
            stream.write('],"recordCount":' + str(count) + '}\n')
        if count != expected:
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
    return {'recordCount': count, 'output': str(output),
            'sourceInventorySha256': metadata['sourceInventorySha256'],
            'publishable': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        result = build_lossless_private_details(ROOT)
    except (OSError, ValueError, TypeError, KeyError) as error:
        code = (str(error) if isinstance(error, ValueError)
                and str(error).replace('_', '').isalnum()
                else 'private_lossless_detail_failed')
        print(json.dumps({'code': code, 'publishable': False}))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
