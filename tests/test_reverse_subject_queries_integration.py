"""Exercise the paid collector entry point without contacting the provider."""

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/query-reverse-subjects.py"
A = "91440101MA0000001Q"
B = "52440101MA0000002W"
C = "12440101MA00000034"


def module_at(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReverseQueryMainTests(unittest.TestCase):
    def setUp(self):
        self.module = module_at("reverse_query_integration", SCRIPT)
        self.mapper = module_at("reverse_query_real_mapper", ROOT / "scripts/build-mca-subject-mapping.py")
        private_output = ROOT / "output"
        private_output.mkdir(exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="reverse-query-test-", dir=private_output)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "output/api"
        self.queue = self.root / "queue.json"
        self.registry = self.root / "registry.json"
        self.attempted = self.root / "attempted.json"
        self.write_records(self.queue, [])
        self.write_records(self.registry, [])
        self.write_records(self.attempted, [])
        self.available = 1000
        self.responses = {}
        self.requests = []
        self.qy = SimpleNamespace(BASE="https://chaqigo.cn", RETRY_WAITS=(1, 2, 4),
                                  call=Mock(side_effect=self.call_api))

    @staticmethod
    def write_records(path, rows):
        path.write_text(json.dumps({"records": rows}, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def task(dimension, keyword, institution_ids=None):
        return {"dimension": dimension, "keyword": keyword, "province": "Test province",
                "city": "Test city", "institutionIds": institution_ids or ["institution-one"]}

    @staticmethod
    def paid_response(dimension, keyword, data):
        points = 1 if dimension == "basic.search" else 3
        return {"ok": True, "dimension": dimension, "keyword": keyword,
                "points_charged": points, "billing": {"points": points, "charged": True},
                "not_found": False, "no_data": False, "data": data}

    def call_api(self, method, path, body=None):
        if method == "GET" and path == "/v1/balance":
            return {"ok": True, "today_available": self.available}
        if method == "GET" and path.startswith("/v1/usage?"):
            return {"ok": True, "records": []}
        if method != "POST" or path != "/v1/query":
            raise AssertionError("unexpected external request: " + method + " " + path)
        self.requests.append(deepcopy(body))
        response = deepcopy(self.responses[(body["dimension"], body["keyword"])])
        if "points_charged" in response:
            self.available -= response["points_charged"]
            response["today_available"] = self.available
        return response

    def run_main(self, budget=1000, max_queries=1000, registration_only=False):
        def load_dependency(name, path):
            if name == "chaqigo_official_skill":
                return self.qy
            if name == "reverse_lookup_mapper":
                return self.mapper
            raise AssertionError("unexpected dependency: " + name)

        argv = [str(SCRIPT), "--queue", str(self.queue), "--registry", str(self.registry),
                "--attempted", str(self.attempted), "--output", str(self.output),
                "--budget", str(budget), "--max-queries", str(max_queries)]
        if registration_only:
            argv.append("--registration-only")
        with patch.object(self.module, "ROOT", self.root), \
                patch.object(self.module, "load_module", side_effect=load_dependency), \
                patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
            self.module.main()

    def ledger(self):
        path = self.output / "ledger.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def status(self):
        return json.loads((self.output / "status.json").read_text(encoding="utf-8"))

    def test_query_limit_restart_recovers_registration_without_repeating_search(self):
        name = "Test Care Center"
        self.write_records(self.queue, [self.task("basic.search", name)])
        self.responses[("basic.search", name)] = self.paid_response(
            "basic.search", name,
            {"企业信息": [{"企业名称": name, "统一社会信用代码": A}]})
        self.responses[("basic.registration", A)] = self.paid_response(
            "basic.registration", A, {"统一社会信用代码": A})

        self.run_main(budget=4, max_queries=1)

        self.assertEqual(self.requests, [{"dimension": "basic.search", "keyword": name}])
        self.assertEqual(self.status()["stage"], "query_limit_reached")
        self.assertEqual(self.status()["spent"], 1)
        search_receipt = self.ledger()[0]
        raw_path = self.output / search_receipt["rawPath"]
        self.assertEqual(hashlib.sha256(raw_path.read_bytes()).hexdigest(), search_receipt["responseSha256"])

        self.run_main(budget=4, max_queries=1)

        self.assertEqual(self.requests, [{"dimension": "basic.search", "keyword": name},
                                        {"dimension": "basic.registration", "keyword": A}])
        self.assertEqual([row["pointsCharged"] for row in self.ledger()], [1, 3])
        self.assertEqual(self.ledger()[1]["institutionIds"], ["institution-one"])
        self.assertEqual(self.status()["spent"], 4)
        self.assertEqual(self.available, 996)

        self.run_main(budget=4)

        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.status()["stage"], "queue_complete")
        self.assertEqual(len(self.ledger()), 2)

    def test_uncertain_raw_keeps_intent_and_restart_cannot_send_another_post(self):
        self.write_records(self.queue, [self.task("basic.registration", A)])
        uncertain = {"ok": False, "code": "network_error", "error": "delivery uncertain"}
        self.responses[("basic.registration", A)] = uncertain

        with self.assertRaisesRegex(RuntimeError, "intent remains unresolved"):
            self.run_main(budget=3)

        self.assertEqual(self.qy.RETRY_WAITS, ())
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.ledger(), [])
        self.assertEqual(self.status()["stage"], "needs_reconciliation")
        raw_paths = list((self.output / "raw").glob("*.json"))
        intents = list((self.output / "intents").glob("*.json"))
        self.assertEqual(len(raw_paths), 1)
        self.assertEqual(len(intents), 1)
        self.assertEqual(json.loads(raw_paths[0].read_text(encoding="utf-8")), uncertain)
        intent = json.loads(intents[0].read_text(encoding="utf-8"))
        self.assertEqual((intent["dimension"], intent["keyword"]), ("basic.registration", A))
        self.assertTrue((self.output / "usage-after-error.json").is_file())
        calls_before_restart = self.qy.call.call_count

        with self.assertRaisesRegex(ValueError, "Unreconciled request intent"):
            self.run_main(budget=3)

        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.qy.call.call_count, calls_before_restart)
        self.assertTrue(intents[0].is_file())

    def test_three_point_budget_applies_across_restart_and_duplicate_tasks(self):
        self.write_records(self.queue, [self.task("basic.registration", A),
                                        self.task("basic.registration", A),
                                        self.task("basic.registration", B)])
        self.responses[("basic.registration", A)] = self.paid_response(
            "basic.registration", A, {"统一社会信用代码": A})

        self.run_main(budget=3)

        self.assertEqual(self.requests, [{"dimension": "basic.registration", "keyword": A}])
        self.assertEqual(self.status()["spent"], 3)
        self.assertEqual(self.status()["stage"], "budget_exhausted")
        self.assertEqual(self.available, 997)
        self.assertEqual(len(self.ledger()), 1)
        self.assertEqual(self.status()["skippedPreviouslyAttempted"], 1)

        self.run_main(budget=3)

        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.status()["spent"], 3)
        self.assertEqual(self.status()["stage"], "budget_exhausted")
        self.assertEqual(len(self.ledger()), 1)

    def test_registration_skips_cached_attempted_and_duplicate_code(self):
        self.write_records(self.registry, [{"creditCode": B}])
        self.write_records(self.attempted, [{"dimension": "basic.registration", "keyword": C}])
        self.write_records(self.queue, [self.task("basic.registration", B),
                                        self.task("basic.registration", C),
                                        self.task("basic.registration", A),
                                        self.task("basic.registration", A)])
        self.responses[("basic.registration", A)] = self.paid_response(
            "basic.registration", A, {"统一社会信用代码": A})

        self.run_main(budget=3)

        self.assertEqual(self.requests, [{"dimension": "basic.registration", "keyword": A}])
        self.assertEqual(self.status()["stage"], "queue_complete")
        self.assertEqual(self.status()["skippedCachedRegistration"], 1)
        self.assertEqual(self.status()["skippedPreviouslyAttempted"], 2)
        self.assertEqual([row["keyword"] for row in self.ledger()], [A])

    def test_one_remaining_point_preserves_unaffordable_registration(self):
        self.available = 1
        self.write_records(self.queue, [self.task("basic.registration", A),
                                        self.task("basic.registration", B)])

        self.run_main(budget=1000, registration_only=True)

        self.assertEqual(self.requests, [])
        self.assertEqual(self.status()["stage"], "budget_exhausted")
        self.assertEqual(self.status()["remainingQueueCount"], 2)
        self.assertEqual(self.status()["deferredBudgetCount"], 2)

    def test_resuming_keeps_the_original_opening_balance(self):
        self.write_records(self.queue, [self.task("basic.registration", A)])
        self.responses[("basic.registration", A)] = self.paid_response(
            "basic.registration", A, {"统一社会信用代码": A})

        self.run_main(budget=3)
        self.run_main(budget=3)

        opening = json.loads((self.output / "balance-before.json").read_text(encoding="utf-8"))
        self.assertEqual(opening["today_available"], 1000)
        resumed = json.loads((self.output / "balance-on-resume.json").read_text(encoding="utf-8"))
        self.assertEqual(resumed["today_available"], 997)


if __name__ == "__main__":
    unittest.main()
