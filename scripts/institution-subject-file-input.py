"""Stream original institution CSV and QCC workbooks into matching-only inputs."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import re
import unicodedata
import warnings
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def _module(filename: str):
    spec = importlib.util.spec_from_file_location(filename.replace("-", "_"), ROOT / "scripts" / filename)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load existing source contract: {filename}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_export = _module("export-yanglao-snapshot.py")
_qcc = _module("build-qcc-national.py")
PROVINCE_BY_PREFIX = {
    "11": "北京市", "12": "天津市", "13": "河北省", "14": "山西省",
    "15": "内蒙古自治区", "21": "辽宁省", "22": "吉林省", "23": "黑龙江省",
    "31": "上海市", "32": "江苏省", "33": "浙江省", "34": "安徽省",
    "35": "福建省", "36": "江西省", "37": "山东省", "41": "河南省",
    "42": "湖北省", "43": "湖南省", "44": "广东省", "45": "广西壮族自治区",
    "46": "海南省", "50": "重庆市", "51": "四川省", "52": "贵州省",
    "53": "云南省", "54": "西藏自治区", "61": "陕西省", "62": "甘肃省",
    "63": "青海省", "64": "宁夏回族自治区", "65": "新疆维吾尔自治区",
}
MUNICIPALITIES = frozenset(("北京市", "天津市", "上海市", "重庆市"))
DIRECT_COUNTY_PREFIXES = frozenset(("4190", "4290", "4690", "6590"))
BODY_FIELDS = ("intro", "service_detail", "service_team", "service_radius_explain")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _text(value: object, label: str, *, required: bool = False) -> str | None:
    if value is None or isinstance(value, str) and not value.strip():
        if required:
            raise ValueError(f"missing {label}")
        return None
    if not isinstance(value, str):
        raise ValueError(f"invalid {label}")
    return value.strip()


def _institution_location(area: str, area_code: str) -> tuple[str, str, str | None, str | None]:
    normalized = unicodedata.normalize("NFKC", area).strip()
    if normalized.startswith("新疆生产建设兵团"):
        return ("新疆维吾尔自治区", "", normalized[len("新疆生产建设兵团"):] or None,
                "xpccAdministrativeArea")
    province = next((name for name in PROVINCE_BY_PREFIX.values() if normalized.startswith(name)), None)
    if province is None:
        raise ValueError(f"cannot identify province from institution area: {area}")
    remainder = normalized[len(province):]
    if province in MUNICIPALITIES:
        return province, province, remainder or None, None
    if area_code[:2] == "66":
        return province, "", remainder or None, "xpccAdministrativeArea"
    if (area_code[:4] in DIRECT_COUNTY_PREFIXES or
            remainder.startswith(("省直辖", "自治区直辖"))):
        return province, "", remainder or None, "provinceAdministeredCounty"
    if area_code[2:6] == "0000":
        return province, "", remainder or None, "cityUnresolved"
    city = re.match(r"^(.+?(?:自治州|地区|盟|市))", remainder)
    if city is None:
        return province, "", remainder or None, "cityUnresolved"
    return province, city.group(1), remainder[len(city.group(1)):] or None, None


def _read_institutions(path: Path, provenance: dict) -> list[dict]:
    source_sha = _sha256(path)
    source_path = str(path)
    institutions = []
    by_id: dict[str, dict] = {}
    seen: dict[str, tuple[tuple[str, ...], int]] = {}
    statuses: Counter[str] = Counter()
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != _export.COLUMNS:
            raise ValueError(f"institution CSV headers differ from the 52-column contract: {path}")
        for row_number, row in enumerate(reader, start=2):
            provenance["totalRows"] += 1
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"institution CSV row width differs: {path} row {row_number}")
            identifier = _text(row["org_id"], f"institution ID at {path} row {row_number}", required=True)
            status = row["status"]
            if status not in {"ok", "stale", "failed"}:
                raise ValueError(f"invalid institution status at {path} row {row_number}")
            statuses[status] += 1
            values = tuple(row[column] for column in _export.COLUMNS)
            previous = seen.get(identifier)
            if previous is not None and values != previous[0]:
                raise ValueError(f"conflicting duplicate institution ID {identifier}: rows {previous[1]} and {row_number}")
            if previous is None:
                seen[identifier] = values, row_number
            else:
                provenance["duplicateRows"] += 1
            if status == "failed":
                provenance["failedRows"] += 1
                provenance["failedInstitutions"].append({
                    "id": identifier, "name": row["name"], "area": row["area"],
                    "address": row["address"], "rowNumber": row_number, "status": status,
                })
                continue
            if previous is not None:
                by_id[identifier]["sourceRows"].append(row_number)
                continue
            name = _text(row["name"], f"institution name at {path} row {row_number}", required=True)
            province, city, district, issue = _institution_location(row["area"], row["area_code"])
            record = {
                "id": identifier, "name": name, "province": province, "city": city,
                "district": district, "address": _text(row["address"], "institution address"),
                "body": {field: row[field] for field in BODY_FIELDS}, "sourceRows": [row_number],
                "evidence": {"kind": "sourceCsv", "path": source_path, "sha256": source_sha,
                             "rowNumber": row_number, "updatedAtLocal": row["updated_at"] or None,
                             "sourcePage": None, "sourceStatus": status},
            }
            if not city:
                provenance["institutionMissingCityRows"] += 1
            if issue:
                provenance["administrativeIssues"].append({
                    "id": identifier, "area": row["area"], "areaCode": row["area_code"],
                    "rowNumber": row_number, "reason": issue,
                })
            institutions.append(record)
            by_id[identifier] = record
    if provenance["totalRows"] == 0:
        raise ValueError(f"empty institution CSV: {path}")
    if _sha256(path) != source_sha:
        raise ValueError(f"institution CSV changed while reading: {path}")
    provenance["uniqueInstitutionIds"] = len(institutions)
    provenance["sourceUniqueInstitutionIds"] = len(seen)
    provenance["statusCounts"] = dict(sorted(statuses.items()))
    provenance["files"].append({"kind": "sourceCsv", "path": source_path, "sha256": source_sha,
                                "rowCount": provenance["totalRows"]})
    return institutions


def _read_registry(path: Path, provenance: dict, registry: list[dict]) -> None:
    source_sha = _sha256(path)
    source_path = str(path)
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Workbook contains no default style")
        workbook = load_workbook(path, read_only=True, data_only=True)
    row_count = 0
    states: Counter[str] = Counter()
    try:
        if len(workbook.worksheets) != 1:
            raise ValueError(f"QCC XLSX sheet count differs: {path}")
        sheet = workbook.active
        sheet.reset_dimensions()
        headers = None
        for row_number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
            if row_number == 1:
                continue
            if row_number == 2:
                _qcc.validate_headers(cells)
                headers = tuple(cells)
                continue
            if headers is None or len(cells) > len(headers):
                raise ValueError(f"QCC XLSX row width differs: {path} row {row_number}")
            row = dict(zip(headers, cells + (None,) * (len(headers) - len(cells))))
            row_count += 1
            code = _qcc.present(row["统一社会信用代码"])
            state = _qcc.code_validity(code)
            if code == "0" * 18:
                state = "invalid_placeholder"
            states[state] += 1
            label = f"{path} row {row_number}"
            province = _text(row["所属省份"], f"QCC province at {label}", required=True)
            if province not in PROVINCE_BY_PREFIX.values():
                raise ValueError(f"unknown QCC province at {label}: {province}")
            city = _text(_qcc.present(row["所属城市"]), f"QCC city at {label}") or ""
            if not city:
                provenance["registryMissingCityRows"] += 1
            record = {
                "name": _text(row["企业名称"], f"QCC subject name at {label}", required=True),
                "province": province, "city": city,
                "district": _text(_qcc.present(row["所属区县"]), f"QCC district at {label}"),
                "address": _text(_qcc.present(row["注册地址"]), f"QCC address at {label}"),
                "subjectType": _text(_qcc.present(row["企业(机构)类型"]), f"QCC subject type at {label}"),
                "registrationStatus": _text(_qcc.present(row["登记状态"]), f"QCC registration status at {label}"),
                "evidence": {"kind": "qccSourceXlsx", "path": source_path, "sha256": source_sha,
                             "sheet": sheet.title, "rowNumber": row_number},
            }
            if state == "valid":
                registry.append({**record, "creditCode": code})
            else:
                provenance["registryCodeIssues"].append({**record, "codeState": state})
        if headers is None or row_count == 0:
            raise ValueError(f"empty QCC XLSX source: {path}")
        sheet_name = sheet.title
    finally:
        workbook.close()
    if _sha256(path) != source_sha:
        raise ValueError(f"QCC XLSX changed while reading: {path}")
    provenance["registrySourceRows"] += row_count
    provenance["registryCodeStateCounts"].update(states)
    provenance["files"].append({"kind": "qccSourceXlsx", "path": source_path, "sha256": source_sha,
        "sheet": sheet_name, "rowCount": row_count, "codeStateCounts": dict(sorted(states.items()))})


def load_files(csv_path: Path, qcc_dir: Path) -> tuple[list[dict], list[dict], dict]:
    csv_path = Path(csv_path).resolve(strict=True)
    qcc_dir = Path(qcc_dir).resolve(strict=True)
    if not qcc_dir.is_dir():
        raise ValueError(f"QCC source directory is not a directory: {qcc_dir}")
    entries = sorted(qcc_dir.glob("*.xlsx"), key=lambda path: path.name)
    source_paths = [path for path in entries if not path.name.startswith("~$")]
    if not source_paths:
        raise ValueError(f"no QCC XLSX sources found: {qcc_dir}")
    provenance = {
        "totalRows": 0, "uniqueInstitutionIds": 0, "failedRows": 0,
        "statusCounts": {}, "duplicateRows": 0, "failedInstitutions": [],
        "institutionMissingCityRows": 0, "administrativeIssues": [],
        "registrySourceRows": 0, "registryValidRows": 0, "registryUniqueCodes": 0,
        "registryMissingCodes": 0, "registryInvalidCodes": 0, "registryMissingCityRows": 0,
        "registryCodeStateCounts": Counter(), "registryCodeIssues": [], "files": [],
        "ignoredSourceEntries": [{"path": str(path), "reason": "excelLockFile"}
                                 for path in entries if path.name.startswith("~$")],
    }
    institutions = _read_institutions(csv_path, provenance)
    registry = []
    for source_path in source_paths:
        _read_registry(source_path, provenance, registry)
    states = provenance["registryCodeStateCounts"]
    provenance["registryValidRows"] = len(registry)
    provenance["registryUniqueCodes"] = len({record["creditCode"] for record in registry})
    provenance["registryMissingCodes"] = states["missing"]
    provenance["registryInvalidCodes"] = sum(count for state, count in states.items()
                                                if state not in {"valid", "missing"})
    provenance["registryCodeStateCounts"] = dict(sorted(states.items()))
    return institutions, registry, provenance
