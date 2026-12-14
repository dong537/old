"""Restore Gaozhou's dated business facts from its frozen official workbook."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from openpyxl import load_workbook


SOURCE_PATH = Path("data/private/guangdong-eldercare-source/research-batch12/west-north-cities/raw/茂名2026_rosters/gaozhou-202610-xlsx.xlsx")
SOURCE_SHA256 = "f294524d6e78906f5189ec6ed22059f5b2053574e21790da312d5ec2b4a9fa75"
SOURCE_URL = "http://www.gaozhou.gov.cn/attachment/0/221/221868/1662631.xlsx"


def maoming_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    selected = [(record, row) for record, row in zip(records, frozen_rows) if record["city"] == "茂名"]
    if len(selected) != 26:
        raise ValueError("Gaozhou frozen/public record count changed")
    source_path = root / SOURCE_PATH
    if hashlib.sha256(source_path.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Gaozhou official source SHA-256 mismatch")
    workbook = load_workbook(source_path, read_only=True, data_only=True)
    try:
        sheet = workbook["Sheet1"]
        title = sheet.cell(1, 1).value
        if title != "2026年10月高州市正常在营养老服务机构信息表":
            raise ValueError("Gaozhou official source title/as-of changed")
        expected_header = ("序号", "名称", "类型", "县（区）", "镇（街）", "地址")
        if tuple(cell.value for cell in sheet[2][:6]) != expected_header or sheet.max_row != 28:
            raise ValueError("Gaozhou official table header/count changed")
        result = {}
        for sequence, (record, frozen_row) in enumerate(selected, 1):
            details = json.loads(frozen_row["details"])
            original = details["original_package_record"]
            locator = f"Sheet1!A{sequence + 2}:E{sequence + 2};序号{sequence}"
            if (
                record["sourceUrl"] != SOURCE_URL or frozen_row["source_url"] != SOURCE_URL
                or original["source_url"] != SOURCE_URL
                or details["source_sha256"] != SOURCE_SHA256 or original["source_sha256"] != SOURCE_SHA256
                or details["source_row"] != locator or original["source_locator"] != locator
                or original["city"] != record["city"] or frozen_row["city"] != record["city"]
                or original["institution_name"] != record["name"] or frozen_row["institution_name"] != record["name"]
                or original["source_period_or_as_of"] != "2026-10"
            ):
                raise ValueError(f"Gaozhou frozen/public provenance mismatch at sequence {sequence}")
            row = next(sheet.iter_rows(min_row=sequence + 2, max_row=sequence + 2, values_only=True))
            if row[0] != sequence or re.sub(r"\s+", "", row[1]) != re.sub(r"\s+", "", record["name"]):
                raise ValueError(f"Gaozhou official row/name mismatch at sequence {sequence}")
            if row[3] != original["county_city"]:
                raise ValueError(f"Gaozhou official district mismatch at sequence {sequence}")
            # Columns G/H contain personal contacts and are intentionally excluded.
            result[record["id"]] = {
                "sourceSha256": SOURCE_SHA256,
                "sourceHashRole": "original-document",
                "sourceRow": f"Sheet1!A{sequence + 2}:F{sequence + 2};序号{sequence}",
                "sourceTitle": title,
                "sourceAsOf": "2026-10",
                "institutionNature": str(row[2]).strip() if row[2] is not None else None,
                "district": str(row[3]).strip() if row[3] is not None else None,
                "address": str(row[5]).strip() if row[5] is not None else None,
                "statusAsPublished": "正常在营",
            }
        return result
    finally:
        workbook.close()
