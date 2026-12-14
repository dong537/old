"""Build public, dated facts from frozen official source observations, offline."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
from html.parser import HTMLParser
from pathlib import Path

if __package__:
    from .guangdong_history_originals import supplemental_original_fields
    from .guangdong_zhaoqing_history import zhaoqing_fields
else:
    from guangdong_history_originals import supplemental_original_fields
    from guangdong_zhaoqing_history import zhaoqing_fields


ROOT = Path(__file__).resolve().parents[1]
FROZEN_PATH = Path("data/private/guangdong-eldercare-source/research-batch15/cleaned/versions/v1-aa3bf6d7cd70aaae/cumulative-roster-candidates.csv")
FROZEN_SHA256 = "487c4d1ae1760c8561edb2fbb033541f27b3796e4a949b3ad8461b49b6f9d5b6"
DONGGUAN_PATH = Path("data/private/guangdong-eldercare-source/research-batch5/pearl/raw/dongguan-2024-07.html")
DONGGUAN_SHA256 = "6a0f6bc4d737862e9895905d86c56cb89dd44e2fde6eb40d22796e4fa52371cb"
CATALOG_PATH = Path("public/data/guangdong-source-records.v1.json")
REFERENCE_MANIFEST_PATH = Path("public/data/qcc-institutions/manifest.v1.json")
OUTPUT_PATH = Path("public/data/guangdong-official-history.v1.json")
SNAPSHOT_ID = "v1-aa3bf6d7cd70aaae-official-history"

TEXT_FIELDS = {
    "address": ("address_as_published", "address"),
    "district": ("district_as_published", "source_district_as_published", "district"),
    "institutionNature": ("institution_nature_as_published",),
    "starLevel": ("star_level_as_published", "star_level"),
    "medicalCareIntegration": ("medical_integration_as_published",),
    "statusAsPublished": ("status_as_published",),
}
FACT_FIELDS = (
    "address", "district", "institutionNature", "starLevel", "medicalCareIntegration",
    "statusAsPublished", "totalBeds", "nursingBeds", "residentCount", "vacantBeds",
    "designatedMedicalInsurance", "creditCode", "filingNumber", "buildingAreaSquareMeters",
)


def text(value: object) -> str | None:
    if value is None:
        return None
    normalized = str(value).replace("\ufeff", "").strip()
    return normalized or None


def integer(value: object) -> int | None:
    normalized = text(value)
    if normalized is None:
        return None
    if not re.fullmatch(r"\d+", normalized):
        raise ValueError(f"Official count is not a nonnegative integer: {normalized!r}")
    return int(normalized)


def first_value(details: dict, keys: tuple[str, ...]) -> str | None:
    return next((value for key in keys if (value := text(details.get(key))) is not None), None)


class _Tables(HTMLParser):
    """Read cells of top-level HTML tables without executing page content."""

    def __init__(self) -> None:
        super().__init__()
        self.depth = 0
        self.tables: list[list[list[str]]] = []
        self.rows: list[list[str]] = []
        self.row: list[str] | None = None
        self.cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows = []
        if self.depth == 1 and tag == "tr":
            self.row = []
        if self.depth == 1 and tag in ("td", "th"):
            self.cell = []

    def handle_data(self, data: str) -> None:
        if self.depth == 1 and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.depth == 1 and tag in ("td", "th") and self.cell is not None:
            if self.row is None:
                raise ValueError("Official table cell has no row")
            self.row.append("".join("".join(self.cell).split()))
            self.cell = None
        if self.depth == 1 and tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        if tag == "table":
            if self.depth == 1:
                self.tables.append(self.rows)
            self.depth -= 1


def dongguan_fields(source_bytes: bytes, records: list[dict]) -> dict[str, dict]:
    if hashlib.sha256(source_bytes).hexdigest() != DONGGUAN_SHA256:
        raise ValueError("Dongguan official source SHA-256 mismatch")
    parser = _Tables()
    parser.feed(source_bytes.decode("utf-8"))
    if not parser.tables or len(parser.tables[0]) != 45:
        raise ValueError("Dongguan official table must contain 43 institution rows")
    rows = parser.tables[0][2:]
    selected = [record for record in records if record["city"] == "东莞"]
    if len(selected) != len(rows):
        raise ValueError("Dongguan source record count changed")
    result = {}
    for sequence, (row, record) in enumerate(zip(rows, selected), 1):
        if len(row) != 15 or row[0] != str(sequence) or row[1] != "".join(record["name"].split()):
            raise ValueError(f"Dongguan official row/name mismatch at sequence {sequence}")
        result[record["id"]] = {
            "sourceSha256": DONGGUAN_SHA256,
            "sourceHashRole": "original-document",
            "sourceRow": f"官方序号 {sequence}",
            "sourceAsOf": "2024 年 7 月",
            "filingNumber": text(row[2]),
            "institutionNature": text(row[3]),
            "creditCode": text(row[5]),
            "address": text(row[6]),
            "totalBeds": integer(row[9]),
            "nursingBeds": integer(row[10]),
            "residentCount": integer(row[11]),
            "vacantBeds": integer(row[12]),
            "medicalCareIntegration": text(row[13]),
            "designatedMedicalInsurance": text(row[14]),
        }
    return result


def normalize_address(value: str | None) -> str | None:
    # Only whitespace and fullwidth ASCII are normalized. Districts are never inferred.
    if value is None:
        return None
    return "".join(chr(ord(char) - 0xFEE0) if 0xFF01 <= ord(char) <= 0xFF5E else char
                   for char in value if not char.isspace()) or None


def associations_for(record: dict, references_by_code: dict[str, list[dict]]) -> list[dict]:
    code = record.get("creditCode")
    if code is None:
        return []
    result = []
    for reference in references_by_code.get(code, []):
        address = normalize_address(reference.get("address"))
        official_address = normalize_address(record.get("address"))
        if address is None:
            address_match, status = "reference-missing", "address-unavailable"
        elif official_address is None:
            address_match, status = "official-missing", "address-unavailable"
        elif address == official_address:
            address_match, status = "match", "verified"
        else:
            address_match, status = "different", "address-different"
        result.append({
            "referenceId": reference["id"], "status": status,
            "creditCodeMatch": "match", "addressMatch": address_match,
        })
    return result


def build_catalog(source_bytes: bytes, qcc_records: list[dict], *, root: Path = ROOT) -> dict:
    catalog = json.loads((root / CATALOG_PATH).read_text(encoding="utf-8"))
    frozen = (root / FROZEN_PATH).read_bytes()
    if hashlib.sha256(frozen).hexdigest() != FROZEN_SHA256:
        raise ValueError("Frozen province source SHA-256 mismatch")
    approved = {(r["city"], r["sourceUrl"], r["evidenceType"]) for r in catalog["records"]}
    rows = [row for row in csv.DictReader(io.StringIO(frozen.decode("utf-8-sig")))
            if (row["city"], row["source_url"], row["evidence_type"]) in approved]
    if len(rows) != len(catalog["records"]):
        raise ValueError("Frozen/public province row count mismatch")
    restored = dongguan_fields(source_bytes, catalog["records"])
    restored.update(supplemental_original_fields(root, catalog["records"], rows))
    restored.update(zhaoqing_fields(root, catalog["records"], rows))
    references_by_code: dict[str, list[dict]] = {}
    for reference in qcc_records:
        if (reference.get("codeStatus") == "valid" and reference.get("creditCode")
                and reference.get("sourceFields", {}).get("省份") in (None, "广东省")
                and reference.get("region", "").startswith("广东省")):
            references_by_code.setdefault(reference["creditCode"], []).append(reference)
    records = []
    for row, source_record in zip(rows, catalog["records"]):
        if row["institution_name"] != source_record["name"] or row["city"] != source_record["city"]:
            raise ValueError(f"Frozen/public province identity mismatch: {source_record['id']}")
        details = json.loads(row["details"])
        facts = {field: None for field in FACT_FIELDS}
        facts.update({field: first_value(details, keys) for field, keys in TEXT_FIELDS.items()})
        facts["totalBeds"] = integer(first_value(details, ("beds_as_published", "beds")))
        record = {
            "recordId": source_record["id"], "name": source_record["name"], "city": source_record["city"],
            "sourceUrl": source_record["sourceUrl"], "sourceTitle": source_record["evidenceType"],
            "sourcePublishedAt": source_record["sourcePublishedAt"], "sourceAsOf": source_record["sourceAsOf"],
            "sourceSha256": details.get("source_sha256") or FROZEN_SHA256,
            "sourceHashRole": "original-document" if details.get("source_sha256") else "frozen-projection",
            "sourceRow": str(details.get("source_row", details.get("source_row_number", "冻结来源条目 " + source_record["id"]))),
            **facts, **restored.get(source_record["id"], {}),
        }
        if not any(record[field] is not None for field in FACT_FIELDS):
            continue
        record["associations"] = associations_for(record, references_by_code)
        records.append(record)
    return {
        "schemaVersion": 1, "snapshotId": SNAPSHOT_ID, "sourceSnapshotId": catalog["snapshotId"],
        "referenceSnapshotId": json.loads((root / REFERENCE_MANIFEST_PATH).read_text(encoding="utf-8"))["snapshotId"],
        "records": records,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    references = []
    manifest = json.loads((ROOT / REFERENCE_MANIFEST_PATH).read_text(encoding="utf-8"))
    reference_snapshot = manifest["snapshotId"]
    guangdong = next(province for province in manifest["provinces"] if province["name"] == "广东省")
    for chunk in sorted((ROOT / "public/data/qcc-institutions" / guangdong["slug"]).glob("*/chunk-*.v1.json")):
        value = json.loads(chunk.read_text(encoding="utf-8"))
        if value["snapshotId"] != reference_snapshot or value["provinceSlug"] != guangdong["slug"]:
            raise ValueError(f"Reference chunk snapshot mismatch: {chunk.name}")
        references.extend(value["records"])
    catalog = build_catalog((ROOT / DONGGUAN_PATH).read_bytes(), references)
    output = json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if (ROOT / OUTPUT_PATH).read_text(encoding="utf-8") != output:
            raise ValueError("Public historical facts differ from frozen official sources")
        print(f"Verified {len(catalog['records'])} dated official fact records")
    else:
        (ROOT / OUTPUT_PATH).write_text(output, encoding="utf-8")
        print(f"Generated {len(catalog['records'])} dated official fact records")


if __name__ == "__main__":
    main()
