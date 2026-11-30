"""Behavior checks for the pinned scraper SQLite-to-CSV export."""

from __future__ import annotations

import csv
from contextlib import closing
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export-yanglao-snapshot.py"
SPEC = importlib.util.spec_from_file_location("export_yanglao_snapshot", SCRIPT)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ExportSnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.database = self.root / "source.db"
        self.output = self.root / "accepted.csv"
        self.failed = self.root / "failed.csv"
        with closing(sqlite3.connect(self.database)) as connection:
            columns = ",".join('"' + name + '" TEXT' for name in MODULE.COLUMNS)
            connection.execute("CREATE TABLE orgs (" + columns + ")")

    def add(self, identifier: str, status: str, *, name: str = "测试机构") -> None:
        row = [None] * len(MODULE.COLUMNS)
        for field, value in {
            "org_id": identifier, "name": name, "org_type": "养老机构",
            "area": "北京市东城区", "area_code": "110101000000",
            "status": status, "updated_at": "2026-11-24T10:00:00",
        }.items():
            row[MODULE.COLUMNS.index(field)] = value
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("INSERT INTO orgs VALUES (" + ",".join("?" for _ in row) + ")", row)
            connection.commit()

    def records(self, file: Path) -> list[dict[str, str]]:
        with file.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))

    def test_exports_good_rows_and_quarantines_failures_without_filling_unknowns(self) -> None:
        self.add("a" * 32, "ok")
        self.add("aq177", "ok", name="另一机构")
        self.add("b" * 32, "failed")
        result = MODULE.export(self.database, self.output, self.failed, MODULE.sha256(self.database))
        self.assertEqual((result["acceptedRows"], result["failedRows"]), (2, 1))
        self.assertEqual([row["org_id"] for row in self.records(self.output)], ["a" * 32, "aq177"])
        self.assertEqual(self.records(self.output)[0]["fee_month_min"], "")
        self.assertEqual(self.records(self.failed)[0]["org_id"], "b" * 32)

    def test_wrong_source_hash_has_no_output(self) -> None:
        self.add("a" * 32, "ok")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            MODULE.export(self.database, self.output, self.failed, "0" * 64)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.failed.exists())

    def test_unknown_status_and_malformed_id_fail_closed(self) -> None:
        self.add("a" * 32, "unknown")
        with self.assertRaisesRegex(ValueError, "status"):
            MODULE.export(self.database, self.output, self.failed, MODULE.sha256(self.database))
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("DELETE FROM orgs")
            connection.commit()
        self.add("../escape", "ok")
        with self.assertRaisesRegex(ValueError, "ID"):
            MODULE.export(self.database, self.output, self.failed, MODULE.sha256(self.database))
        self.assertFalse(self.output.exists())

    def test_national_source_ids_are_opaque_and_preserved(self) -> None:
        identifiers = ["7451", "1047902766593441792", "1199939680383406080xk_",
                       "DJswir00000000000003ADlsdfjADEFo", "500109001014_fwz"]
        for identifier in identifiers:
            self.add(identifier, "ok")
        result = MODULE.export(self.database, self.output, self.failed, MODULE.sha256(self.database))
        self.assertEqual(result["acceptedRows"], len(identifiers))
        self.assertEqual({row["org_id"] for row in self.records(self.output)}, set(identifiers))


if __name__ == "__main__":
    unittest.main()
