import importlib.util
import os
import pathlib
import tempfile
import unittest


REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "deploy" / "cleanup-eldercare-releases.py"
WORKFLOW = REPO / ".github" / "workflows" / "cleanup-eldercare-releases.yml"


def load_module():
    spec = importlib.util.spec_from_file_location("cleanup_eldercare_releases", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def write(path: pathlib.Path, data: bytes = b"data") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class ReleaseCleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module()

    def make_release(self, root: pathlib.Path, name: str, payload: bytes | None = None) -> pathlib.Path:
        release = root / "releases" / name
        write(release / "eldercare" / "index.html", payload or name.encode())
        return release

    def make_fixture(self, base: pathlib.Path):
        root = base / "eldercare"
        current = self.make_release(root, self.module.EXPECTED_CURRENT_NAME)
        rollback = self.make_release(root, self.module.EXPECTED_ROLLBACK_NAME)
        for name in self.module.RELEASE_ALLOWLIST:
            self.make_release(root, name)
        write(current / ".previous-target", (str(rollback.resolve()) + "\n").encode())
        os.symlink(current, root / "current", target_is_directory=True)
        write(root / ".release.lock", b"")
        return root, current, rollback

    def test_deletes_only_exact_allowlist_and_preserves_protected_and_outside_files(self):
        with tempfile.TemporaryDirectory() as temp:
            base = pathlib.Path(temp)
            root, current, rollback = self.make_fixture(base)
            outside = base / "do-not-touch.txt"
            write(outside, b"protected")

            report = self.module.cleanup_releases(
                root,
                minimum_reclaim_bytes=0,
                process_references=lambda _targets: [],
            )

            self.assertEqual(set(report["deleted_releases"]), set(self.module.RELEASE_ALLOWLIST))
            self.assertTrue(current.is_dir())
            self.assertTrue(rollback.is_dir())
            self.assertEqual(outside.read_bytes(), b"protected")
            self.assertFalse(any((root / "releases" / name).exists() for name in self.module.RELEASE_ALLOWLIST))

    def test_refuses_when_current_or_rollback_does_not_match_expected(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _current, rollback = self.make_fixture(pathlib.Path(temp))
            alternate = self.make_release(root, "unexpected-current")
            (root / "current").unlink()
            os.symlink(alternate, root / "current", target_is_directory=True)
            write(alternate / ".previous-target", (str(rollback.resolve()) + "\n").encode())

            with self.assertRaisesRegex(ValueError, "current release changed"):
                self.module.cleanup_releases(root, minimum_reclaim_bytes=0, process_references=lambda _targets: [])

    def test_refuses_unknown_release_or_missing_allowlisted_release(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _current, _rollback = self.make_fixture(pathlib.Path(temp))
            self.make_release(root, "unknown-history")
            with self.assertRaisesRegex(ValueError, "release set changed"):
                self.module.cleanup_releases(root, minimum_reclaim_bytes=0, process_references=lambda _targets: [])

        with tempfile.TemporaryDirectory() as temp:
            root, _current, _rollback = self.make_fixture(pathlib.Path(temp))
            missing = root / "releases" / self.module.RELEASE_ALLOWLIST[0]
            for path in sorted(missing.rglob("*"), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
            missing.rmdir()
            with self.assertRaisesRegex(ValueError, "release set changed"):
                self.module.cleanup_releases(root, minimum_reclaim_bytes=0, process_references=lambda _targets: [])

    def test_refuses_symlink_and_active_process_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root, _current, _rollback = self.make_fixture(pathlib.Path(temp))
            target = root / "releases" / self.module.RELEASE_ALLOWLIST[0]
            for path in sorted(target.rglob("*"), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
            target.rmdir()
            os.symlink(root / "releases" / self.module.RELEASE_ALLOWLIST[1], target, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "direct release directories"):
                self.module.cleanup_releases(root, minimum_reclaim_bytes=0, process_references=lambda _targets: [])

        with tempfile.TemporaryDirectory() as temp:
            root, _current, _rollback = self.make_fixture(pathlib.Path(temp))
            with self.assertRaisesRegex(RuntimeError, "active process"):
                self.module.cleanup_releases(
                    root,
                    minimum_reclaim_bytes=0,
                    process_references=lambda _targets: [{"pid": 123, "reference": "cwd"}],
                )

    def test_manual_workflow_is_exact_and_cannot_overlap_deploy(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("environment: tencent-preview", workflow)
        self.assertIn("group: eldercare-tencent-preview", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn("DELETE EXACT 11 RELEASES", workflow)
        self.assertIn("cleanup-eldercare-releases.py", workflow)
        self.assertNotIn('ssh eldercare-target "command -v python3 > /dev/null"', workflow)
        for name in self.module.RELEASE_ALLOWLIST:
            self.assertIn(name, workflow)
        self.assertNotIn("npm run build", workflow)
        self.assertNotIn("release-eldercare.sh", workflow)
        self.assertNotIn("deploy-preview.yml", workflow)


if __name__ == "__main__":
    unittest.main()
