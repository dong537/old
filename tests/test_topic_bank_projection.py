"""Offline regression tests for the public topic-bank revision identifier."""
from __future__ import annotations

import json
from pathlib import Path
import runpy
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[1]
MODULE = runpy.run_path(str(PROJECT / "scripts" / "build-topic-bank.py"))


class TopicBankProjectionTests(unittest.TestCase):
    def test_snapshot_uses_public_content_and_ignores_json_formatting(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            shard = {"records": [{"title": "养老机构选择"}]}
            file = output / "general-knowledge.v1.json"
            file.write_text(json.dumps(shard, ensure_ascii=False), encoding="utf-8")
            manifest = {"categories": [{"file": file.name}], "totalCount": 1}

            first = MODULE["public_snapshot_id"](manifest, output)
            self.assertRegex(first, r"^topic-bank-public-[0-9a-f]{16}$")
            manifest["snapshotId"] = "previous-revision"
            file.write_text(json.dumps(shard, ensure_ascii=True, indent=2), encoding="utf-8")
            self.assertEqual(MODULE["public_snapshot_id"](manifest, output), first)

            shard["records"][0]["title"] = "养老机构费用"
            file.write_text(json.dumps(shard, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(MODULE["public_snapshot_id"](manifest, output), first)

    def test_checked_in_snapshot_matches_all_public_shards(self):
        output = PROJECT / "public" / "data" / "topic-bank"
        manifest = json.loads((output / "manifest.v1.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["snapshotId"], MODULE["public_snapshot_id"](manifest, output))


if __name__ == "__main__":
    unittest.main()
