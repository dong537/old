"""Test private backup boundaries using disposable output fixtures only."""

import base64
import hashlib
import io
import json
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "output/institution-subject-reverse-backup-20261130/backup-reverse.py"
VERIFIER = ROOT / "output/scraped-data-sync-20261130/verify-private-archive.py"


def load_module():
    module = ModuleType("reverse_subject_backup")
    module.__file__ = str(SCRIPT)
    exec(compile(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec"), module.__dict__)
    return module


class ReverseSubjectBackupTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()
        temporary = tempfile.TemporaryDirectory(prefix="reverse-backup-test-", dir=ROOT / "output")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.destination = self.root / "backup"
        self.source.mkdir()
        self.write_json("verification-final.json", {"verified": True})
        self.write_json("api/status.json", {"stage": "budget_exhausted"})
        self.write_json("api/raw/one.json", {"ok": True, "keyword": "Fixture company"})
        self.write_json("api/intents/one.json", {"dimension": "basic.search", "keyword": "Fixture company"})
        (self.source / "api/ledger.jsonl").write_text('{"spent": 1}\n', encoding="utf-8")

    def write_json(self, name, value):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    def backup(self):
        return self.module.create_backup(self.source, self.destination)

    def assert_no_archive(self):
        self.assertFalse(self.destination.exists() and any(self.destination.glob("*.tar.xz")))

    def test_recursive_dedup_manifest_first_and_independent_verifier(self):
        duplicate = self.source / "api/raw/duplicate.json"
        duplicate.write_bytes((self.source / "api/raw/one.json").read_bytes())
        before = {path.relative_to(self.source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in self.source.rglob("*") if path.is_file()}
        result = self.backup()
        self.assertTrue(result["verified"])
        self.assertEqual(result["logicalFiles"], 6)
        self.assertEqual(result["uniqueObjects"], 5)
        archive_path = Path(result["localArchive"])
        with tarfile.open(archive_path, "r:xz") as archive:
            members = archive.getmembers()
            self.assertEqual(members[0].name, "manifest.v1.json")
            self.assertTrue(all(member.isfile() and member.mode == 0o600 for member in members))
            manifest = json.load(archive.extractfile(members[0]))
        self.assertEqual({record["path"] for record in manifest["records"]}, set(before))
        self.assertTrue(all(record["sourceSha256"] == before[record["path"]] and
                            record["transformations"] == [] for record in manifest["records"]))
        after = {path.relative_to(self.source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in self.source.rglob("*") if path.is_file()}
        self.assertEqual(before, after)
        checked = subprocess.run([sys.executable, str(VERIFIER), str(archive_path),
                                  "--expected-sha256", result["archiveSha256"]],
                                 check=True, capture_output=True, text=True)
        self.assertTrue(json.loads(checked.stdout)["verified"])

    def test_requires_strict_verified_true(self):
        for value in (False, "true", 1, None):
            with self.subTest(value=value):
                self.write_json("verification-final.json", {"verified": value})
                with self.assertRaisesRegex(ValueError, "verified=true"):
                    self.backup()
                self.assert_no_archive()

    def test_rejects_running_or_unresolved_status(self):
        for stage in ("running", "needs_reconciliation", "blocked", "", "unknown"):
            with self.subTest(stage=stage):
                self.write_json("api/status.json", {"stage": stage})
                with self.assertRaisesRegex(ValueError, "terminal"):
                    self.backup()
                self.assert_no_archive()

    def test_missing_final_verification_fails(self):
        (self.source / "verification-final.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.backup()
        self.assert_no_archive()

    def test_explicit_tools_and_temporary_files_are_excluded(self):
        (self.source / "verify-and-report.py").write_text("raise RuntimeError('not data')", encoding="utf-8")
        (self.source / "__pycache__").mkdir()
        (self.source / "__pycache__/cache.pyc").write_bytes(b"cache")
        (self.source / "api/status.json.tmp").write_bytes(b"unfinished")
        result = self.backup()
        manifest = json.loads(Path(result["localManifest"]).read_text(encoding="utf-8"))
        self.assertEqual({item["path"] for item in manifest["excludedFiles"]},
                         {"verify-and-report.py", "__pycache__/cache.pyc", "api/status.json.tmp"})
        self.assertEqual(result["logicalFiles"], 5)

    def test_unknown_extension_and_arbitrary_python_are_rejected(self):
        for name in ("unexpected.db", "other-script.py", ".env"):
            with self.subTest(name=name):
                path = self.source / name
                path.write_bytes(b"unapproved")
                with self.assertRaisesRegex(ValueError, "Unapproved"):
                    self.backup()
                path.unlink()
                self.assert_no_archive()

    def test_rejects_destination_inside_source_or_outside_output(self):
        for destination in (self.source / "nested-backup", ROOT / "unsafe-backup"):
            with self.subTest(destination=destination):
                with self.assertRaises(ValueError):
                    self.module.create_backup(self.source, destination)
                self.assertFalse(destination.exists())

    def test_reparse_attribute_rejected_even_inside_excluded_directory(self):
        cache = self.source / "__pycache__/linked.pyc"
        cache.parent.mkdir()
        cache.write_bytes(b"cache")
        real_lstat = self.module.os.lstat

        def fake_lstat(path, *args, **kwargs):
            value = real_lstat(path, *args, **kwargs)
            if Path(path) == cache:
                return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x400)
            return value

        with patch.object(self.module.os, "lstat", side_effect=fake_lstat):
            with self.assertRaisesRegex(ValueError, "Linked or reparse"):
                self.backup()
        self.assert_no_archive()

    def test_actual_symlink_rejected_when_platform_allows_creation(self):
        linked = self.source / "linked.json"
        try:
            linked.symlink_to(self.source / "verification-final.json")
        except OSError as error:
            self.skipTest("Creating symlinks unavailable on this Windows host: " + type(error).__name__)
        with self.assertRaisesRegex(ValueError, "Linked or reparse"):
            self.backup()
        self.assert_no_archive()

    def test_credentials_in_json_jsonl_nested_and_base64_are_rejected(self):
        cases = [
            {"Authorization": "fixture"},
            {"body": json.dumps({"api_key": "fixture"})},
            {"rawBodyBase64": base64.b64encode(b'{"access_token":"fixture"}').decode("ascii")},
            {"body": "Bearer fixture0123456789"},
        ]
        for value in cases:
            with self.subTest(value_type=next(iter(value))):
                self.write_json("api/raw/one.json", value)
                with self.assertRaisesRegex(ValueError, "Credential"):
                    self.backup()
                self.assert_no_archive()
        self.write_json("api/raw/one.json", {"ok": True})
        (self.source / "api/ledger.jsonl").write_text('{"token":"fixture"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Credential"):
            self.backup()
        self.assert_no_archive()

    def test_source_change_after_archive_refuses_receipt_and_cleans_own_outputs(self):
        original = self.module.verify_written_archive

        def change_source(*args, **kwargs):
            original(*args, **kwargs)
            (self.source / "api/raw/one.json").write_bytes(b'{"changed":true}')

        with patch.object(self.module, "verify_written_archive", side_effect=change_source):
            with self.assertRaisesRegex(ValueError, "Source changed"):
                self.backup()
        self.assert_no_archive()
        self.assertFalse((self.destination / "reverse-backup-result.json").exists())

    def test_new_source_file_after_archive_is_rejected(self):
        original = self.module.verify_written_archive

        def add_source(*args, **kwargs):
            original(*args, **kwargs)
            self.write_json("late.json", {"late": True})

        with patch.object(self.module, "verify_written_archive", side_effect=add_source):
            with self.assertRaisesRegex(ValueError, "Source inventory changed"):
                self.backup()
        self.assert_no_archive()

    def test_existing_outputs_are_never_overwritten(self):
        first = self.backup()
        archive = Path(first["localArchive"])
        original = archive.read_bytes()
        with self.assertRaises(FileExistsError):
            self.backup()
        self.assertEqual(archive.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
