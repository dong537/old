"""Project the trusted commercial-registry subset of the eldercare master table.

Only facilities whose registration channel is 工商 (market regulation) and whose
18-character unified social credit code is confirmed by two independent sources are
published. Records with a confirmed code but no registry profile are kept as a
separate, clearly labelled tier so the page never implies a profile that does not
exist. Contact numbers, e-mail addresses and private workbook identifiers never
leave the master table.

The projection is deterministic: re-running it against the same locked master table
must reproduce byte-identical public JSON.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT / "data/private/verified-subjects/master_org_v333_final.csv"
DEFAULT_WITHHOLD_LIST = ROOT / "data/private/registration_status_all235.csv"
OUTPUT_DIR = ROOT / "public/data/verified-subjects"
AUDIT_PATH = ROOT / "data/private/generated/verified-subjects-audit.json"

DATASET = "verified-subjects"
REGISTRY_TYPE = "工商"
EVIDENCE_GATE = "双源印证"
EXPORTED_AT = "2026-12-06"
CHUNK_SIZE = 100
MISSING_CITY = "地市未标"
REDACTED = "[已遮蔽]"

# Rows whose code is confirmed twice but whose subject identity was rejected by the
# adoption gate (name conflict on the same code, or similarity-only inference).
EXCLUDED_BASIS_PREFIXES = ("C4", "D1")
# Rows whose code is confirmed by sources outside the commercial pool: the facility
# naming itself, a county filing list, or a same-name identity conflict.
CODE_ONLY_BASIS_PREFIXES = ("未命中", "名称精确同名", "G ", "C2")
VERIFIED_LEVELS = frozenset(("A", "B", "C", "K0", "K1"))

PROVINCE_NAMES = {
    "上海": "上海市", "云南": "云南省", "内蒙古": "内蒙古自治区", "北京": "北京市",
    "吉林": "吉林省", "四川": "四川省", "天津": "天津市", "宁夏": "宁夏回族自治区",
    "安徽": "安徽省", "山东": "山东省", "山西": "山西省", "广东": "广东省",
    "广西": "广西壮族自治区", "新疆": "新疆维吾尔自治区", "江苏": "江苏省",
    "江西": "江西省", "河北": "河北省", "河南": "河南省", "浙江": "浙江省",
    "海南": "海南省", "湖北": "湖北省", "湖南": "湖南省", "甘肃": "甘肃省",
    "福建": "福建省", "贵州": "贵州省", "辽宁": "辽宁省", "重庆": "重庆市",
    "陕西": "陕西省", "青海": "青海省", "黑龙江": "黑龙江省",
}

CODE_PATTERN = re.compile(r"[0-9A-Z]{18}\Z")
CODE_ALPHABET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
CODE_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
DECIMAL_PATTERN = re.compile(r"\d+(?:\.\d+)?\Z")
PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:(?:\+86|0086)[\s-]*)?1[3-9](?:[\s-]*\d){9}(?!\d)"
    r"|(?<!\d)0\d{2,3}[-\s]?\d{7,8}(?!\d)"
)
EMAIL_PATTERN = re.compile(r"[\w.%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
CONTROL_PATTERN = re.compile(r"[\u0000-\u001f\u007f]")

TRUST_VERIFIED = "verified"
TRUST_CODE_ONLY = "code-only"

SOURCE_FIELDS = (
    "org_id", "org_name_norm", "address", "beds_total", "reg_type", "evidence_level",
    "subject_code_final", "映射主体名", "工商状态", "法定代表人", "注册资本万元",
    "成立日期", "注册地址", "参保人数", "所属行业", "主体类型", "映射等级",
    "判定依据", "地理一致性", "province_c", "city_c", "district_c",
    "province_g", "city_g", "district_g",
)

# Values that leaked a registering bureau instead of a city name; they carry no geography.
JUNK_CITY_PATTERN = re.compile(r"(?:局|委|政府|办公室)\Z")


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            + "\n").encode("utf-8")


def slug(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def text(value: object, max_length: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned or cleaned in {"-", "--", "—", "nan", "None"}:
        return None
    cleaned = CONTROL_PATTERN.sub("", cleaned)
    if not cleaned:
        return None
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return decimate(cleaned)


def decimate(value: str) -> str:
    """Replace direct contact details; public records never carry reachable contacts."""
    value = PHONE_PATTERN.sub(REDACTED, value)
    return EMAIL_PATTERN.sub(REDACTED, value)


def number(value: object, integer: bool) -> int | float | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not DECIMAL_PATTERN.match(cleaned):
        return None
    parsed = float(cleaned)
    if integer:
        return int(parsed) if parsed == int(parsed) else None
    return parsed


def day(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not DATE_PATTERN.match(cleaned):
        return None
    return cleaned


def code_checksum_ok(code: str) -> bool:
    """GB 32100 check digit. A published code must be internally consistent, not just
    repeated by two sources."""
    if not CODE_PATTERN.match(code) or any(char not in CODE_ALPHABET for char in code[:17]):
        return False
    total = sum(CODE_ALPHABET.index(char) * weight for char, weight in zip(code[:17], CODE_WEIGHTS))
    return CODE_ALPHABET[(31 - total % 31) % 31] == code[17]


def classify(row: dict[str, str]) -> tuple[str, str] | None:
    """Return (trust, reason) for a publishable row, or None when it must be withheld."""
    code = (row.get("subject_code_final") or "").strip()
    if not code_checksum_ok(code):
        return None
    if (row.get("evidence_level") or "") != EVIDENCE_GATE:
        return None
    basis = (row.get("判定依据") or "").strip()
    if basis.startswith(EXCLUDED_BASIS_PREFIXES):
        return None
    level = (row.get("映射等级") or "").strip()
    subject_name = text(row.get("映射主体名"))
    if subject_name and level in VERIFIED_LEVELS:
        return TRUST_VERIFIED, basis
    if basis.startswith(CODE_ONLY_BASIS_PREFIXES) or (subject_name and level):
        return TRUST_CODE_ONLY, basis
    return None


def load_withheld_codes(path: Path | None) -> set[str]:
    """Credit codes that the project keeps private must never reach public JSON.

    The publish scanner treats every code in the private registration workbook as a
    withheld identifier, so the projection has to drop them before export.
    """
    if path is None or not path.is_file():
        return set()
    codes: set[str] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            code = (row.get("统一社会信用代码") or "").strip()
            if CODE_PATTERN.match(code):
                codes.add(code)
    return codes


def build(source: Path, withhold_list: Path | None = None) -> tuple[dict[str, bytes], dict[str, object]]:
    digest = hashlib.sha256()
    total_bytes = 0
    with source.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
            total_bytes += len(block)

    records: list[dict[str, object]] = []
    rejected: Counter[str] = Counter()
    withheld_codes = load_withheld_codes(withhold_list)
    withheld_private = 0
    total_rows = 0
    source_ids: dict[str, int] = {}

    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [field for field in SOURCE_FIELDS if field not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("master table is missing columns: " + ", ".join(missing))
        for row_number, row in enumerate(reader, start=2):
            total_rows += 1
            if (row.get("reg_type") or "").strip() != REGISTRY_TYPE:
                continue
            verdict = classify(row)
            if verdict is None:
                basis = (row.get("判定依据") or "").strip()
                rejected[basis.split(" ")[0] if basis else "(空)"] += 1
                continue
            trust, basis = verdict
            org_id = (row.get("org_id") or "").strip()
            if (row.get("subject_code_final") or "").strip() in withheld_codes:
                withheld_private += 1
                continue
            if org_id in source_ids:
                raise ValueError("duplicate org_id in master table: " + org_id)
            source_ids[org_id] = row_number

            province_short = text(row.get("province_c"), 20)
            province = (text(row.get("province_g"), 20)
                        or (PROVINCE_NAMES.get(province_short) if province_short else None))
            if province is None or province not in PROVINCE_NAMES.values():
                raise ValueError("unmapped province for org_id " + org_id + ": " + repr(province_short))

            record = {
                "id": "vs-" + slug(org_id),
                "rowNumber": row_number,
                "name": text(row.get("org_name_norm"), 120),
                "province": province,
                "city": text(row.get("city_g"), 60) or text(row.get("city_c"), 60),
                "district": text(row.get("district_g"), 60) or text(row.get("district_c"), 60),
                "creditCode": (row.get("subject_code_final") or "").strip(),
                "trust": trust,
                "subjectName": text(row.get("映射主体名"), 120) if trust == TRUST_VERIFIED else None,
                "subjectType": text(row.get("主体类型"), 60) if trust == TRUST_VERIFIED else None,
                "registrationStatus": text(row.get("工商状态"), 40) if trust == TRUST_VERIFIED else None,
                "legalRepresentative": text(row.get("法定代表人"), 60) if trust == TRUST_VERIFIED else None,
                "registeredCapitalWan": number(row.get("注册资本万元"), integer=False) if trust == TRUST_VERIFIED else None,
                "establishedAt": day(row.get("成立日期")) if trust == TRUST_VERIFIED else None,
                "registeredAddress": text(row.get("注册地址"), 200) if trust == TRUST_VERIFIED else None,
                "insuredPersons": number(row.get("参保人数"), integer=True) if trust == TRUST_VERIFIED else None,
                "matchLevel": text(row.get("映射等级"), 8),
                "matchBasis": text(basis, 160),
                "geoConsistency": text(row.get("地理一致性"), 30),
                "bedsTotal": number(row.get("beds_total"), integer=True),
                "facilityAddress": text(row.get("address"), 200),
            }
            if record["name"] is None or record["matchBasis"] is None:
                raise ValueError("record without name or basis: org_id " + org_id)
            records.append(record)

    ids = [str(record["id"]) for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError("generated record ids are not unique")

    # Some sources store the short city form (东莞) beside the full form (东莞市) for the
    # same prefecture. Prefer the full form when both appear, and drop values that leaked
    # a registering bureau instead of a place name.
    raw_cities = {str(record["city"]) for record in records if record["city"]}
    canonical: dict[str, str] = {}
    for name in raw_cities:
        if JUNK_CITY_PATTERN.search(name):
            canonical[name] = MISSING_CITY
            continue
        for suffix in ("市", "地区", "盟", "自治州"):
            if name + suffix in raw_cities:
                canonical[name] = name + suffix
                break
        else:
            canonical[name] = name
    for record in records:
        record["city"] = canonical.get(str(record["city"]), MISSING_CITY)

    records.sort(key=lambda item: (str(item["province"]), str(item["city"]),
                                   str(item["name"]), str(item["id"])))

    grouped: dict[str, dict[str, list[dict[str, object]]]] = defaultdict(lambda: defaultdict(list))
    for record in records:
        grouped[str(record["province"])][str(record["city"])].append(record)

    outputs: dict[str, bytes] = {}
    provinces: list[dict[str, object]] = []
    for province_name in sorted(grouped):
        province_slug = "p-" + slug(province_name)
        cities: list[dict[str, object]] = []
        for city_name in sorted(grouped[province_name]):
            city_records = grouped[province_name][city_name]
            city_slug = "c-" + slug(city_name)
            folder = f"{province_slug}/{city_slug}"
            index_records = []
            chunks: list[list[dict[str, object]]] = []
            for offset in range(0, len(city_records), CHUNK_SIZE):
                chunk_name = f"chunk-{offset // CHUNK_SIZE + 1:03d}.v1.json"
                chunks.append(city_records[offset:offset + CHUNK_SIZE])
                for record in city_records[offset:offset + CHUNK_SIZE]:
                    index_records.append({
                        "id": record["id"],
                        "rowNumber": record["rowNumber"],
                        "name": record["name"],
                        "district": record["district"],
                        "creditCode": record["creditCode"],
                        "trust": record["trust"],
                        "chunk": chunk_name,
                    })
            verified = sum(1 for record in city_records if record["trust"] == TRUST_VERIFIED)
            cities.append({
                "slug": city_slug,
                "name": city_name,
                "count": len(city_records),
                "verifiedCount": verified,
                "codeOnlyCount": len(city_records) - verified,
                "indexPath": folder + "/index.v1.json",
            })
            outputs[f"{folder}/index.v1.json"] = json_bytes({
                "schemaVersion": 1,
                "provinceSlug": province_slug,
                "citySlug": city_slug,
                "records": index_records,
            })
            for position, chunk in enumerate(chunks, start=1):
                outputs[f"{folder}/chunk-{position:03d}.v1.json"] = json_bytes({
                    "schemaVersion": 1,
                    "provinceSlug": province_slug,
                    "citySlug": city_slug,
                    "records": chunk,
                })
        verified = sum(1 for record in records if record["province"] == province_name
                       and record["trust"] == TRUST_VERIFIED)
        provinces.append({
            "slug": province_slug,
            "name": province_name,
            "count": sum(city["count"] for city in cities),
            "verifiedCount": verified,
            "codeOnlyCount": sum(city["count"] for city in cities) - verified,
            "cities": cities,
        })

    verified_total = sum(1 for record in records if record["trust"] == TRUST_VERIFIED)
    snapshot_seed = {
        "dataset": DATASET,
        "sourceSha256": digest.hexdigest(),
        "rowCount": len(records),
        "provinceCount": len(provinces),
    }
    snapshot_id = "v1-" + hashlib.sha256(
        json.dumps(snapshot_seed, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]

    for name, payload in list(outputs.items()):
        data = json.loads(payload)
        data["snapshotId"] = snapshot_id
        outputs[name] = json_bytes(data)

    manifest = {
        "schemaVersion": 1,
        "dataset": DATASET,
        "snapshotId": snapshot_id,
        "exportedAt": EXPORTED_AT,
        "registryType": REGISTRY_TYPE,
        "evidenceGate": EVIDENCE_GATE,
        "rowCount": len(records),
        "verifiedCount": verified_total,
        "codeOnlyCount": len(records) - verified_total,
        "withheldCount": sum(rejected.values()) + withheld_private,
        "source": {
            "id": "eldercare-master-v333",
            "filename": source.name,
            "sha256": digest.hexdigest(),
            "bytes": total_bytes,
            "rowCount": total_rows,
            "asOf": "2026-12-06",
        },
        "provinces": provinces,
    }
    outputs["manifest.v1.json"] = json_bytes(manifest)

    audit = {
        "dataset": DATASET,
        "snapshotId": snapshot_id,
        "rowCount": len(records),
        "verifiedCount": verified_total,
        "codeOnlyCount": len(records) - verified_total,
        "withheldCount": sum(rejected.values()) + withheld_private,
        "withheldPrivateCodeCount": withheld_private,
        "withheldByBasis": dict(sorted(rejected.items())),
        "provinceCount": len(provinces),
        "cityCount": sum(len(province["cities"]) for province in provinces),
        "fileCount": len(outputs),
        "totalBytes": sum(len(payload) for payload in outputs.values()),
    }
    return outputs, audit


def write_outputs(outputs: dict[str, bytes], target: Path, check: bool) -> None:
    """Publish the projection and drop files that no longer belong to it."""
    if check:
        expected = {path.relative_to(target).as_posix() for path in target.rglob("*.json")}
        produced = set(outputs)
        if expected != produced:
            raise ValueError("published verified-subject file set differs: missing "
                             + str(sorted(produced - expected)) + " stale " + str(sorted(expected - produced)))
        for name, payload in outputs.items():
            if (target / name).read_bytes() != payload:
                raise ValueError("published verified-subject file differs: " + name)
        return
    target.mkdir(parents=True, exist_ok=True)
    existing = {path.relative_to(target).as_posix() for path in target.rglob("*.json")}
    for name, payload in outputs.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    for name in sorted(existing - set(outputs)):
        (target / name).unlink()
    print(f"wrote {len(outputs)} files, removed {len(existing - set(outputs))} stale files")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                        help="locked master table CSV")
    parser.add_argument("--check", action="store_true",
                        help="compare published JSON with the locked master table")
    parser.add_argument("--withhold-list", type=Path, default=DEFAULT_WITHHOLD_LIST,
                        help="private workbook whose credit codes must never be published")
    parser.add_argument("--out", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    if not args.source.is_file():
        raise SystemExit("locked master table not found: " + str(args.source))
    outputs, audit = build(args.source, args.withhold_list)
    write_outputs(outputs, args.out, check=args.check)
    if not args.check:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        AUDIT_PATH.write_bytes(json_bytes(audit))
    action = "Checked" if args.check else "Wrote"
    print(f"{action} {audit['fileCount']} public JSON files, {audit['totalBytes']} bytes, "
          f"{audit['rowCount']} records ({audit['verifiedCount']} verified, "
          f"{audit['codeOnlyCount']} code-only), {audit['withheldCount']} withheld, "
          f"{audit['provinceCount']} provinces / {audit['cityCount']} city groups")


if __name__ == "__main__":
    main()
