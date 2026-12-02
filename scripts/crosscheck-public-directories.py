"""Cross-check cached public eldercare directory pages against local evidence.

This module is deliberately offline.  It parses already saved HTML and compares
the observed institution heading/address with the local institution and registry
tables.  A source page can provide a subject *lead*, but cannot verify the
current operating relationship without independent evidence.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse

try:
    from lxml import html as lxml_html
except ImportError:  # pragma: no cover - the project already depends on lxml
    lxml_html = None


class ParseError(ValueError):
    """Raised when a cached directory page is not an institution detail page."""


CODE_ALPHABET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
CODE_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
PROVINCES = (
    "北京市", "天津市", "河北省", "山西省", "内蒙古自治区", "辽宁省", "吉林省", "黑龙江省",
    "上海市", "江苏省", "浙江省", "安徽省", "福建省", "江西省", "山东省", "河南省",
    "湖北省", "湖南省", "广东省", "广西壮族自治区", "海南省", "重庆市", "四川省", "贵州省",
    "云南省", "西藏自治区", "陕西省", "甘肃省", "青海省", "宁夏回族自治区", "新疆维吾尔自治区",
)
MUNICIPALITIES = {"北京市", "天津市", "上海市", "重庆市"}
CODE_RE = re.compile(r"(?<![0-9A-Z])[0-9A-Z]{18}(?![0-9A-Z])")
LABELED_CODE_RE = re.compile(r"(?:统一社会信用代码|社会信用代码|统一信用代码|信用代码)\s*[：:]?\s*([0-9A-Z]{18})(?![0-9A-Z])")


def repair_text(value: str) -> str:
    """Repair the common UTF-8-decoded-as-Latin-1 display corruption.

    The conversion is attempted only when the source contains the telltale
    Latin-1 mojibake characters.  Original Chinese text is returned unchanged.
    """
    if not isinstance(value, str) or not value:
        return value
    if not any(ch in value for ch in "ÃÂæçåéèêïðñòóôõö÷øùúûüýþ"):
        return value
    try:
        repaired = value.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
    return repaired if repaired else value


def normalize_text(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", repair_text(str(value))))


def normalize_name(value) -> str:
    return re.sub(r"[\s·•,，。；;、()（）\[\]【】\-—_]+", "", normalize_text(value))


def normalize_address(value) -> str:
    return re.sub(r"(?:地址|详细地址)\s*[：:]?", "", normalize_text(value))


def valid_credit_code(value: str | None) -> bool:
    if not isinstance(value, str):
        return False
    value = normalize_text(value).upper()
    if len(value) != 18 or value == "0" * 18 or any(c not in CODE_ALPHABET for c in value):
        return False
    total = sum(CODE_ALPHABET.index(c) * weight for c, weight in zip(value[:17], CODE_WEIGHTS))
    return value[-1] == CODE_ALPHABET[(31 - total % 31) % 31]


def _text_content(node) -> str:
    return " ".join(piece.strip() for piece in node.itertext() if piece.strip())


def _element_text(node) -> str:
    return normalize_text(_text_content(node))


def _class_contains(class_name: str) -> str:
    """Return an XPath predicate for a token or substring in @class."""
    token = f"contains(concat(' ', normalize-space(@class), ' '), ' {class_name} ')"
    substring = f"contains(@class, '{class_name}')"
    return f"({token} or {substring})"


def _find_heading(root):
    selectors = (
        ".//h1",
        ".//h2",
        ".//h3",
        f".//*[{_class_contains('title')}]",
        f".//*[{_class_contains('name')}]",
    )
    for selector in selectors:
        for node in root.xpath(selector):
            value = _element_text(node)
            if value and len(value) <= 180:
                return value
    raise ParseError("institution detail page has no institution heading")


def _region(address: str) -> tuple[str | None, str | None]:
    value = normalize_text(address)
    province = next((item for item in PROVINCES if item in value), None)
    if province in MUNICIPALITIES:
        return province, province
    city = None
    if province:
        tail = value[value.find(province) + len(province):]
        city_match = re.search(r"[^省自治区]{1,12}市", tail)
        city = city_match.group(0) if city_match else None
    else:
        city_match = re.search(r"[\u4e00-\u9fff]{2,12}市", value)
        city = city_match.group(0) if city_match else None
    return province, city


def _city_key(value: str | None) -> str:
    value = normalize_text(value)
    return value[:-1] if value.endswith("市") else value


def parse_detail(source_html: str | bytes, source_url: str) -> dict:
    """Parse one cached detail page while retaining raw claims and provenance."""
    if lxml_html is None:
        raise RuntimeError("lxml is required to parse cached directory HTML")
    try:
        root = lxml_html.fromstring(source_html)
    except (TypeError, ValueError, lxml_html.ParserError) as error:
        raise ParseError("invalid detail HTML") from error
    # Restrict extraction to the main content.  Footers, recommendation cards,
    # navigation and customer-service blocks must never create a subject lead.
    main_nodes = root.xpath("self::main | .//main")
    main = main_nodes[0] if main_nodes else root
    excluded_classes = " or ".join(
        _class_contains(value) for value in ("related", "recommend", "footer")
    )
    excluded_nodes = (
        ".//footer | .//aside | .//nav | .//script | .//style | "
        f".//*[{excluded_classes}]"
    )
    for node in list(main.xpath(excluded_nodes)):
        parent = node.getparent()
        if parent is not None:
            parent.remove(node)
    heading = _find_heading(main)
    body_text = _element_text(main)
    field_claims: dict[str, list[str]] = {}
    for dl in main.xpath(".//dl"):
        terms = dl.xpath(".//dt")
        for term in terms:
            key = _element_text(term)
            if not key:
                continue
            sibling = term.getnext()
            while sibling is not None and sibling.tag not in {"dd", "dt"}:
                sibling = sibling.getnext()
            if sibling is not None and sibling.tag == "dd":
                claim = _element_text(sibling)
                if claim:
                    field_claims.setdefault(key, []).append(claim)
    address = ""
    for key, values in field_claims.items():
        if key in {"地址", "详细地址", "机构地址"} and values:
            address = values[0]
            break
    if not address:
        address_nodes = main.xpath("//*[contains(normalize-space(text()), '地址')]")
        for node in address_nodes:
            value = _element_text(node)
            if value and len(value) > 2:
                address = value
                break
    province, city = _region(address)
    labeled_codes = []
    for match in LABELED_CODE_RE.finditer(body_text.upper()):
        code = match.group(1)
        if valid_credit_code(code) and code not in labeled_codes:
            labeled_codes.append(code)
    return {
        "sourceUrl": source_url,
        "sourceHost": urlparse(source_url).netloc,
        "institutionName": heading,
        "address": address,
        "province": province,
        "city": city,
        "bodyText": body_text,
        "fieldClaims": field_claims,
        "labeledCreditCodes": labeled_codes,
    }


def _is_explicit_negative(prefix: str) -> bool:
    return bool(re.search(r"(?:并非|不是|并不是|未由|不由|没有由|不再由|非由)\s*$", prefix))


def _lead_for_occurrence(observed: dict, registry: dict, start: int, end: int) -> dict | None:
    body = observed["bodyText"]
    prefix = body[max(0, start - 80):start]
    suffix = body[end:min(len(body), end + 90)]
    if _is_explicit_negative(prefix):
        return None
    compact_prefix = normalize_text(prefix)
    compact_suffix = normalize_text(suffix)
    # 详情正文通常以中文句号或逗号收尾，标点不应改变角色判断。
    if re.search(r"(?:投资建设|投资|出资|建设)[。.!！?？；;,，、)]*$", compact_suffix):
        role = "investor"
    elif re.search(r"(?:运营|营运|经营|管理|承接运营|运营主体|负责运营)", compact_suffix):
        role = "source_reported_operator"
    else:
        return None
    if re.search(r"(?:计划|拟|将|准备)由\s*$", compact_prefix):
        qualification = "planned_or_future"
    elif re.search(r"(?:曾|原|过去|历史上)由\s*$", compact_prefix) or re.search(r"(?:截至|历史)", prefix):
        qualification = "historical_or_time_limited"
    else:
        qualification = "unspecified"
    quote = body[max(0, start - 45):min(len(body), end + 70)]
    return {
        "creditCode": registry.get("creditCode"),
        "subjectName": registry.get("name"),
        "role": role,
        "timeQualification": qualification,
        "quote": quote,
        "sourceUrl": observed["sourceUrl"],
        "operatingRelationshipVerified": False,
    }


def _subject_leads(observed: dict, registry_rows: list[dict]) -> list[dict]:
    body = observed["bodyText"]
    leads = []
    seen = set()
    for row in registry_rows:
        name = normalize_text(row.get("name"))
        if not name:
            continue
        for match in re.finditer(re.escape(name), body, flags=re.IGNORECASE):
            lead = _lead_for_occurrence(observed, row, match.start(), match.end())
            if lead:
                key = (lead["creditCode"], lead["role"], lead["timeQualification"], lead["quote"])
                if key not in seen:
                    leads.append(lead)
                    seen.add(key)
    for code in observed.get("labeledCreditCodes", []):
        row = next((item for item in registry_rows if normalize_text(item.get("creditCode")) == code), None)
        if row is None:
            continue
        if not any(item.get("creditCode") == code for item in leads):
            leads.append({"creditCode": code, "subjectName": row.get("name"), "role": "credit_code_mentioned",
                          "timeQualification": "unspecified", "quote": next((body[max(0, m.start() - 20):m.end() + 20] for m in LABELED_CODE_RE.finditer(body) if m.group(1) == code), code),
                          "sourceUrl": observed["sourceUrl"], "operatingRelationshipVerified": False})
    return leads


def _same_region(observed: dict, institution: dict) -> bool:
    source_province, source_city = observed.get("province"), observed.get("city")
    if source_province and institution.get("province") and source_province != institution.get("province"):
        return False
    if source_city and institution.get("city") and _city_key(source_city) != _city_key(institution.get("city")):
        return False
    return True


def _institution_links(observed: dict, institutions: list[dict]) -> list[dict]:
    observed_name = normalize_name(observed.get("institutionName"))
    observed_address = normalize_address(observed.get("address"))
    if not observed_name:
        return []
    candidates = []
    for row in institutions:
        if normalize_name(row.get("institutionName") or row.get("name")) != observed_name:
            continue
        if not _same_region(observed, row):
            continue
        row_address = normalize_address(row.get("address"))
        exact_address = bool(observed_address and row_address and (observed_address == row_address or observed_address in row_address or row_address in observed_address))
        broad_region = not observed_address or len(observed_address) < 8 or observed_address in {normalize_text(row.get("province")), normalize_text(row.get("city"))}
        if not exact_address and not broad_region:
            continue
        candidates.append((row, exact_address))
    ambiguous = len(candidates) > 1
    return [{"institutionId": row.get("institutionId") or row.get("id"),
             "institutionName": row.get("institutionName") or row.get("name"),
             "sourceUrl": observed["sourceUrl"],
             "matchTypes": (["name", "region", "address"] if exact else ["name", "region"]),
             "ambiguous": ambiguous}
            for row, exact in candidates]


class DirectoryCrosschecker:
    """Cross-check one parsed observation against local institution/registry rows."""

    def __init__(self, institutions: list[dict], registry: list[dict]):
        self.institutions = institutions
        self.registry = [row for row in registry if valid_credit_code(row.get("creditCode"))]

    def crosscheck(self, observed: dict) -> dict:
        return {"sourceUrl": observed["sourceUrl"],
                "institutionLinks": _institution_links(observed, self.institutions),
                "subjectLeads": _subject_leads(observed, self.registry),
                "parseStatus": "ok"}


def _read_json_rows(path: Path) -> list[dict]:
    if path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(value, list):
        return value
    for key in ("records", "institutions", "subjects", "rows"):
        if isinstance(value.get(key), list):
            return value[key]
    raise ValueError(f"JSON input has no row array: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path, required=True, help="JSON/JSONL rows with html and sourceUrl")
    parser.add_argument("--institutions", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    institutions = _read_json_rows(args.institutions)
    registry = _read_json_rows(args.registry)
    checker = DirectoryCrosschecker(institutions, registry)
    observations, links, leads, failures = [], [], [], []
    for number, page in enumerate(_read_json_rows(args.pages), 1):
        try:
            html = page.get("html") or page.get("htmlText") or page.get("body")
            url = page.get("sourceUrl") or page.get("url")
            observed = parse_detail(html, url)
            result = checker.crosscheck(observed)
        except (ParseError, TypeError, ValueError) as error:
            failures.append({"rowNumber": number, "sourceUrl": page.get("sourceUrl") or page.get("url"), "error": str(error)})
            continue
        observations.append({**observed, "sha256": hashlib.sha256((html.encode("utf-8") if isinstance(html, str) else html)).hexdigest()})
        links.extend(result["institutionLinks"])
        leads.extend(result["subjectLeads"])
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "observations.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in observations), encoding="utf-8")
    (args.output / "institution-links.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in links), encoding="utf-8")
    (args.output / "subject-leads.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in leads), encoding="utf-8")
    (args.output / "failures.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in failures), encoding="utf-8")
    summary = {"schemaVersion": 1, "pages": len(observations), "institutionLinks": len(links), "subjectLeads": len(leads), "parseFailures": len(failures), "networkRequests": 0, "operatingRelationshipVerified": 0}
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), **summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
