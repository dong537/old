#!/usr/bin/env python3
"""Build the public, versioned topic-bank projection from the supplied workbook.

The workbook is an editorial planning source. Its rows are published as planning
records only. This script never creates article pages or changes review status.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl


SHEETS = (
    ("全国通用科普", "general-knowledge", "全国通用科普"),
    ("省级政策与指南", "province-policy", "省级政策与指南"),
    ("城市级文章", "city-articles", "城市级文章"),
    ("区县级查询", "district-queries", "区县级查询"),
    ("机构与服务介绍", "institution-services", "机构与服务介绍"),
    ("政策资讯", "policy-news", "政策资讯"),
)
FIELD_NAMES = (
    ("选题编号", "id"),
    ("文章标题", "title"),
    ("对应用户提问", "question"),
    ("专题", "topic"),
    ("文章类型", "articleType"),
    ("发布栏目", "publishColumn"),
    ("优先级", "priority"),
    ("资料状态", "status"),
    ("省级地区", "province"),
    ("地市", "city"),
    ("区县", "district"),
    ("知识库定位", "knowledgeLocation"),
    ("来源链接", "source"),
    ("生成前核对", "verification"),
)
PUBLIC_FIELD_NAMES = ("title", "question", "topic", "province", "city", "district")


def cell_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def find_header(rows: list[tuple[Any, ...]], sheet: str) -> tuple[int, dict[str, int]]:
    required = {name for name, _ in FIELD_NAMES}
    for row_index, row in enumerate(rows):
        positions = {
            cell_text(value): column_index
            for column_index, value in enumerate(row)
            if cell_text(value)
        }
        if required.issubset(positions):
            return row_index, positions
    raise ValueError(f"工作表 {sheet} 缺少完整表头。")


def read_category(ws: Any) -> tuple[list[dict[str, str]], set[str]]:
    rows = list(ws.iter_rows(values_only=True))
    header_index, positions = find_header(rows, ws.title)
    records: list[dict[str, str]] = []
    record_ids: set[str] = set()
    for row_number, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        values = {
            output_name: cell_text(row[positions[input_name]])
            if positions[input_name] < len(row)
            else None
            for input_name, output_name in FIELD_NAMES
        }
        if not any(values.values()):
            continue
        record_id = values.pop("id")
        title = values.get("title")
        if not record_id or not title:
            raise ValueError(f"工作表 {ws.title} 第 {row_number} 行缺少选题编号或文章标题。")
        if record_id in record_ids:
            raise ValueError(f"工作表 {ws.title} 存在重复选题编号：{record_id}。")
        record_ids.add(record_id)
        record = {key: values[key] for key in PUBLIC_FIELD_NAMES if values.get(key) is not None}
        records.append(record)
    if not records:
        raise ValueError(f"工作表 {ws.title} 没有可发布的选题记录。")
    return records, record_ids


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def public_snapshot_id(manifest: dict[str, Any], output: Path) -> str:
    public_content = {
        "manifest": {key: value for key, value in manifest.items() if key != "snapshotId"},
        "shards": [
            json.loads((output / category["file"]).read_text(encoding="utf-8"))
            for category in manifest["categories"]
        ],
    }
    encoded = json.dumps(public_content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"topic-bank-public-{hashlib.sha256(encoded).hexdigest()[:16]}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", default=Path("public/data/topic-bank"), type=Path)
    args = parser.parse_args()
    if not args.input.is_file():
        raise SystemExit(f"找不到工作簿：{args.input}")

    workbook = openpyxl.load_workbook(args.input, read_only=True, data_only=True)
    expected_names = [sheet for sheet, _, _ in SHEETS]
    missing = [sheet for sheet in expected_names if sheet not in workbook.sheetnames]
    if missing:
        raise SystemExit(f"工作簿缺少分类工作表：{'、'.join(missing)}")

    categories: list[dict[str, object]] = []
    total_count = 0
    all_ids: set[str] = set()
    for sheet_name, category_key, category_label in SHEETS:
        records, record_ids = read_category(workbook[sheet_name])
        duplicate_ids = all_ids.intersection(record_ids)
        if duplicate_ids:
            raise SystemExit(f"跨分类存在重复选题编号：{'、'.join(sorted(duplicate_ids))}")
        all_ids.update(record_ids)
        filename = f"{category_key}.v1.json"
        payload = {
            "schemaVersion": "topic-bank.v1",
            "category": category_key,
            "categoryLabel": category_label,
            "recordCount": len(records),
            "records": records,
        }
        write_json(args.output / filename, payload)
        categories.append({
            "key": category_key,
            "label": category_label,
            "count": len(records),
            "file": filename,
        })
        total_count += len(records)

    manifest = {
        "schemaVersion": "topic-bank-manifest.v1",
        "datasetId": "national-eldercare-article-topic-bank",
        "title": "养老信源平台全国文章选题库",
        "description": "养老服务文章主题与用户问题方向，供浏览和检索参考。选题不代表相关文章已发布或机构情况已经核实。",
        "source": {"label": "养老服务文章选题工作簿", "categoryCount": len(categories)},
        "totalCount": total_count,
        "categories": categories,
    }
    manifest["snapshotId"] = public_snapshot_id(manifest, args.output)
    write_json(args.output / "manifest.v1.json", manifest)
    print(json.dumps({"output": str(args.output), "totalCount": total_count, "categories": categories}, ensure_ascii=False))


if __name__ == "__main__":
    main()
