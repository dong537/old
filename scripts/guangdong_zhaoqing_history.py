"""Restore published building area from the hash-locked Zhaoqing roster."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

try:
    from .guangdong_additional_history import RosterTables, normalized
except ImportError:
    from guangdong_additional_history import RosterTables, normalized


SOURCE_PATH = Path("data/private/guangdong-eldercare-source/source-raw/official-zhaoqing-extra-2026may.html")
SOURCE_SHA256 = "59c5f80e29ce59fe3992ab36d1d56880b1fd2d2245dc985ea4f5e7492e0528eb"
SOURCE_URL = "https://www.zhaoqing.gov.cn/zqsmzj/gkmlpt/content/3/3247/post_3247305.html"
HEADERS = ["序号", "养老院名称", "地址", "建筑面积（㎡）", "床位数（张）", "机构性质", "机构负责人"]


def zhaoqing_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    source = (root / SOURCE_PATH).read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Zhaoqing original source SHA-256 mismatch")
    parser = RosterTables()
    parser.feed(source.decode("utf-8"))
    tables = [rows for rows in parser.tables if len(rows) == 76 and rows[0] == HEADERS]
    if len(tables) != 1:
        raise ValueError("Zhaoqing official roster structure changed")
    selected = [(record, frozen) for record, frozen in zip(records, frozen_rows) if record["city"] == "肇庆"]
    if len(selected) != 75:
        raise ValueError("Zhaoqing frozen/public record count changed")
    result = {}
    for sequence, ((record, frozen), row) in enumerate(zip(selected, tables[0][1:]), 1):
        details = json.loads(frozen["details"])
        if (len(row) != len(HEADERS) or row[0] != str(sequence)
                or record["sourceUrl"] != SOURCE_URL or frozen["source_url"] != SOURCE_URL
                or details["source_sha256"] != SOURCE_SHA256 or str(details["source_row"]) != row[0]
                or normalized(record["name"]) != normalized(row[1])
                or frozen["institution_name"] != record["name"]
                or normalized(details["address_as_published"]) != normalized(row[2])
                or str(details["beds_as_published"]) != row[4]
                or normalized(details["institution_nature_as_published"]) != normalized(row[5])
                or details["source_period"] != "2026-05"):
            raise ValueError(f"Zhaoqing original source row/identity mismatch at sequence {sequence}")
        if not re.fullmatch(r"\d+(?:\.\d+)?", row[3]):
            raise ValueError(f"Zhaoqing published building area is invalid at sequence {sequence}")
        area = Decimal(row[3])
        result[record["id"]] = {"buildingAreaSquareMeters": int(area) if area == int(area) else float(area)}
    return result
