"""Serial, budgeted ChaQiGO lookup for a private institution reverse queue."""

import argparse
from collections import defaultdict, deque
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
PRICES = {"basic.search": 1, "basic.registration": 3}


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalized(value):
    return "".join(unicodedata.normalize("NFKC", value or "").split())


def exact_search_codes(keyword, data):
    if not isinstance(data, dict):
        return []
    rows = data.get("企业信息") or []
    if isinstance(rows, dict):
        rows = [rows]
    return list(dict.fromkeys(
        row["统一社会信用代码"] for row in rows
        if isinstance(row, dict) and row.get("统一社会信用代码")
        and normalized(row.get("企业名称")) == normalized(keyword)))


def charged_points(response):
    points = response.get("points_charged", 0)
    billing = response.get("billing") or {}
    if type(points) is not int or points < 0:
        raise ValueError("Invalid billing point value")
    if "points" in billing and billing["points"] != points:
        raise ValueError("Inconsistent billing point values")
    return points


def can_afford(dimension, balance, remaining_budget):
    return min(balance, remaining_budget) >= PRICES[dimension]


def requires_reconciliation(response):
    if response.get("ok") is False and response.get("code") in {
        "insufficient_points", "invalid_params", "invalid_api_key",
        "concurrency_limit", "service_busy",
    }:
        return False
    billing = response.get("billing")
    points = response.get("points_charged")
    return (type(points) is not int or points < 0 or not isinstance(billing, dict)
            or billing.get("points") != points or "charged" not in billing)


def search_followups(task, response, registry_codes, valid_code):
    if not response.get("ok") or response.get("not_found") or response.get("no_data"):
        return []
    return [{**task, "dimension": "basic.registration", "keyword": code}
            for code in exact_search_codes(task["keyword"], response.get("data"))
            if valid_code(code) and code not in registry_codes]


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def read_records(path):
    content = json.loads(path.read_text(encoding="utf-8"))
    return content["records"] if isinstance(content, dict) else content


def task_key(dimension, keyword):
    return hashlib.sha256((dimension + "\0" + normalized(keyword)).encode("utf-8")).hexdigest()


