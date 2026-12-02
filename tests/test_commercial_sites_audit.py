"""Offline regression checks for immutable public-site captures."""

import hashlib
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit-commercial-sites-20261130.py"
SPEC = importlib.util.spec_from_file_location("commercial_sites_audit", SCRIPT)
audit_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_module)


class CaptureTests(unittest.TestCase):
    def test_audit_preserves_home_and_robots_response_bytes(self):
        home_body = b"<html><title>Evidence</title><a href='/list'>List</a></html>"
        robots_body = b"User-agent: *\nDisallow: /private/\n"

        def result(url, body):
            return {
                "requestedUrl": url, "finalUrl": url, "status": 200,
                "contentType": "text/html", "contentLength": len(body),
                "elapsedMs": 1, "headers": {}, "body": body, "error": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            with patch.object(audit_module, "SITES", ["https://example.test/"]), patch.object(
                audit_module, "fetch", side_effect=[
                    result("https://example.test/", home_body),
                    result("https://example.test/robots.txt", robots_body),
                ],
            ), patch.object(audit_module.time, "sleep"):
                report = audit_module.audit(output)
            for kind, body in (("home", home_body), ("robots", robots_body)):
                folder = output / "example.test"
                self.assertEqual((folder / f"{kind}.raw").read_bytes(), body)
                meta = json.loads((folder / f"{kind}.meta.json").read_text(encoding="utf-8"))
                self.assertEqual(meta["rawSha256"], hashlib.sha256(body).hexdigest())
                self.assertEqual(meta["contentLength"], len(body))
                self.assertNotIn("body", meta)
            self.assertEqual(report["sites"][0]["home"]["signals"]["title"], "Evidence")


if __name__ == "__main__":
    unittest.main()
