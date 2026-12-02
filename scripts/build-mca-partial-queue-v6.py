"""Build a private, read-only V6 detail queue from verified MCA first pages.

No HTTP request or manifest write occurs here. This partial observation is not
a verified nationwide snapshot and must not be used as a public directory.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
PRIVATE_ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
SEED_PATH = PRIVATE_ROOT / 'national-area-tree-seeds-20261119.json'
TREE_DIR = PRIVATE_ROOT / 'area-tree-20261119'
FIRST_DIR = PRIVATE_ROOT / 'national-area-first-pages-20261119'
FIRST = runpy.run_path(str(PROJECT / 'scripts/collect-mca-area-first-pages.py'),
                       run_name='mca_v6_verified_first_page_source')
ID = runpy.run_path(str(PROJECT / 'scripts/mca-institution-id-v6.py'),
                    run_name='mca_v6_institution_id_contract')
IDENTITY_FIELDS = ('axbe0003', 'areaCode', 'axbe0013')


def build_partial_queue(seed_path=SEED_PATH, tree_dir=TREE_DIR,
                        first_dir=FIRST_DIR):
    """Return in-memory queue; validate source tree, raw pages and saved hashes."""
    seed_path, tree_dir, first_dir = map(Path,
                                         (seed_path, tree_dir, first_dir))
    root = tree_dir.parent.resolve()
    if (seed_path.parent.resolve() != root
            or first_dir.parent.resolve() != root):
        raise ValueError('partial queue inputs must share the private root')

    seed_doc, seed_sha = FIRST['load_verified_seeds'](seed_path, tree_dir)
    manifest_path = first_dir / 'manifest.json'
    manifest_bytes = manifest_path.read_bytes()
    manifest = FIRST['read_json'](manifest_path)
    observations = FIRST['scan_cache'](first_dir, seed_doc['seeds'], seed_sha)
    expected = FIRST['progress_document'](
        seed_path, seed_sha, seed_doc['seeds'], observations)
    expected.pop('auditedAtUtc')
    manifest.pop('auditedAtUtc', None)
    if not observations or manifest != expected:
        raise ValueError('partial first-page manifest differs from verified cache')

    items = {}
    identity = {}
    row_count = 0
    for seed in seed_doc['seeds']:
        code = seed['sbcode']
        observation = observations.get(code)
        if observation is None:
            continue
        path = first_dir / f'area-{code}' / 'pages/00001.json'
        page_bytes = path.read_bytes()
        if hashlib.sha256(page_bytes).hexdigest() != observation['storedFileSha256']:
            raise ValueError(f'{code}: cached page changed during queue build')
        wrapper = json.loads(page_bytes)
        source = {
            'areaCode': code, 'pageNumber': 1, 'pagePath': str(path),
            'storedFileSha256': observation['storedFileSha256'],
            'sourceResponseSha256': observation['sourceResponseSha256'],
            'fetchedAtUtc': observation['fetchedAtUtc'],
        }
        seen_on_page = set()
        for row in wrapper['response']['data']['records']:
            identifier = row.get('axbe0001') if isinstance(row, dict) else None
            if not ID['is_supported_id'](identifier):
                raise ValueError(f'{code}: unsafe or unsupported institution ID')
            if identifier in seen_on_page:
                raise ValueError(f'{code}: duplicate institution ID on one page')
            seen_on_page.add(identifier)
            row_count += 1
            known = identity.setdefault(identifier, {})
            for field in IDENTITY_FIELDS:
                value = row.get(field)
                if value is None or value == '':
                    continue
                if field in known and known[field] != value:
                    raise ValueError(f'{identifier}: conflicting {field} across source pages')
                known[field] = value
            item = items.setdefault(identifier, {
                'institutionId': identifier, 'sourcePages': [],
                'listCoverageVerified': False,
            })
            item['sourcePages'].append(source)

    ordered = [items[key] for key in sorted(items)]
    inventory = json.dumps(ordered, ensure_ascii=False, sort_keys=True,
                           separators=(',', ':')).encode('utf-8')
    return {
        'schemaVersion': 1, 'scope': 'partial-first-page-observed-ids-only',
        'sourceSeedSha256': seed_sha,
        'sourceFirstPageManifestSha256': hashlib.sha256(manifest_bytes).hexdigest(),
        'sourceInventorySha256': hashlib.sha256(inventory).hexdigest(),
        'seedCount': seed_doc['seedCount'],
        'completedAreaCount': len(observations),
        'pendingAreaCount': seed_doc['seedCount'] - len(observations),
        'sourceObservationCount': row_count, 'uniqueIdCount': len(ordered),
        'nationalComplete': False, 'snapshotVerified': False,
        'publishable': False, 'items': ordered,
    }
