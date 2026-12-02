"""Build a private, evidence-preserving MCA institution/registration crosswalk."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata


ROOT = Path(__file__).resolve().parents[1]
CODE_ALPHABET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
CODE_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
LABELED_CODE = re.compile(r"(?:统一社会信用代码|社会信用代码|统一信用代码|信用代码)[：:\s]*([0-9A-Z]{18})(?![0-9A-Z])")
COMPANY_MENTION = re.compile(r"[\u4e00-\u9fffA-Za-z0-9()·]{2,160}?(?:有限责任公司|股份有限公司|有限公司)(?:[\u4e00-\u9fffA-Za-z0-9()·]{0,30}?分公司)?")
OPERATION = re.compile(r"^(?:\([^)]{0,65}\))?(?:于[^。；，,]{1,25}起)?(?:(?:负责|进行|承担|投资|提供|开展|整体|全面|统一|建设|管理|日常|及|并|的){0,12}运营|承接运营|作为运营主体)")
PROVINCES = {
    "11": "北京市", "12": "天津市", "13": "河北省", "14": "山西省", "15": "内蒙古自治区",
    "21": "辽宁省", "22": "吉林省", "23": "黑龙江省", "31": "上海市", "32": "江苏省",
    "33": "浙江省", "34": "安徽省", "35": "福建省", "36": "江西省", "37": "山东省",
    "41": "河南省", "42": "湖北省", "43": "湖南省", "44": "广东省", "45": "广西壮族自治区",
    "46": "海南省", "50": "重庆市", "51": "四川省", "52": "贵州省", "53": "云南省",
    "54": "西藏自治区", "61": "陕西省", "62": "甘肃省", "63": "青海省", "64": "宁夏回族自治区",
    "65": "新疆维吾尔自治区",
}
MUNICIPALITIES = {"北京市", "天津市", "上海市", "重庆市"}


def module_at(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    if spec is None or spec.loader is None:
        raise ValueError("cannot load local adapter: " + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalize_name(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value or ""))


ACTIVE_REGISTRATION_STATUSES = {
    "存续",
    "存续（在营、开业、在册）",
    "在业",
    "在营（开业）企业",
    "开业（存续）",
    # Some registry exports use ASCII punctuation after NFKC normalization.
    "存续(在营、开业、在册)",
    "在营(开业)企业",
    "开业(存续)",
}


def normalize_registration_status(value):
    """Map known active-status variants while preserving unknown raw values."""
    if not isinstance(value, str):
        return value
    compact = re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))
    return "active" if compact in ACTIVE_REGISTRATION_STATUSES else value


def city_key(value):
    normalized = normalize_name(value)
    return normalized[:-1] if normalized.endswith("市") else normalized


def valid_code(value):
    if not isinstance(value, str) or len(value) != 18 or value == "0" * 18:
        return False
    if any(c not in CODE_ALPHABET for c in value):
        return False
    total = sum(CODE_ALPHABET.index(c) * w for c, w in zip(value[:17], CODE_WEIGHTS))
    return value[-1] == CODE_ALPHABET[(31 - total % 31) % 31]


def labeled_codes(body):
    for field, text in body.items():
        if not isinstance(text, str):
            continue
        for match in LABELED_CODE.finditer(unicodedata.normalize("NFKC", text)):
            code = match.group(1)
            # 信用代码标签、登记类别、地区段及校验位同时成立，避免误收自然人证件号。
            if valid_code(code) and code[:2] in {"11", "12", "13", "51", "52", "53", "91", "92"} and code[2:4] in PROVINCES:
                yield code, field, text[max(0, match.start() - 20):match.end() + 35]


def same_location(item, other):
    if not item.get("province") or item["province"] != other.get("province"):
        return False
    if item.get("city") and other.get("city"):
        return city_key(item["city"]) == city_key(other["city"])
    return same_address(item, other)


def same_address(item, other):
    a, b = normalize_name(item.get("address")), normalize_name(other.get("address"))
    return len(a) >= 6 and a == b and not re.search(r"未提供|未填写|待补充|暂无|未知|不详|未公开", a)


def operator_clues(item, name_suffixes):
    clues = []
    for field, text in item.get("body", {}).items():
        if not isinstance(text, str):
            continue
        compact = normalize_name(text)
        for match in COMPANY_MENTION.finditer(compact):
            token = match.group()
            known = [name for name in name_suffixes.get(token[-8:], ()) if token.endswith(name)]
            if known:
                name = max(known, key=len)
            else:
                name = re.split(r"委托给?|交由|由|国有企业|(?:全资|下属)?子公司|合资设立的|引入|引进|承包给|运营(?:主体|单位|方)[为是:：]", token)[-1]
            start = match.end() - len(name)
            before, after = compact[max(0, start - 35):start], compact[match.end():match.end() + 100]
            if re.search(r"(?:并非|不是|未|不再|没有)(?:由|交由|委托给?)?$", before):
                continue
            if not OPERATION.match(after):
                continue
            uncertain_name = not name or len(name) > 65 or bool(re.search(r"委托|股东|持股|全资子公司|合资设立|民政局|办事处|引入|引进|承包给|\d{4}年", name))
            context = compact[max(0, start - 100):match.end() + 100]
            temporal = "planned_or_future" if re.search(r"(?:将|拟|计划|准备)(?:由|交由|委托给?)$", before) else "unspecified"
            if re.search(r"临时|截至|曾由|原由|\d{4}年[^。；]{0,15}前", context):
                temporal = "historical_or_time_limited"
            clues.append({"name": name, "nameExtraction": "needs_review" if uncertain_name else "parsed", "role": "self_reported_operator",
                "evidence": {**item["evidence"], "field": field, "quote": context, "timeQualification": temporal}})
    return clues


def resolve_records(institutions, registry_rows, reference_rows):
    by_code, by_name, references, full_names, name_suffixes = defaultdict(list), defaultdict(set), defaultdict(list), defaultdict(set), defaultdict(set)
    for subject in registry_rows:
        code = subject.get("creditCode")
        if not valid_code(code):
            raise ValueError("invalid registry credit code")
        by_code[code].append(subject)
        name = normalize_name(subject["name"])
        by_name[(subject["province"], name)].add(code)
        full_names[name].add(code)
        name_suffixes[name[-8:]].add(name)
    for row in reference_rows:
        if row.get("creditCode") and not valid_code(row["creditCode"]):
            raise ValueError("invalid reference credit code")
        references[(row["province"], normalize_name(row["name"]))].append(row)

    results, seen = [], set()
    for item in institutions:
        if item["id"] in seen:
            raise ValueError("duplicate institution ID: " + item["id"])
        seen.add(item["id"])
        matches = {}

        def add(code, kind, evidence, strong=False):
            candidate = matches.setdefault(code, {"creditCode": code, "matchTypes": set(), "evidence": [], "strong": False})
            candidate["matchTypes"].add(kind)
            if evidence not in candidate["evidence"]:
                candidate["evidence"].append(evidence)
            candidate["strong"] |= strong

        for code in by_name.get((item["province"], normalize_name(item["name"])), set()):
            for source in by_code[code]:
                if same_location(item, source):
                    exact = same_address(item, source)
                    add(code, "registry_name_address" if exact else "registry_name_city", source["evidence"], exact)
        for ref in references.get((item["province"], normalize_name(item["name"])), []):
            if ref.get("creditCode") and same_location(item, ref):
                exact = same_address(item, ref)
                add(ref["creditCode"], "reference_name_address" if exact else "reference_name_city", ref["evidence"], exact)
        for code, field, quote in labeled_codes(item.get("body", {})):
            add(code, "body_credit_code", {**item["evidence"], "field": field, "quote": quote})

        # 正文直接明示的完整运营公司独立保留；不能用集团总公司替换分公司。
        clues = operator_clues(item, name_suffixes)
        for clue in clues:
            if clue["nameExtraction"] != "parsed":
                continue
            for code in full_names.get(normalize_name(clue["name"]), set()):
                add(code, "self_reported_operator", clue["evidence"])

        candidates = []
        for code, match in sorted(matches.items()):
            sources = by_code.get(code, [])
            names = sorted({s["name"] for s in sources})
            conflicts = []
            if len({normalize_name(n) for n in names}) > 1:
                conflicts.append("registry_name_conflict")
            if sources and not any(s["province"] == item["province"] for s in sources):
                conflicts.append("cross_province_operator" if "self_reported_operator" in match["matchTypes"] else "registry_province_conflict")
            addresses = sorted({s["address"] for s in sources if s.get("address")})
            # Keep the raw values for auditability, but deduplicate in source order so
            # exported evidence remains stable and does not depend on set ordering.
            statuses = list(dict.fromkeys(s["registrationStatus"] for s in sources if s.get("registrationStatus")))
            # Known registry labels have a deterministic lexical order. For an
            # all-unknown set, retain source order so the raw labels remain as
            # supplied by the upstream export.
            if any(normalize_registration_status(status) == "active" for status in statuses):
                statuses = sorted(statuses)
            normalized_statuses = list(dict.fromkeys(normalize_registration_status(status) for status in statuses))
            if len(addresses) > 1:
                conflicts.append("registry_address_versions")
            if len(normalized_statuses) > 1:
                conflicts.append("registry_status_versions")
            types = sorted({s["subjectType"] for s in sources if s.get("subjectType")})
            if len(types) > 1:
                conflicts.append("registry_type_versions")
            roles = []
            if any(k.startswith(("registry_name_", "reference_name_")) for k in match["matchTypes"]):
                roles.append("registration_identity")
            if "self_reported_operator" in match["matchTypes"]:
                roles.append("source_reported_operator")
            if "body_credit_code" in match["matchTypes"]:
                roles.append("credit_code_mentioned")
            candidates.append({"creditCode": code, "subjectName": names[0] if len(names) == 1 else None,
                "subjectNames": names, "subjectType": types[0] if len(types) == 1 else None, "subjectTypes": types,
                "registrationStatuses": statuses, "normalizedRegistrationStatuses": normalized_statuses,
                "addresses": addresses,
                "registrationAvailable": bool(sources), "matchTypes": sorted(match["matchTypes"]), "roles": roles,
                "fieldMatched": match["strong"], "conflicts": conflicts,
                "evidence": match["evidence"], "registrationEvidence": [s["evidence"] for s in sources]})
        selected, state = None, "unresolved"
        if candidates:
            identities = [c for c in candidates if "registration_identity" in c["roles"]]
            unclassified = [c for c in candidates if c["roles"] == ["credit_code_mentioned"]]
            operators = [c for c in candidates if "source_reported_operator" in c["roles"]]
            if len(identities) > 1 or len(unclassified) > 1 or len(operators) > 1 or any(c["conflicts"] for c in candidates):
                state = "ambiguous"
            elif len(identities) == 1 and identities[0]["fieldMatched"] and not any(c["creditCode"] != identities[0]["creditCode"] for c in unclassified):
                selected = identities[0]["creditCode"]
                state = "field_matched" if identities[0]["registrationAvailable"] else "code_identified"
            else:
                state = "candidate"
        results.append({"institutionId": item["id"], "institutionName": item["name"],
            "province": item["province"], "city": item["city"], "district": item.get("district"),
            "address": item.get("address"), "state": state, "selectedCreditCode": selected,
            "operatingRelationshipVerified": False, "candidates": candidates,
            "reportedOperatorCodes": [c["creditCode"] for c in candidates if "source_reported_operator" in c["roles"]],
            "operatorNameClues": clues, "sourceRows": item.get("sourceRows", [item["evidence"].get("rowNumber")]),
            "institutionEvidence": item["evidence"]})
    return results


def build_query_queue(records, cached_codes):
    grouped = {}
    for row in records:
        candidates = row["candidates"]
        codes = [c["creditCode"] for c in candidates if not c["registrationAvailable"] and c["creditCode"] not in cached_codes]
        known_names = {normalize_name(name) for c in candidates for name in c["subjectNames"]}
        names = sorted({c["name"] for c in row.get("operatorNameClues", []) if c.get("nameExtraction") != "needs_review" and normalize_name(c["name"]) not in known_names})
        if not codes and candidates and not names:
            continue
        tasks = [("basic.registration", word) for word in codes]
        tasks += [("basic.search", name) for name in names]
        if not tasks and not candidates:
            tasks = [("basic.search", row["institutionName"])]
        for dimension, keyword in tasks:
            is_code = dimension == "basic.registration"
            key = (dimension, keyword, "" if is_code else row["province"], "" if is_code else city_key(row["city"]))
            entry = grouped.setdefault(key, {"dimension": dimension, "keyword": keyword, "province": row["province"],
                "city": row["city"], "institutionIds": [], "requiresIdentityReview": not is_code})
            entry["institutionIds"].append(row["institutionId"])
    return [grouped[key] for key in sorted(grouped)]


def attach_unencoded_candidates(records, issues):
    by_name = defaultdict(list)
    for issue in issues:
        if issue.get("province") and issue.get("name"):
            by_name[(issue["province"], normalize_name(issue["name"]))].append(issue)
    for row in records:
        hits = [issue for issue in by_name.get((row["province"], normalize_name(row["institutionName"])), [])
                if same_location(row, issue)]
        row["unencodedRegistryCandidates"] = hits
        if hits and row["state"] == "unresolved":
            row["state"] = "candidate"


STATE_LABELS = {"field_matched": "名称地区地址一致", "code_identified": "代码已定位登记资料待补",
                "candidate": "存在候选待核", "ambiguous": "多主体或来源冲突待核", "unresolved": "两表未找到对应主体"}


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def csv_bytes(headers, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        # CSV 是审阅产物，阻止自由文本在 Excel 中作为公式执行。
        writer.writerow(["'" + str(v) if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v for v in row])
    return stream.getvalue().encode("utf-8-sig")


def private_output(root, output):
    root, output = root.resolve(), output.resolve()
    try:
        relative = output.relative_to(root / "output")
    except ValueError as error:
        raise ValueError("output must be a private child directory of project/output") from error
    if relative == Path("."):
        raise ValueError("output must be a private child directory of project/output")
    return output


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp_path = Path(stream.name)
        stream.write(content)
    os.replace(temp_path, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=ROOT / "output/national-institution-subject-mapping-20261130")
    parser.add_argument("--institution-csv", type=Path, required=True)
    parser.add_argument("--qcc-source-dir", type=Path, required=True)
    args = parser.parse_args()
    output = private_output(args.root, args.output)
    institutions, registry, provenance = module_at("institution_subject_file_input", "institution-subject-file-input.py").load_files(args.institution_csv, args.qcc_source_dir)
    records = resolve_records(institutions, registry, [])
    attach_unencoded_candidates(records, provenance.get("registryCodeIssues", []))
    queue = build_query_queue(records, set())
    reverse = defaultdict(list)
    for row in records:
        for candidate in row["candidates"]:
            reverse[candidate["creditCode"]].append({"institutionId": row["institutionId"], "institutionName": row["institutionName"],
                "state": row["state"], "selected": row["selectedCreditCode"] == candidate["creditCode"], "subjectName": candidate["subjectName"]})
    states = dict(sorted(Counter(r["state"] for r in records).items()))
    summary = {"schemaVersion": 1, "scope": "private_institution_subject_evidence", "sourceInputs": provenance,
        "institutionCount": len(records), "states": states, "candidateSubjectCount": len(reverse),
        "selectedSubjectCount": len({r["selectedCreditCode"] for r in records if r["selectedCreditCode"]}),
        "queryQueueCount": len(queue),
        "registrationQueries": sum(q["dimension"] == "basic.registration" for q in queue),
        "entitySearchQueries": sum(q["dimension"] == "basic.search" for q in queue),
        "pointsSpent": 0, "operatingRelationshipsVerified": 0, "nationalComplete": False,
        "operatorMentionInstitutionCount": sum(bool(r["operatorNameClues"]) for r in records),
        "operatorMatchedInstitutionCount": sum(any("self_reported_operator" in c["matchTypes"] for c in r["candidates"]) for r in records),
        "unencodedMatchedInstitutionCount": sum(bool(r["unencodedRegistryCandidates"]) for r in records)}
    outputs = {
        "institutions.json": json_bytes({"schemaVersion": 1, "records": records}),
        "subjects.json": json_bytes({"schemaVersion": 1, "subjects": dict(sorted(reverse.items()))}),
        "query-queue.json": json_bytes({"schemaVersion": 1, "records": queue}),
        "关系待核.json": json_bytes({"schemaVersion": 1, "records": [r for r in records if r["candidates"] or r["operatorNameClues"] or r["unencodedRegistryCandidates"]]}),
        "逐家机构主体关系.csv": csv_bytes(["机构ID", "机构名称", "省份", "城市", "区县", "机构地址", "对应状态", "字段对应信用代码", "有效码候选数", "候选主体名称", "候选信用代码", "匹配依据", "登记来源冲突", "运营关系已核实", "无有效码主体候选数", "正文运营公司全称", "原采集状态"],
            ([r["institutionId"], r["institutionName"], r["province"], r["city"], r["district"], r["address"], STATE_LABELS[r["state"]], r["selectedCreditCode"], len(r["candidates"]),
              " | ".join(c["subjectName"] or "登记全称待查" for c in r["candidates"]), " | ".join(c["creditCode"] for c in r["candidates"]),
              " | ".join(",".join(c["matchTypes"]) for c in r["candidates"]), " | ".join(",".join(c["conflicts"]) for c in r["candidates"]), "否",
              len(r["unencodedRegistryCandidates"]), " | ".join(sorted({c["name"] for c in r["operatorNameClues"]})), r["institutionEvidence"].get("sourceStatus")] for r in records)),
        "主体反查机构.csv": csv_bytes(["主体信用代码", "主体名称", "机构数量", "机构ID", "机构名称", "对应状态", "字段已对应"],
            ([code, r["subjectName"], len(rows), r["institutionId"], r["institutionName"], r["state"], r["selected"]] for code, rows in sorted(reverse.items()) for r in rows)),
        "机构主体关系明细.csv": csv_bytes(["机构ID", "机构名称", "主体信用代码", "主体名称", "主体类型", "登记状态", "关系类型", "匹配依据", "来源冲突", "机构原件行号", "证据JSON", "登记证据JSON", "当前运营已核实"],
            ([r["institutionId"], r["institutionName"], c["creditCode"], c["subjectName"], c["subjectType"], " | ".join(c["registrationStatuses"]),
              " | ".join(c["roles"]),
              " | ".join(c["matchTypes"]), " | ".join(c["conflicts"]), " | ".join(str(n) for n in r["sourceRows"]),
              json.dumps(c["evidence"], ensure_ascii=False), json.dumps(c["registrationEvidence"], ensure_ascii=False), "否"] for r in records for c in r["candidates"])),
        "正文运营主体线索.csv": csv_bytes(["机构ID", "机构名称", "正文主体全称或待核片段", "名称解析状态", "时效限制", "字段", "原句", "机构原件行号"],
            ([r["institutionId"], r["institutionName"], c["name"], c["nameExtraction"], c["evidence"]["timeQualification"], c["evidence"]["field"], c["evidence"]["quote"], c["evidence"].get("rowNumber")] for r in records for c in r["operatorNameClues"])),
        "待查登记与实体.csv": csv_bytes(["接口维度", "查询关键词", "省份", "城市", "机构数量", "机构ID", "需确认实体"],
            ([q["dimension"], q["keyword"], q["province"], q["city"], len(q["institutionIds"]), " | ".join(q["institutionIds"]), q["requiresIdentityReview"]] for q in queue)),
        "未编码主体候选.csv": csv_bytes(["机构ID", "机构名称", "主体名称", "代码状态", "工商原件证据"],
            ([r["institutionId"], r["institutionName"], c["name"], c.get("codeState"), json.dumps(c.get("evidence"), ensure_ascii=False)] for r in records for c in r["unencodedRegistryCandidates"])),
        "机构采集失败隔离.csv": csv_bytes(["机构ID", "机构名称", "原地区", "原地址", "原件行号", "采集状态"],
            ([r.get("id"), r.get("name"), r.get("area"), r.get("address"), r.get("rowNumber"), r.get("status")] for r in provenance.get("failedInstitutions", []))),
        "工商代码待核.csv": csv_bytes(["主体名称", "省份", "城市", "注册地址", "代码状态", "原件证据"],
            ([r["name"], r["province"], r["city"], r["address"], r["codeState"], json.dumps(r["evidence"], ensure_ascii=False)] for r in provenance.get("registryCodeIssues", []))),
        "未匹配机构.csv": csv_bytes(["机构ID", "机构名称", "省份", "城市", "机构地址", "原件行号"],
            ([r["institutionId"], r["institutionName"], r["province"], r["city"], r["address"], r["institutionEvidence"].get("rowNumber")] for r in records if r["state"] == "unresolved")),
        "字段对应主体.csv": csv_bytes(["机构ID", "机构名称", "机构地址", "主体信用代码", "主体名称", "登记地址", "依据", "运营关系核实"],
            ([r["institutionId"], r["institutionName"], r["address"], c["creditCode"], c["subjectName"], " | ".join(c["addresses"]), "同省同名且地址一致（城市按原件已知项核对）", "未核实"] for r in records for c in r["candidates"] if r["selectedCreditCode"] == c["creditCode"])),
    }
    province_stats = defaultdict(Counter)
    for record in records:
        province_stats[record["province"]][record["state"]] += 1
    outputs["分地区匹配统计.csv"] = csv_bytes(["地区", "可用机构", *STATE_LABELS.values()],
        ([province, sum(counts.values()), *(counts[state] for state in STATE_LABELS)] for province, counts in sorted(province_stats.items())))
    registry_provinces = sorted({r["province"] for r in registry})
    outputs["映射报告.md"] = ("# 全国养老机构与企查查登记主体二表对照\n\n"
        "日期：2026-11-30。本报告读取用户指定的 CSV 和 example 目录的正式 XLSX，不混入旧机构桥接表或其他工商缓存。\n\n"
        f"机构原件 {provenance['totalRows']:,} 行；可用机构 {len(records):,} ID；failed 隔离 {provenance['failedRows']} 行。\n"
        f"工商原件 {provenance['registrySourceRows']:,} 行；有效代码 {provenance['registryUniqueCodes']:,}；缺码 {provenance['registryMissingCodes']:,}；无效码 {provenance['registryInvalidCodes']}。\n\n"
        "| 对应状态 | 机构数 |\n| --- | ---: |\n" + "".join(f"| {label} | {states.get(state, 0):,} |\n" for state, label in STATE_LABELS.items()) +
        f"\n正文提取到运营主体线索的机构 {summary['operatorMentionInstitutionCount']} 家，其中 {summary['operatorMatchedInstitutionCount']} 家命中本批有效登记主体。此数与上表重合，不可相加。\n\n"
        "## 对应含义\n\n"
        "`字段对应主体.csv` 仅表示规范空白/括号后，名称、同省市及地址逐字段一致；城市缺失的省直管或兵团记录必须同省且地址精确一致才纳入。不是实地核验或当前运营证明。\n\n"
        "`正文运营主体线索.csv` 保存原句、原字段、采集时间和历史/临时/将来限制。机构自身法人、运营者和正文提及代码分别保留角色；不把总公司替换为分公司，不把事业单位或民非强改为企业。\n\n"
        "JSON 中 `selectedCreditCode` 是字段对应的登记身份，`reportedOperatorCodes` 是原资料明示且命中登记库的运营方；`operatingRelationshipVerified` 全为 false，表示未取得独立运营合同或行政备案佐证。一主体可对应多个机构 ID，未强制合并同名记录。\n\n"
        "未命中只表示这两份文件没有找到可用关系，不代表无合法登记主体。缺有效信用代码的工商行继续保留在 `工商代码待核.csv`，同名同地区命中在 `未编码主体候选.csv`。复杂句、名称变更、品牌、投资链和无结构化主体代码的机构仍需补证，程序无法仅凭两表确认全部真实关系。\n\n"
        f"本批工商有效记录覆盖地区：{'、'.join(registry_provinces)}。\n\n"
        "机构保留31省级地区及兵团原始地区问题定位（manifest.sourceInputs.administrativeIssues）；兵团不按第32个省统计。stale 为复用的旧详情，不当作最新采集。\n\n"
        "## 文件与使用\n\n"
        "总表一机构一行；关系明细一机构一主体一行，包含原件、sheet、记录行号与SHA；主体反查可追踪一主体多机构。JSON保留原值，CSV供人工审阅。`待查登记与实体.csv` 仅是去重查询建议，未执行、不承诺补查成功；与身份和运营关系人工复核是两件事。\n\n"
        "来源行号为CSV表头后的逻辑记录序号、XLSX工作表行号；多行简介不能用文本行号定位。完整输入和输出SHA见manifest.json。此次未改原件、未更新公开网站、未购买工商查询。\n").encode("utf-8")
    summary["outputs"] = {name: {"sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)} for name, content in outputs.items()}
    for filename, content in outputs.items():
        atomic_write(output / filename, content)
    atomic_write(output / "manifest.json", json_bytes(summary))
    print(json.dumps({"output": str(output), **{k: v for k, v in summary.items() if k not in {"sourceInputs", "outputs"}}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
