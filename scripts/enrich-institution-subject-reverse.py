"""Rebuild private institution/subject evidence from original files and paid responses.

This command is offline. It never requests an API or modifies the two-file baseline.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = Path("C:/Users/Lenovo/Desktop/search/eldercare-sources")
GD_SOURCE = SOURCE_ROOT / "data/private/guangdong-eldercare-source"
GD_XLSX = GD_SOURCE / "research-batch29-qcc-export-20261116/【企查查】高级搜索20261116(1116_151870330).xlsx"
INSTITUTION_CSV = Path("C:/Users/Lenovo/Desktop/养老机构数据_2026-11-30/养老机构_全国_合并.csv")
QCC_DIR = Path("C:/Users/Lenovo/Desktop/search/example")
DIMENSIONS = {"basic.registration", "basic.search"}


def module_at(filename):
    spec = importlib.util.spec_from_file_location(filename.replace("-", "_"), ROOT / "scripts" / filename)
    if spec is None or spec.loader is None:
        raise ImportError("cannot load local matching contract: " + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mapping = module_at("build-mca-subject-mapping.py")
file_input = module_at("institution-subject-file-input.py")


def query_key(dimension, keyword):
    if dimension not in DIMENSIONS or not isinstance(keyword, str) or not keyword.strip():
        raise ValueError("invalid query dimension or keyword")
    return dimension, mapping.normalize_name(keyword)


def text(value):
    return value.strip() if isinstance(value, str) and value.strip() not in {"", "-"} else None


def registration_location(data):
    info = data.get("地区信息") or {}
    if not isinstance(info, dict):
        raise ValueError("invalid registration region information")
    area_code = str(info.get("地区代码") or "")
    province = text(info.get("省份"))
    coded_province = file_input.PROVINCE_BY_PREFIX.get(area_code[:2])
    if province and coded_province and province != coded_province:
        raise ValueError("registration province and region code conflict")
    area = text(data.get("所属地区")) or ""
    province = province or coded_province or next((p for p in file_input.PROVINCE_BY_PREFIX.values() if area.startswith(p)), None)
    if not province or province not in file_input.PROVINCE_BY_PREFIX.values():
        raise ValueError("cannot identify registration province")
    city, district = text(info.get("城市")) or "", text(info.get("区域"))
    if province in file_input.MUNICIPALITIES:
        city = province
    elif not city and area.startswith(province):
        _, city, parsed_district, _ = file_input._institution_location(area, area_code)
        district = district or parsed_district
    return province, city, district, area_code or None


def adapt_response(payload, evidence):
    if not isinstance(payload, dict):
        raise ValueError("API response must be an object")
    dimension, keyword = payload.get("dimension"), payload.get("keyword")
    query_key(dimension, keyword)
    status = ("not_found" if payload.get("not_found") else "no_data" if payload.get("no_data")
              else "error" if payload.get("ok") is not True else "found")
    attempt = {"dimension": dimension, "keyword": keyword, "status": status,
               "pointsCharged": payload.get("points_charged"), "responseCode": payload.get("code"), "evidence": evidence}
    if status != "found":
        return [], [], attempt
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("successful API response has no data object")
    if dimension == "basic.registration":
        code = text(data.get("统一社会信用代码"))
        if not mapping.valid_code(code):
            raise ValueError("invalid registration credit code in " + evidence.get("path", "response"))
        name = text(data.get("企业名称"))
        if code.startswith("12"):
            name = name or text(data.get("名称"))
            subject_type, address = text(data.get("机构类型")), text(data.get("地址"))
        elif code.startswith("52"):
            name = name or text(data.get("名称"))
            subject_type, address = text(data.get("社会组织类型")), text(data.get("住所"))
        else:
            subject_type = text(data.get("企业类型")) or text(data.get("企业(机构)类型"))
            address = text(data.get("注册地址"))
        if not name:
            raise ValueError("missing registration subject name")
        province, city, district, area_code = registration_location(data)
        registration = {"creditCode": code, "name": name, "province": province, "city": city,
            "district": district, "address": address, "subjectType": subject_type,
            "registrationStatus": text(data.get("登记状态")),
            "registrationFields": deepcopy(data),
            "evidence": {**evidence, "dimension": dimension, "queryKeyword": keyword,
                "registrationRegionCode": area_code, "registrationRegionText": text(data.get("所属地区"))}}
        return [registration], [], attempt
    candidates = data.get("企业信息", [])
    if isinstance(candidates, dict):
        candidates = [candidates]
    if candidates is None:
        candidates = []
    if not isinstance(candidates, list) or any(not isinstance(c, dict) for c in candidates):
        raise ValueError("invalid entity search candidate list")
    searches = []
    for index, candidate in enumerate(candidates):
        name, code = text(candidate.get("企业名称")), text(candidate.get("统一社会信用代码"))
        if not name:
            raise ValueError("entity search candidate has no name")
        searches.append({"name": name, "creditCode": code, "codeValid": mapping.valid_code(code),
            "registrationStatusHint": text(candidate.get("状态")), "queryKeyword": keyword,
            "matchResult": data.get("匹配结果"), "role": "entity_search_candidate", "registrationAvailable": False,
            "evidence": {**evidence, "dimension": dimension, "queryKeyword": keyword, "candidateIndex": index}})
    return [], searches, attempt


def read_json(path):
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError("JSON document is not an object: " + str(path))
    return value, {"path": str(path.resolve()), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def verify_original_sources(current, baseline):
    current_by_path = {str(Path(source["path"]).resolve()): source["sha256"] for source in current}
    for source in baseline:
        if current_by_path.get(str(Path(source["path"]).resolve())) != source["sha256"]:
            raise ValueError("original source SHA differs from the two-file baseline: " + source["path"])


def load_response_sources(ledgers, raw_paths):
    registrations, searches, attempts, sources = [], [], [], []
    # 按规范化后的绝对路径去重，同时保留第一次确认到的请求身份。
    # 这样同一 raw 被 ledger 重复引用时，仍会先校验本次 ledger 身份。
    seen_raw = {}
    unresolved_identity = object()

    def consume(path, expected=None, expected_query=None, ledger_evidence=None):
        path = path.resolve(strict=True)
        payload, source = read_json(path)
        if expected and source["sha256"] != expected:
            raise ValueError("API response SHA mismatch: " + str(path))

        canonical_query = None
        missing_identity = payload.get("dimension") not in DIMENSIONS or not text(payload.get("keyword"))
        if payload.get("ok") is False and missing_identity:
            recovery = None
            reason = "request_identity_unavailable"
            if expected_query:
                recovery = expected_query
                source["identityRecovery"] = "queryLedger"
            else:
                intent_path = path.parent.parent / "intents" / (path.stem + ".json")
                if intent_path.is_file():
                    try:
                        intent, intent_source = read_json(intent_path)
                        intent_key = query_key(intent.get("dimension"), intent.get("keyword"))
                    except (UnicodeError, json.JSONDecodeError, ValueError):
                        reason = "invalid_request_intent"
                    else:
                        identifier = hashlib.sha256((intent_key[0] + "\0" + intent_key[1]).encode("utf-8")).hexdigest()
                        if path.stem != identifier:
                            reason = "intent_task_hash_mismatch"
                        else:
                            recovery = (intent["dimension"], intent["keyword"])
                            source.update(identityRecovery="requestIntent", requestIntentPath=intent_source["path"],
                                          requestIntentSha256=intent_source["sha256"], requestedAt=intent.get("startedAt"))
                            sources.append({"kind": "queryIntent", **intent_source})
            if recovery is None:
                sources.append({**source, "status": "unresolved", "failureReason": reason,
                                "responseCode": payload.get("code")})
                canonical_query = unresolved_identity
            else:
                if (payload.get("dimension") is not None and payload["dimension"] != recovery[0] or
                        text(payload.get("keyword")) and mapping.normalize_name(payload["keyword"]) != mapping.normalize_name(recovery[1])):
                    raise ValueError("failure response and request query identity differ: " + str(path))
                payload = {**payload, "dimension": recovery[0], "keyword": recovery[1]}
                canonical_query = query_key(payload["dimension"], payload["keyword"])
        elif not missing_identity:
            canonical_query = query_key(payload.get("dimension"), payload.get("keyword"))

        if expected_query and canonical_query is not unresolved_identity:
            if canonical_query is None or canonical_query != expected_query:
                raise ValueError("ledger and response query identity differ: " + str(path))
        elif expected_query and canonical_query is unresolved_identity:
            # A raw failure without an identity cannot be silently assigned to a
            # later ledger query merely because the same file was referenced again.
            raise ValueError("ledger and response query identity unavailable: " + str(path))

        if path in seen_raw:
            previous_query = seen_raw[path]
            if previous_query is unresolved_identity or canonical_query is unresolved_identity:
                raise ValueError("duplicate raw query identity unavailable: " + str(path))
            if previous_query != canonical_query:
                raise ValueError("duplicate raw query identity differs: " + str(path))
            return
        seen_raw[path] = canonical_query
        if canonical_query is unresolved_identity:
            return
        sources.append(source)
        rows, hits, attempt = adapt_response(payload, {"kind": "registryApiResponse", **source, **(ledger_evidence or {})})
        registrations.extend(rows)
        searches.extend(hits)
        attempts.append(attempt)

    for source_root, ledger_path in ledgers:
        if not ledger_path.exists():
            continue
        content = ledger_path.read_bytes()
        sources.append({"path": str(ledger_path.resolve()), "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)})
        for number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("invalid query ledger row")
            dimension, keyword = row.get("dimension"), row.get("keyword")
            if dimension not in DIMENSIONS:
                continue
            query_key(dimension, keyword)
            raw_path = row.get("raw_path") or row.get("rawPath")
            if raw_path:
                candidate = Path(raw_path)
                if not candidate.is_absolute():
                    candidate = source_root / candidate
                consume(candidate, row.get("sha256") or row.get("rawResponseSha256") or row.get("responseSha256"),
                        query_key(dimension, keyword), {"queryLedgerPath": str(ledger_path.resolve()),
                            "queryLedgerRowNumber": number, "requestedAt": row.get("startedAt"),
                            "fetchedAt": row.get("finishedAt")})
            else:
                attempts.append({"dimension": dimension, "keyword": keyword, "status": "response_unavailable",
                                 "evidence": {"kind": "queryLedger", "path": str(ledger_path.resolve()), "rowNumber": number}})
    for path in sorted(raw_paths):
        consume(path)
    return registrations, searches, attempts, sources


def retain_baseline(records, baseline):
    old_by_id = {r["institutionId"]: r for r in baseline}
    if len(old_by_id) != len(baseline) or set(old_by_id) != {r["institutionId"] for r in records}:
        raise ValueError("baseline and original institution ID sets differ")
    for row in records:
        old = old_by_id[row["institutionId"]]
        present = {c["creditCode"]: c for c in row["candidates"]}
        for prior in old["candidates"]:
            current = present.get(prior["creditCode"])
            if current is None:
                row["candidates"].append(deepcopy(prior))
                continue
            for key in ("matchTypes", "roles", "evidence", "registrationEvidence"):
                for value in prior[key]:
                    if value not in current[key]:
                        current[key].append(deepcopy(value))
        for clue in old.get("operatorNameClues", []):
            if clue not in row["operatorNameClues"]:
                row["operatorNameClues"].append(deepcopy(clue))
        row["unencodedRegistryCandidates"] = deepcopy(old.get("unencodedRegistryCandidates", []))
        identities = [c for c in row["candidates"] if "registration_identity" in c["roles"]]
        unclassified = [c for c in row["candidates"] if c["roles"] == ["credit_code_mentioned"]]
        operators = [c for c in row["candidates"] if "source_reported_operator" in c["roles"]]
        row["selectedCreditCode"] = None
        if (len(identities) > 1 or len(unclassified) > 1 or len(operators) > 1 or
                any(c["conflicts"] for c in row["candidates"])):
            row["state"] = "ambiguous"
        elif (len(identities) == 1 and identities[0]["fieldMatched"] and
              not any(c["creditCode"] != identities[0]["creditCode"] for c in unclassified)):
            row["selectedCreditCode"] = identities[0]["creditCode"]
            row["state"] = "field_matched" if identities[0]["registrationAvailable"] else "code_identified"
        else:
            row["state"] = "candidate" if row["candidates"] or row["unencodedRegistryCandidates"] else "unresolved"
        row["reportedOperatorCodes"] = sorted({c["creditCode"] for c in row["candidates"] if "source_reported_operator" in c["roles"]})
        row["operatingRelationshipVerified"] = False


def enrich_records(institutions, registry_rows, baseline, search_candidates, attempts):
    records = mapping.resolve_records(institutions, registry_rows, [])
    retain_baseline(records, baseline)
    registered_codes = {r["creditCode"] for r in registry_rows}
    attempted = {query_key(a["dimension"], a["keyword"]) for a in attempts}
    queue = mapping.build_query_queue(records, registered_codes)
    by_query_name = defaultdict(list)
    by_id = {r["institutionId"]: r for r in records}
    input_by_id = {r["id"]: r for r in institutions}
    for row in records:
        names = {mapping.normalize_name(row["institutionName"])}
        names.update(mapping.normalize_name(c["name"]) for c in row["operatorNameClues"] if c.get("nameExtraction") == "parsed")
        for name in names:
            by_query_name[name].append(row["institutionId"])
        row["entitySearchCandidates"] = []
    searches, registration_tasks = [], {}
    for source in search_candidates:
        hit = deepcopy(source)
        exact = mapping.normalize_name(hit["name"]) == mapping.normalize_name(hit["queryKeyword"])
        candidate_ids = by_query_name.get(mapping.normalize_name(hit["name"]), [])
        ids = sorted(set(by_query_name.get(mapping.normalize_name(hit["queryKeyword"]), [])) | set(candidate_ids))
        hit["institutionIds"] = list(ids)
        hit["identityReview"] = "exact_name_registration_pending" if exact else "name_differs"
        if not exact and candidate_ids:
            hit["identityReview"] = "exact_candidate_name_query_differs"
        hit["localRegistrationAvailable"] = hit.get("creditCode") in registered_codes
        eligible_ids = []
        for identifier in candidate_ids:
            row = by_id[identifier]
            if mapping.normalize_name(row["institutionName"]) != mapping.normalize_name(hit["name"]):
                eligible_ids.append(identifier)
                continue
            code = hit.get("creditCode") or ""
            province = mapping.PROVINCES.get(code[2:4]) if hit.get("codeValid") else None
            area_code = input_by_id[identifier].get("areaCode") or ""
            city_conflict = (row["city"] and row["province"] not in mapping.MUNICIPALITIES and
                             len(area_code) >= 4 and code[2:6] != area_code[:4])
            if province == row["province"] and not city_conflict:
                eligible_ids.append(identifier)
        hit["eligibleInstitutionIds"] = eligible_ids
        if candidate_ids and not eligible_ids:
            hit["identityReview"] = "region_differs"
        searches.append(hit)
        for identifier in ids:
            by_id[identifier]["entitySearchCandidates"].append(hit)
        if eligible_ids and hit.get("codeValid") and not hit["localRegistrationAvailable"]:
            code = hit["creditCode"]
            task = registration_tasks.setdefault(code, {"dimension": "basic.registration", "keyword": code,
                "province": by_id[eligible_ids[0]]["province"], "city": by_id[eligible_ids[0]]["city"],
                "institutionIds": [], "requiresIdentityReview": False, "reason": "exact_search_name_missing_registration"})
            task["institutionIds"] = sorted(set(task["institutionIds"]) | set(eligible_ids))
    tasks = {}
    for row in [*queue, *registration_tasks.values()]:
        key = query_key(row["dimension"], row["keyword"])
        if key in attempted:
            continue
        scope_key = (*key, "" if row["dimension"] == "basic.registration" else row["province"],
                     "" if row["dimension"] == "basic.registration" else mapping.city_key(row["city"]))
        if scope_key in tasks:
            tasks[scope_key]["institutionIds"] = sorted(set(tasks[scope_key]["institutionIds"]) | set(row["institutionIds"]))
        else:
            tasks[scope_key] = deepcopy(row)
    old_by_id = {r["institutionId"]: r for r in baseline}
    changes = []
    for row in records:
        prior = {c["creditCode"]: c for c in old_by_id[row["institutionId"]]["candidates"]}
        for candidate in row["candidates"]:
            old = prior.get(candidate["creditCode"])
            change = "new_candidate" if old is None else "registration_added" if not old["registrationAvailable"] and candidate["registrationAvailable"] else None
            if change is None and old is not None and set(candidate["matchTypes"]) != set(old["matchTypes"]):
                change = "relationship_evidence_added"
            if change:
                changes.append({"institutionId": row["institutionId"], "institutionName": row["institutionName"],
                                "changeType": change, "candidate": candidate})
    return {"records": records, "queue": [tasks[key] for key in sorted(tasks)],
            "searchCandidates": searches, "newRelations": changes}


def make_outputs(institutions, registry_rows, result, attempts, provenance):
    records = result["records"]
    failures = deepcopy(provenance.get("responseFailures", []))
    failures.extend({**attempt, "status": "unresolved", "failureReason": "request_" + attempt["status"]}
                    for attempt in attempts if attempt["status"] in {"error", "response_unavailable"})
    unique_attempts = {}
    for attempt in attempts:
        key = query_key(attempt["dimension"], attempt["keyword"])
        unique_attempts.setdefault(key, {"dimension": attempt["dimension"], "keyword": attempt["keyword"]})
    summary = {"schemaVersion": 1, "scope": "private_multisource_institution_subject_reverse", "offline": True,
        "status": "unresolved" if failures else "built", "unresolvedResponseCount": len(failures),
        "institutionCount": len(records), "registryRowCount": len(registry_rows),
        "registryUniqueCodes": len({r["creditCode"] for r in registry_rows}),
        "states": dict(sorted(Counter(r["state"] for r in records).items())),
        "queueCount": len(result["queue"]), "queryDimensions": dict(sorted(Counter(q["dimension"] for q in result["queue"]).items())),
        "attemptedUniqueQueries": len(unique_attempts), "newRelationCount": len(result["newRelations"]),
        "newRelationTypes": dict(sorted(Counter(c["changeType"] for c in result["newRelations"]).items())),
        "searchCandidateCount": len(result["searchCandidates"]),
        "institutionsWithSearchCandidates": sum(bool(r["entitySearchCandidates"]) for r in records),
        "operatingRelationshipsVerified": 0, "nationalComplete": False,
        "pointsSpentByOfflineCommand": 0, "inputProvenance": provenance}
    document = lambda rows: mapping.json_bytes({"schemaVersion": 1, "records": rows})
    reverse = defaultdict(list)
    for row in records:
        for candidate in row["candidates"]:
            reverse[candidate["creditCode"]].append({"institutionId": row["institutionId"], "institutionName": row["institutionName"],
                "subjectName": candidate["subjectName"], "roles": candidate["roles"], "state": row["state"],
                "selected": row["selectedCreditCode"] == candidate["creditCode"]})
    outputs = {"institutions-input.json": document(institutions), "registry-rows.json": document(registry_rows),
        "institutions.json": document(records), "queue.json": document(result["queue"]),
        "attempted-queries.json": document([unique_attempts[k] for k in sorted(unique_attempts)]),
        "response-failures.json": document(failures),
        "query-attempt-evidence.json": document(attempts), "search-candidates.json": document(result["searchCandidates"]),
        "new-relations.json": document(result["newRelations"]),
        "subjects.json": mapping.json_bytes({"schemaVersion": 1, "subjects": dict(sorted(reverse.items()))}),
        "逐家主体反查.csv": mapping.csv_bytes(["机构ID", "机构名称", "省份", "城市", "状态", "字段对应信用代码", "候选主体名称", "候选信用代码", "关系角色", "实体搜索候选数", "当前运营已核实"],
            ([r["institutionId"], r["institutionName"], r["province"], r["city"], mapping.STATE_LABELS[r["state"]], r["selectedCreditCode"],
              " | ".join(c["subjectName"] or "登记名称待补" for c in r["candidates"]), " | ".join(c["creditCode"] for c in r["candidates"]),
              " | ".join(",".join(c["roles"]) for c in r["candidates"]), len(r["entitySearchCandidates"]), "否"] for r in records)),
        "新增关系.csv": mapping.csv_bytes(["机构ID", "机构名称", "增补类型", "主体名称", "信用代码", "角色", "登记资料已取得", "证据JSON", "登记证据JSON", "当前运营已核实"],
            ([r["institutionId"], r["institutionName"], r["changeType"], r["candidate"]["subjectName"], r["candidate"]["creditCode"],
              " | ".join(r["candidate"]["roles"]), r["candidate"]["registrationAvailable"],
              json.dumps(r["candidate"]["evidence"], ensure_ascii=False), json.dumps(r["candidate"]["registrationEvidence"], ensure_ascii=False), "否"] for r in result["newRelations"])),
        "主体反查机构.csv": mapping.csv_bytes(["主体信用代码", "主体名称", "机构ID", "机构名称", "关系角色", "状态", "字段已对应"],
            ([code, row["subjectName"], row["institutionId"], row["institutionName"], " | ".join(row["roles"]), row["state"], row["selected"]]
             for code, rows in sorted(reverse.items()) for row in rows)),
        "待查主体.csv": mapping.csv_bytes(["接口维度", "查询关键词", "省份", "城市", "机构ID", "待查原因", "预计单次积分"],
            ([row["dimension"], row["keyword"], row["province"], row["city"], " | ".join(row["institutionIds"]),
              row.get("reason") or ("待补登记资料" if row["dimension"] == "basic.registration" else "待识别登记主体"),
              {"basic.search": 1, "basic.registration": 3}[row["dimension"]]] for row in result["queue"])),
        "summary.json": mapping.json_bytes(summary)}
    province_stats = defaultdict(Counter)
    for record in records:
        province_stats[record["province"]][record["state"]] += 1
    outputs["分省反查统计.csv"] = mapping.csv_bytes(["省份", "机构总数", *mapping.STATE_LABELS.values()],
        ([province, sum(counts.values()), *(counts[state] for state in mapping.STATE_LABELS)]
         for province, counts in sorted(province_stats.items())))
    manifest = {"schemaVersion": 1, "scope": summary["scope"], "status": summary["status"],
                "unresolvedResponseCount": len(failures), "inputProvenance": provenance,
                "outputs": {name: {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)} for name, content in outputs.items()}}
    outputs["manifest.json"] = mapping.json_bytes(manifest)
    return outputs, summary


def default_response_sources(api_dirs=None):
    if not (GD_SOURCE / "query-ledger.jsonl").is_file():
        raise ValueError("missing historical query ledger: " + str(GD_SOURCE / "query-ledger.jsonl"))
    ledgers = [(GD_SOURCE, GD_SOURCE / "query-ledger.jsonl")]
    raw_paths = []
    early = SOURCE_ROOT / "data/private/registration-full/企业工商信息_完整字段_126家.json"
    expected = {}
    document, _ = read_json(early)
    for row in document["companies"]:
        source = row["source"]
        path = early.parent / source["rawResponseFile"]
        expected[path.resolve()] = source["rawResponseSha256"]
        raw_paths.append(path)
    if api_dirs is None:
        api_dirs = []
    elif isinstance(api_dirs, (str, Path)):
        api_dirs = [api_dirs]
    for api_dir in api_dirs:
        api_dir = Path(api_dir)
        if not api_dir.exists():
            continue
        # Keep each collector directory as its own evidence root.  This
        # preserves its ledger/raw relationship while load_response_sources
        # performs global absolute-path deduplication safely.
        ledgers.append((api_dir, api_dir / "ledger.jsonl"))
        raw_paths.extend((api_dir / "raw").glob("*.json"))
    return ledgers, raw_paths, expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--api-dir", type=Path, action="append",
                        help="collector API cache directory; repeat for multiple directories")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--institution-csv", type=Path, default=INSTITUTION_CSV)
    parser.add_argument("--qcc-source-dir", type=Path, default=QCC_DIR)
    parser.add_argument("--guangdong-xlsx", type=Path, default=GD_XLSX)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    output = mapping.private_output(root, args.output or root / "output/institution-subject-reverse-20261130")
    baseline_dir = root / "output/national-institution-subject-mapping-20261130"
    if output == baseline_dir.resolve() or baseline_dir.resolve() in output.parents:
        raise ValueError("enrichment must not overwrite the two-file baseline")
    baseline_doc, baseline_source = read_json(baseline_dir / "institutions.json")
    baseline_manifest, manifest_source = read_json(baseline_dir / "manifest.json")
    expected_baseline = baseline_manifest["outputs"]["institutions.json"]["sha256"]
    if baseline_source["sha256"] != expected_baseline:
        raise ValueError("baseline SHA differs from completed manifest")
    institutions, registry, inputs = file_input.load_files(args.institution_csv, args.qcc_source_dir)
    verify_original_sources(inputs["files"], baseline_manifest["sourceInputs"]["files"])
    with args.institution_csv.open("r", encoding="utf-8-sig", newline="") as stream:
        area_codes = {row["org_id"]: row["area_code"] for row in csv.DictReader(stream)}
    for item in institutions:
        item["areaCode"] = area_codes[item["id"]]
    inputs["registryCodeStateCounts"] = Counter(inputs["registryCodeStateCounts"])
    file_input._read_registry(args.guangdong_xlsx.resolve(strict=True), inputs, registry)
    code_states = inputs["registryCodeStateCounts"]
    inputs["registryValidRows"] = len(registry)
    inputs["registryUniqueCodes"] = len({row["creditCode"] for row in registry})
    inputs["registryMissingCodes"] = code_states["missing"]
    inputs["registryInvalidCodes"] = sum(count for state, count in code_states.items() if state not in {"valid", "missing"})
    inputs["registryCodeStateCounts"] = dict(sorted(code_states.items()))
    api_dirs = args.api_dir or [output / "api"]
    ledgers, raw_paths, expected = default_response_sources(api_dirs)
    for path, digest in expected.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("early registration response SHA mismatch: " + str(path))
    api_rows, searches, attempts, response_sources = load_response_sources(ledgers, raw_paths)
    registry.extend(api_rows)
    # Repeated old/new receipts retain one identical registration observation.
    registry = list({mapping.json_bytes(row): row for row in registry}.values())
    result = enrich_records(institutions, registry, baseline_doc["records"], searches, attempts)
    provenance = {"baseline": baseline_source, "baselineManifest": manifest_source,
                  "originalInputs": inputs, "responseSources": response_sources,
                  "responseFailures": [source for source in response_sources if source.get("status") == "unresolved"]}
    outputs, summary = make_outputs(institutions, registry, result, attempts, provenance)
    if hashlib.sha256((baseline_dir / "institutions.json").read_bytes()).hexdigest() != baseline_source["sha256"]:
        raise ValueError("baseline changed during offline enrichment")
    for name, content in outputs.items():
        if name != "manifest.json":
            mapping.atomic_write(output / name, content)
    if hashlib.sha256((baseline_dir / "institutions.json").read_bytes()).hexdigest() != baseline_source["sha256"]:
        raise ValueError("baseline changed during offline enrichment")
    mapping.atomic_write(output / "manifest.json", outputs["manifest.json"])
    print(json.dumps({"output": str(output), **{k: v for k, v in summary.items() if k != "inputProvenance"}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
