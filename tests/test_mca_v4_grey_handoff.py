"""Offline fixtures for the immutable V4 grey-to-continuation proof."""

import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / 'scripts/attest-mca-v4-grey-handoff.py'),
                        run_name='mca_v4_grey_handoff_test')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def put(root, name, raw):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return sha(raw)


class GreyHandoffTests(unittest.TestCase):
    def test_snapshot_inventory_accepts_content_address_and_rejects_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            mirror = Path(folder)
            rows = []
            for name, raw in (('one.json', b'{"one":1}'), ('two.js', b'const x=2;')):
                value = sha(raw)
                object_name = f'objects/{value[:2]}/{value}{Path(name).suffix}'
                put(mirror, object_name, raw)
                rows.append({'sourceRelativePath': name, 'sha256': value,
                             'objectRelativePath': object_name, 'bytes': len(raw)})
            snapshot = {'schemaVersion': 1, 'fileCount': 2, 'files': rows,
                        'sourceInventoryStable': True,
                        'rawBodyCounts': {'rawBodiesInvalid': 0},
                        'nationalComplete': False, 'publishable': False}
            raw = MODULE['canonical'](snapshot)
            snapshot_sha = put(mirror, f'snapshots/{sha(raw)}.json', raw)
            _, inventory = MODULE['snapshot_inventory'](
                mirror, snapshot_sha, expected_count=2)
            self.assertEqual(set(inventory), {'one.json', 'two.js'})
            (mirror / rows[1]['objectRelativePath']).write_bytes(b'corrupt')
            with self.assertRaisesRegex(RuntimeError, 'object bytes changed'):
                MODULE['snapshot_inventory'](mirror, snapshot_sha, expected_count=2)

    def test_checked_proof_survives_later_live_manifest_and_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            required = set(MODULE['GREY_NEW_REQUIRED'])
            added_names = sorted(required | {f'new-detail-{n}.json'
                                            for n in range(13 - len(required))})
            old = {}
            new = {}
            fixed = {}
            added = {}
            for name in MODULE['FIXED']:
                value = put(root, name, f'frozen:{name}'.encode())
                fixed[name] = value
                if name not in added_names:
                    old[name] = value
                new[name] = value
            for name in added_names:
                value = put(root, name, f'new:{name}'.encode())
                added[name] = value
                new[name] = value
                if name in fixed:
                    fixed[name] = value
            first_snapshot = 'batch-runs/interleave-v4-checkpoints/grey-0001.first-manifest.json'
            detail_snapshot = 'batch-runs/interleave-v4-checkpoints/grey-0001.detail-manifest.json'
            for name, raw in (
                ('national-area-first-pages-20261119/manifest.json',
                 (root / first_snapshot).read_bytes()),
                ('national-incremental-details-20261119/manifest.json',
                 (root / detail_snapshot).read_bytes()),
                ('hourly-request-budget.json', b'grey-ledger'),
            ):
                old[name] = sha(b'old:' + raw)
                new[name] = put(root, name, raw)
            self.assertEqual(MODULE['derive_new_sources'](old, new), added)
            checkpoint_sha = fixed['batch-runs/interleave-v4-checkpoints/grey-0001.json']
            old_mirror_sha, grey_mirror_sha = '1' * 64, '2' * 64
            saved = {
                'schemaVersion': 1, 'kind': 'mca-v4-grey-continuation-handoff',
                'greyCheckpointSha256': checkpoint_sha,
                'firstManifestSha256': fixed[first_snapshot],
                'detailManifestSha256': fixed[detail_snapshot],
                'ledgerSha256': new['hourly-request-budget.json'],
                'mirrorSnapshotSha256': grey_mirror_sha,
                'savedPageCount': 159, 'completedDetailCount': 41,
                'nextFirstRunId': MODULE['NEXT_FIRST'],
                'nextDetailRunId': MODULE['NEXT_DETAIL'],
                'v4GreyProofSha256': fixed['batch-runs/firstpage-0013.clock-recovery-v4.json'],
                'fixedSourceSha256': fixed, 'newSourceSha256': added,
                'nationalComplete': False, 'snapshotVerified': False,
                'publishable': False,
            }
            put(root, MODULE['PROOF_REL'], MODULE['canonical'](saved))
            globals_ = MODULE['check'].__globals__
            def inventory(_mirror, snapshot_sha, *, expected_count, root=None):
                return {}, old if snapshot_sha == old_mirror_sha else new
            with patch.dict(globals_, {'ROOT': root,
                                       'OLD_MIRROR_SHA': old_mirror_sha,
                                       'GREY_MIRROR_SHA': grey_mirror_sha,
                                       'GREY_CHECKPOINT_SHA': checkpoint_sha,
                                       'snapshot_inventory': inventory}):
                self.assertEqual(MODULE['check'](root, mirror=root)['proof'], saved)
                # Continuation may advance only these mutable live files.
                put(root, 'national-area-first-pages-20261119/manifest.json', b'next-round-first')
                put(root, 'national-incremental-details-20261119/manifest.json',
                    b'next-round-detail')
                put(root, 'hourly-request-budget.json', b'next-round-ledger')
                self.assertEqual(MODULE['check'](root, mirror=root)['proof'], saved)
                put(root, 'batch-runs/interleave-v4-checkpoints/grey-0001.json',
                    b'corrupt-checkpoint')
                with self.assertRaisesRegex(RuntimeError, 'frozen V4 grey'):
                    MODULE['check'](root, mirror=root)


if __name__ == '__main__':
    unittest.main()
