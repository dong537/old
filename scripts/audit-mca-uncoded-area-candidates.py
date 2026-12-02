"""Read-only provenance audit of MCA area codes outside verified seeds."""

from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import tempfile

PROJECT = Path(__file__).resolve().parents[1]
AUDIT = runpy.run_path(str(PROJECT / 'scripts/run-mca-area-page-observations-v1.py'),
                       run_name='mca_uncoded_area_audit')
ROOT = AUDIT['ROOT']
SEED_PATH = ROOT / 'national-area-tree-seeds-20261119.json'
OUTPUT = ROOT / 'research/uncoded-area-code-candidates-20261120.json'
RAW_CODE = re.compile(r'([0-9a-fA-F]{32}):([0-9]{12})\Z')
AREA_CODE = re.compile(r'[0-9]{12}\Z')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return path.relative_to(ROOT).as_posix()


def main():
    root, seeds, seed_sha, legacy = AUDIT['load_sources'](ROOT)
    pages = AUDIT['scan_runs'](root, seeds, seed_sha, legacy)
    document = json.loads(SEED_PATH.read_text(encoding='utf-8'))
    uncoded = document['uncodedNodes']
    assert len(seeds) == document['seedCount']
    assert len(uncoded) == document['uncodedNodeCount']
    by_id = {node['sourceNodeId']: node for node in seeds + uncoded}
    assert len(by_id) == len(seeds) + len(uncoded)
    seed_by_code = {node['sbcode']: node for node in seeds}
    suffix_to_node = {}
    for node in uncoded:
        raw = node['rawNode']
        match = RAW_CODE.fullmatch(raw['code'])
        assert match and match.group(1) == node['sourceNodeId'] == raw['id']
        assert raw['pid'] == node['sourceParentNodeId']
        suffix = match.group(2)
        assert suffix not in suffix_to_node
        suffix_to_node[suffix] = node

    occurrences = defaultdict(list)
    row_counts = Counter()
    raw_ids = set()
    missing_ids = 0
    for (request_code, page), observation in sorted(pages.items()):
        rows = observation['data']['records']
        source = {
            'sourcePagePath': relative(observation['path']),
            'sourceFileSha256': observation['fileSha256'],
            'responseSha256': observation['responseSha256'],
            'fetchedAtUtc': observation['fetchedAtUtc'],
            'requestAreaCode': request_code,
            'pageNumber': page,
        }
        for code, count in Counter(row.get('areaCode') for row in rows).items():
            if code in seed_by_code:
                continue
            if not isinstance(code, str) or not AREA_CODE.fullmatch(code):
                raise ValueError(f'unrecognized areaCode {code!r} in {source["sourcePagePath"]}')
            occurrences[code].append({**source, 'rowCount': count})
            row_counts[code] += count
        for row in rows:
            value = row.get('axbe0001')
            if isinstance(value, str) and value:
                raw_ids.add(value)
            else:
                missing_ids += 1

    candidates = []
    for suffix, node in sorted(suffix_to_node.items()):
        parent_id = node['sourceParentNodeId']
        parent = by_id.get(parent_id)
        assert parent_id == '-1' or parent is not None
        conflict = seed_by_code.get(suffix)
        candidates.append({
            'sourceNodeId': node['sourceNodeId'],
            'sourceParentNodeId': parent_id,
            'parent': None if parent is None else {
                'sourceNodeId': parent['sourceNodeId'],
                'name': parent['name'], 'level': parent['level'],
                'sbcode': parent.get('sbcode'),
            },
            'level': node['level'], 'name': node['name'],
            'rawNode': node['rawNode'], 'rawCodeSuffix': suffix,
            'officialPathNodeIds': node['officialPathNodeIds'],
            'coverageReason': node['reason'], 'queryable': False,
            'sourceResponsePath': 'area-tree-20261119/' + node['sourceResponsePath'],
            'sourceResponseSha256': node['sourceResponseSha256'],
            'sourceFetchedAtUtc': node['sourceFetchedAtUtc'],
            'seedCodeConflict': None if conflict is None else {
                'sourceNodeId': conflict['sourceNodeId'], 'name': conflict['name'],
                'level': conflict['level'], 'sbcode': conflict['sbcode'],
            },
            'observedListRows': {
                'rowCount': row_counts.get(suffix, 0),
                'pages': occurrences.get(suffix, []),
            },
        })

    unmatched = [
        {'rawAreaCode': code, 'rowCount': row_counts[code], 'pages': observations}
        for code, observations in sorted(occurrences.items())
        if code not in suffix_to_node
    ]
    tree_manifest = root / 'area-tree-20261119/manifest.json'
    counts = {
        'queryableSeeds': len(seeds), 'uncodedNodes': len(uncoded),
        'uncodedByLevel': dict(sorted(Counter(str(n['level']) for n in uncoded).items())),
        'observedFirstPages': sum(page == 1 for _, page in pages),
        'observedFollowupPages': sum(page > 1 for _, page in pages),
        'observedListRows': sum(len(p['data']['records']) for p in pages.values()),
        'distinctNonemptyRawIds': len(raw_ids), 'rowsWithoutRawId': missing_ids,
        'unseededListAreaCodes': len(occurrences),
        'unseededListAreaCodeRows': sum(row_counts.values()),
        'uncodedSuffixCodesSeenInList': sum(code in occurrences for code in suffix_to_node),
        'uncodedSuffixRowsSeenInList': sum(row_counts[code] for code in suffix_to_node),
        'uncodedSuffixSeedConflicts': sum(n['seedCodeConflict'] is not None for n in candidates),
        'unmatchedListAreaCodes': len(unmatched),
    }
    result = {
        'schemaVersion': 1, 'kind': 'mca-uncoded-area-code-candidates',
        'generatedAtUtc': datetime.now(timezone.utc).isoformat(),
        'sourceSeedPath': relative(SEED_PATH), 'sourceSeedSha256': sha(SEED_PATH),
        'sourceTreeManifestPath': relative(tree_manifest),
        'sourceTreeManifestSha256': sha(tree_manifest),
        'candidateCodeStatus': 'unverified_raw_code_suffix_not_query_seed',
        'nationalComplete': False, 'snapshotVerified': False, 'publishable': False,
        'counts': counts, 'uncodedNodes': candidates,
        'unmatchedListAreaCodes': unmatched,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    with tempfile.NamedTemporaryFile(dir=OUTPUT.parent, prefix=OUTPUT.name + '.',
                                     suffix='.tmp', delete=False) as handle:
        handle.write(data)
        temporary = Path(handle.name)
    try:
        os.replace(temporary, OUTPUT)
    finally:
        temporary.unlink(missing_ok=True)
    print(json.dumps({'output': str(OUTPUT), 'counts': counts}, ensure_ascii=False))


if __name__ == '__main__':
    main()