def ordered_tasks(tasks, registration_only):
    result = sorted((row for row in tasks if row["dimension"] == "basic.registration"),
                    key=lambda row: row.get("reason") == "exact_search_name_missing_registration")
    if registration_only:
        return result
    provinces = defaultdict(deque)
    for row in tasks:
        if row["dimension"] == "basic.search":
            provinces[row["province"]].append(row)
    while provinces:
        for province in sorted(list(provinces)):
            result.append(provinces[province].popleft())
            if not provinces[province]:
                del provinces[province]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--attempted", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "output/institution-subject-reverse-20261130/api")
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--max-queries", type=int, default=1000)
    parser.add_argument("--registration-only", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.budget <= 1000 or not 1 <= args.max_queries <= 1000:
        raise ValueError("Budget/query limit outside the approved range")
    output = args.output.resolve()
    if ROOT.resolve() / "output" not in output.parents:
        raise ValueError("Query output must be inside private project/output")
    output.mkdir(parents=True, exist_ok=True)
    raw_dir = output / "raw"
    intents = output / "intents"
    ledger_path = output / "ledger.jsonl"
    status_path = output / "status.json"
    raw_dir.mkdir(exist_ok=True)
    intents.mkdir(exist_ok=True)
    qy = load_module("chaqigo_official_skill",
                     Path.home() / ".agents/skills/qiye-chaxun/scripts/qy.py")
    if qy.BASE != "https://chaqigo.cn":
        raise ValueError("Refusing to send the configured key to another service")
    # 付费查询不自动重试；连接/回包不明时保留意图，先对账。
    qy.RETRY_WAITS = ()
    mapper = load_module("reverse_lookup_mapper", ROOT / "scripts/build-mca-subject-mapping.py")
    registry_codes = {row["creditCode"] for row in read_records(args.registry)}
    attempted = {(row["dimension"], normalized(row["keyword"]))
                 for row in read_records(args.attempted)}
    ledger = ([json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines()]
              if ledger_path.exists() else [])
    seen = {(row["dimension"], normalized(row["keyword"])) for row in ledger}
    for intent in intents.glob("*.json"):
        request = json.loads(intent.read_text(encoding="utf-8"))
        if (request["dimension"], normalized(request["keyword"])) not in seen:
            raise ValueError("Unreconciled request intent exists; inspect raw/usage before resuming")
    tasks = ordered_tasks(read_records(args.queue), args.registration_only)
    pending = deque(tasks)
    for row in ledger:
        if row["dimension"] == "basic.search":
            cached = json.loads((output / row["rawPath"]).read_text(encoding="utf-8"))
            if hashlib.sha256((output / row["rawPath"]).read_bytes()).hexdigest() != row["responseSha256"]:
                raise ValueError("Saved search response SHA mismatch")
            pending.extendleft(reversed(search_followups(
                {"keyword": row["keyword"], "institutionIds": row["institutionIds"]},
                cached, registry_codes, mapper.valid_code)))
    balance_response = qy.call("GET", "/v1/balance")
    opening_path = output / "balance-before.json"
    save(output / ("balance-on-resume.json" if opening_path.exists() else "balance-before.json"), balance_response)
    if not balance_response.get("ok"):
        raise ValueError("Balance request failed")
    balance = balance_response["today_available"]
    spent = sum(row["pointsCharged"] for row in ledger)
    state = {"stage": "running", "budget": args.budget, "spent": spent,
             "balance": balance, "queryCount": len(ledger), "newQueryCount": 0,
             "skippedPreviouslyAttempted": 0, "skippedCachedRegistration": 0,
             "deferredBudgetCount": 0}
    save(status_path, state)
    while pending and state["newQueryCount"] < args.max_queries:
        task = pending.popleft()
        dimension, keyword = task["dimension"], task["keyword"]
        pair = dimension, normalized(keyword)
        if pair in seen or pair in attempted:
            state["skippedPreviouslyAttempted"] += 1
            continue
        if dimension == "basic.registration" and keyword in registry_codes:
            state["skippedCachedRegistration"] += 1
            continue
        if not can_afford(dimension, balance, args.budget - spent):
            if dimension == "basic.registration" and balance >= 1 and args.budget - spent >= 1:
                state["deferredBudgetCount"] += 1
                continue
            pending.appendleft(task)
            state["stage"] = "budget_exhausted"
            break
        identifier = task_key(dimension, keyword)
        started = datetime.now(timezone.utc).isoformat()
        request = {"dimension": dimension, "keyword": keyword}
        save(intents / f"{identifier}.json", {"startedAt": started, **request,
                                             "institutionIds": task.get("institutionIds", [])})
        response = qy.call("POST", "/v1/query", request)
        raw_path = raw_dir / f"{identifier}.json"
        save(raw_path, response)
        identity_differs = (
            response.get("ok") is True and
            (response.get("dimension") != dimension
             or normalized(response.get("keyword")) != normalized(keyword)))
        if requires_reconciliation(response) or identity_differs:
            state["stage"] = "needs_reconciliation"
            state["unreconciledRequest"] = request
            save(status_path, state)
            save(output / "usage-after-error.json", qy.call("GET", "/v1/usage?size=50"))
            raise RuntimeError("Query delivery is uncertain; intent remains unresolved, inspect billing before resuming")
        points = charged_points(response)
        if points > PRICES[dimension]:
            raise ValueError("Provider charged more than the reviewed dimension price")
        spent += points
        balance = response.get("today_available", balance - points)
        entry = {"startedAt": started, "finishedAt": datetime.now(timezone.utc).isoformat(),
                 **request, "institutionIds": task.get("institutionIds", []),
                 "pointsCharged": points, "balanceAfter": balance,
                 "ok": response.get("ok"), "notFound": response.get("not_found", False),
                 "noData": response.get("no_data", False), "errorCode": response.get("code"),
                 "billingSummary": (response.get("billing") or {}).get("summary"),
                 "rawPath": str(raw_path.relative_to(output)).replace("\\", "/"),
                 "responseSha256": hashlib.sha256(raw_path.read_bytes()).hexdigest()}
        with ledger_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        seen.add(pair)
        state.update(spent=spent, balance=balance, queryCount=state["queryCount"] + 1,
                     newQueryCount=state["newQueryCount"] + 1, lastBillingSummary=entry["billingSummary"])
        save(status_path, state)
        print(json.dumps({"dimension": dimension, "keyword": keyword,
                          "billingSummary": entry["billingSummary"], "spent": spent,
                          "balance": balance, "notFound": entry["notFound"]}, ensure_ascii=False), flush=True)
        if not response.get("ok"):
            state["stage"] = "blocked"
            state["errorCode"] = response.get("code")
            state["hint"] = response.get("hint")
            save(output / "usage-after-error.json", qy.call("GET", "/v1/usage?size=50"))
            save(status_path, state)
            raise RuntimeError("Query failed; preserved response and usage, no automatic POST retry")
        if dimension == "basic.registration" and not response.get("not_found") and not response.get("no_data"):
            data = response.get("data") or {}
            code = data.get("统一社会信用代码")
            if mapper.valid_code(code):
                registry_codes.add(code)
        elif dimension == "basic.search" and not response.get("not_found") and not response.get("no_data"):
            pending.extendleft(reversed(search_followups(
                task, response, registry_codes, mapper.valid_code)))
    if state["stage"] == "running":
        state["stage"] = ("query_limit_reached" if pending else "budget_exhausted"
                          if state["deferredBudgetCount"] else "queue_complete")
    after = qy.call("GET", "/v1/balance")
    save(output / "balance-after.json", after)
    save(output / "usage-after.json", qy.call("GET", "/v1/usage?size=100"))
    state["finalAvailable"] = after.get("today_available")
    state["remainingQueueCount"] = len(pending) + state["deferredBudgetCount"]
    save(status_path, state)
    print(json.dumps(state, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
