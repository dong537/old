import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest


REPO = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = REPO / "deploy" / "audit-eldercare-storage.py"
WORKFLOW = REPO / ".github" / "workflows" / "audit-eldercare-storage.yml"


def write(path: pathlib.Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def snapshot(root: pathlib.Path):
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            result[relative] = ("link", os.readlink(path))
        elif path.is_file():
            result[relative] = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
        else:
            result[relative] = ("dir",)
    return result


class StorageAuditTests(unittest.TestCase):
    def make_release(self, root: pathlib.Path, name: str, commit: str) -> pathlib.Path:
        release = root / "releases" / name
        write(release / "eldercare" / "release.txt", (commit + "\n").encode())
        write(release / "eldercare" / "index.html", name.encode() * 4096)
        return release

    def test_protects_current_and_rollback_and_counts_collective_hardlink_reclaim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "eldercare"
            current = self.make_release(root, "current", "a" * 40)
            previous = self.make_release(root, "previous", "b" * 40)
            old_a = self.make_release(root, "old-a", "c" * 40)
            old_b = self.make_release(root, "old-b", "d" * 40)
            shared = old_a / "eldercare" / "candidate-shared.bin"
            write(shared, b"shared" * 4096)
            os.link(shared, old_b / "eldercare" / "candidate-shared.bin")
            os.link(current / "eldercare" / "index.html", old_a / "eldercare" / "protected-shared.bin")
            write(current / ".previous-target", (str(previous.resolve()) + "\n").encode())
            os.symlink(current, root / "current", target_is_directory=True)
            before = snapshot(root)

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(root)],
                text=True,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["current_release"], str(current.resolve()))
            self.assertEqual(report["rollback_release"], str(previous.resolve()))
            statuses = {item["name"]: item["status"] for item in report["releases"]}
            self.assertEqual(statuses["current"], "current")
            self.assertEqual(statuses["previous"], "rollback")
            self.assertEqual(set(report["deletable_releases"]), {"old-a", "old-b"})
            immediate = sum(
                item["immediate_reclaim_bytes"]
                for item in report["releases"]
                if item["name"] in report["deletable_releases"]
            )
            self.assertGreater(report["collective_reclaim_bytes"], immediate)
            self.assertEqual(snapshot(root), before)

    def test_rejects_a_current_link_outside_releases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / "eldercare"
            (root / "releases").mkdir(parents=True)
            outside = pathlib.Path(temp) / "outside"
            outside.mkdir()
            os.symlink(outside, root / "current", target_is_directory=True)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--root", str(root)],
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("outside", result.stderr.lower())

    def test_manual_workflow_uses_environment_ssh_only_for_the_read_only_audit(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("environment: tencent-preview", workflow)
        self.assertIn("python3 - --root /var/www/eldercare", workflow)
        self.assertNotIn("npm run build", workflow)
        self.assertNotIn("release-eldercare.sh", workflow)
        self.assertNotIn("rm -rf", workflow)


if __name__ == "__main__":
    unittest.main()
