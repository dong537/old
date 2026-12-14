"""Restore public business fields from eight hash-locked official rosters."""

from __future__ import annotations

import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from openpyxl import load_workbook


BASE = Path("data/private/guangdong-eldercare-source/source-raw")
SOURCES = {
    "深圳": (BASE / "深圳202610.html", "4a33f9a0c92cbf14c2462ed31a4280de2588822cf6378f76db27ecd2b6fb3b35", 95, 1, 2,
           {"district": 1, "institutionNature": 3, "address": 4, "totalBeds": 5, "nursingBeds": 6}),
    "广州": (BASE / "海珠202609.html", "d357e2d637c4c92237067c3baa18c9c41ea27e12902c4ada6baa266097b22cd3", 30, 1, 0,
           {"address": 1, "statusAsPublished": 3, "totalBeds": 4}),
    "云浮": (BASE / "云浮.html", "27af8b1bb3b0ee201edf1d4dcf0185f5afcd5c1b1e2afd7551e92f57d1940da7", 27, 1, 2,
           {"district": 1, "institutionNature": 3, "address": 5, "totalBeds": 7}),
    "清远": (BASE / "清远.html", "01c4d425c2f497d4da2ce7d0a4cefd3134c2b55fa50a63bf00ca4e043ca9d9a0", 15, 1, 2,
           {"creditCode": 1, "address": 4, "totalBeds": 5}),
    "汕头": (BASE / "汕头202501.html", "053e08654e1d2929840f16a1e3e075d606606495dbd48203a5c18f53fcc12e97", 42, 2, 0,
           {"address": 1, "totalBeds": 3, "statusAsPublished": 5}),
    "河源": (BASE / "河源.html", "ec8b2ed9579c8d7917b01e60f9cc3ddb807eebbaaea7f25eb77aaf8372efeb2f", 39, 2, 2,
           {"district": 1, "institutionNature": 3, "address": 4, "totalBeds": 6}),
    "惠州": (Path("data/private/guangdong-eldercare-source/research-batch5/pearl/raw/huizhou-2025-10.html"),
           "b855ede45aac927b205e7dd638edde5af90217eee894c4b8a380501d3a00186e", 35, 2, 2,
           {"district": 1, "institutionNature": 3, "starLevel": 4, "address": 5, "totalBeds": 6}),
    "韶关": (BASE / "韶关2025.xlsx", "d4108098acefae3add92f3710a515c9e5232606a1ebbcfab755f36797806adf2", 29, 2, 0,
           {"institutionNature": 1, "address": 2, "totalBeds": 3}),
}


SOURCE_URLS = {
    "深圳": "https://www.sz.gov.cn/szzt2010/zdlyzl/ggsy/mzxx/yljg/yljgjs/content/post_1312479.html",
    "广州": "https://www.haizhu.gov.cn/hzdt/ztlm/ylfw/yljg/content/post_11030812.html",
    "云浮": "https://www.yunfu.gov.cn/yfmzj/gkmlpt/content/1/1994/post_1994203.html",
    "清远": "http://www.qingcheng.gov.cn/qcqzdlyxxgk/mzxx/content/post_2145584.html",
    "汕头": "https://www.shantou.gov.cn/stsmzj/gkmlpt/content/2/2407/post_2407513.html",
    "河源": "http://www.heyuan.gov.cn/zwgk/zdlyxx/mzxx/yljgjbxx/content/post_704152.html",
    "惠州": "https://mzj.huizhou.gov.cn/bmfw/ylet/content/post_5623687.html",
    "韶关": "https://www.sg.gov.cn/zw/zdlyxxgk/mzxx/yl/fw/content/post_2796817.html",
}

HEADERS = {
    "深圳": ("序号", "辖区", "单位名称", "机构性质", "单位通信地址", "床位总数量（张）", "护理型床位数量（张）", "联系人电话"),
    "广州": ("机构名称", "地址", "电话号码", "是否运营中机构", "备案床位数"),
    "云浮": ("序号", "辖区", "机构名称", "性质（公办/民办/公建民营）", "机构负责人", "地址", "对外公开电话", "床位数"),
    "清远": ("序号", "统一社会信用代码", "养老机构名称", "负责人", "地址", "床位"),
    "汕头": ("单位名称", "单位通信详细地址", "法定代表人或负责人姓名", "床位总数量", "联系电话（固话+0754）", "备注"),
    "河源": ("序号", "县区", "机构名称", "机构属性", "机构详细地址", "法定代表人或负责人姓名", "床位数"),
    "惠州": ("序号", "县区", "机构名称", "机构性质", "星级评定", "地址", "备案床位数(张）", "电话号码"),
    "韶关": ("机构名称", "机构性质", "地址", "床位数（张）", "联系人", "联系电话"),
}


class RosterTables(HTMLParser):
    """Keep nested tables separate and expand their declared merged cells."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.tables: list[list[list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "table":
            self.stack.append({"rows": [], "row": [], "cell": None})
        if not self.stack:
            return
        table = self.stack[-1]
        if tag == "tr":
            table["row"] = []
        if tag in ("td", "th"):
            options = dict(attrs)
            table["cell"] = ([], int(options.get("rowspan", 1)), int(options.get("colspan", 1)))

    def handle_data(self, data: str) -> None:
        if self.stack and self.stack[-1]["cell"] is not None:
            self.stack[-1]["cell"][0].append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self.stack:
            return
        table = self.stack[-1]
        if tag in ("td", "th") and table["cell"] is not None:
            content, rowspan, colspan = table["cell"]
            table["row"].append(("".join("".join(content).split()), rowspan, colspan))
            table["cell"] = None
        if tag == "tr":
            table["rows"].append(table["row"])
        if tag == "table":
            self.tables.append(expand_rows(self.stack.pop()["rows"]))


def expand_rows(rows: list) -> list[list[str]]:
    expanded = []
    pending: dict[int, tuple[str, int]] = {}
    for cells in rows:
        row: list[str] = []
        next_pending = {}
        column = 0

        def consume_pending() -> None:
            nonlocal column
            while column in pending:
                value, remaining = pending[column]
                row.append(value)
                if remaining > 1:
                    next_pending[column] = (value, remaining - 1)
                column += 1

        for value, rowspan, colspan in cells:
            consume_pending()
            for _ in range(colspan):
                row.append(value)
                if rowspan > 1:
                    next_pending[column] = (value, rowspan - 1)
                column += 1
        consume_pending()
        expanded.append(row)
        pending = next_pending
    return expanded


def normalized(value: object) -> str:
    return re.sub(r"\s+", "", str(value or ""))


def read_rows(path: Path, source: bytes, city: str, count: int, start: int) -> list[list]:
    if path.suffix == ".xlsx":
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            rows = list(workbook["Sheet1"].values)
            if tuple(normalized(value) for value in rows[1]) != HEADERS[city]:
                raise ValueError(f"{city} official workbook header changed")
            result = rows[start:start + count]
            total = rows[start + count]
            if normalized(total[0]) != "合计" or total[3] != sum(int(row[3]) for row in result):
                raise ValueError(f"{city} official workbook total changed")
            if any(any(value is not None for value in row) for row in rows[start + count + 1:]):
                raise ValueError(f"{city} official workbook count changed")
            return result
        finally:
            workbook.close()
    parser = RosterTables()
    parser.feed(source.decode("utf-8"))
    candidates = [rows for rows in parser.tables if len(rows) == count + start]
    if len(candidates) != 1:
        raise ValueError(f"Official table count/structure changed: {path.name}")
    rows = candidates[0]
    if tuple(rows[start - 1]) != HEADERS[city]:
        raise ValueError(f"{city} official table header changed")
    if any(len(row) != len(HEADERS[city]) for row in rows[start:]):
        raise ValueError(f"{city} official table column count changed")
    return rows[start:]


def additional_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    result = {}
    for city, (relative_path, expected_hash, count, start, name_column, fields) in SOURCES.items():
        selected = [(record, row) for record, row in zip(records, frozen_rows) if record["city"] == city]
        if len(selected) != count:
            raise ValueError(f"{city} frozen/public count changed")
        source = (root / relative_path).read_bytes()
        if hashlib.sha256(source).hexdigest() != expected_hash:
            raise ValueError(f"{city} original source SHA-256 mismatch")
        if city == "河源" and "2026年5月河源市养老机构基本信息情况表" not in source.decode("utf-8"):
            raise ValueError("Heyuan original source period/title changed")
        if city == "广州" and "广州市海珠区养老机构基本信息表（2026年9月）" not in source.decode("utf-8"):
            raise ValueError("Haizhu original source period/title changed")
        if city == "韶关":
            page = (root / BASE / "韶关.html").read_bytes()
            if hashlib.sha256(page).hexdigest() != "4ec8784bf039b8aeb1dbf44d012bc865ae7635595655b2e54db2080b96401559":
                raise ValueError("Shaoguan original period page SHA-256 mismatch")
            page_text = page.decode("utf-8")
            if ("2025年韶关市城市养老机构基本信息" not in page_text
                    or 'href="https://www.sg.gov.cn/attachment/0/293/293215/2796817.xlsx"' not in page_text):
                raise ValueError("Shaoguan original period/title or attachment changed")
        rows = read_rows(root / relative_path, source, city, count, start)
        used_sequences = set()
        for sequence, (record, frozen) in enumerate(selected, 1):
            details = json.loads(frozen["details"])
            # The frozen Heyuan roster appends a repaired source row at the end.
            # Its original sequence, not its projection order, identifies the row.
            if city == "河源":
                sequence = int(details["source_row"])
            if sequence < 1 or sequence > count or sequence in used_sequences:
                raise ValueError(f"{city} original row reference changed")
            used_sequences.add(sequence)
            row = rows[sequence - 1]
            if (details["source_sha256"] != expected_hash
                    or frozen["source_url"] != SOURCE_URLS[city]
                    or record["sourceUrl"] != SOURCE_URLS[city]
                    or frozen["city"] != city
                    or normalized(row[name_column]) != normalized(record["name"])
                    or frozen["institution_name"] != record["name"]):
                raise ValueError(f"{city} source identity mismatch at sequence {sequence}")
            if name_column == 2 and normalized(row[0]) != str(sequence):
                raise ValueError(f"{city} official sequence mismatch at sequence {sequence}")
            if city in ("云浮", "清远", "河源") and str(details["source_row"]) != str(sequence):
                raise ValueError(f"{city} frozen row reference mismatch at sequence {sequence}")
            if city == "惠州" and (details["official_sequence"] != sequence
                                     or str(details["source_row"]) != str(sequence + start)):
                raise ValueError(f"{city} frozen row reference mismatch at sequence {sequence}")
            facts = {}
            for field, index in fields.items():
                value = str(row[index]).strip() if row[index] is not None else ""
                if field in ("totalBeds", "nursingBeds"):
                    if not re.fullmatch(r"\d+", value):
                        raise ValueError(f"{city} invalid official count at sequence {sequence}")
                    facts[field] = int(value)
                else:
                    facts[field] = value if value and value != "——" else None
            # 市直/市级 describe administrative ownership, not a district.
            if facts.get("district") in ("市直", "市级"):
                facts["district"] = None
            if city == "惠州" and facts.get("district"):
                facts["district"] = re.sub(r"（\d+家）$", "", facts["district"])
            if city == "广州":
                if facts["statusAsPublished"] not in ("是", "否"):
                    raise ValueError(f"{city} official operating status changed")
                facts["statusAsPublished"] = "运营中：" + facts["statusAsPublished"]
                facts["sourceAsOf"] = "2026-09"
            if city == "河源":
                facts["sourceAsOf"] = "2026-05"
            if city == "韶关":
                facts["sourceAsOf"] = "2025年"
            result[record["id"]] = {
                "sourceSha256": expected_hash,
                "sourceHashRole": "original-document",
                "sourceRow": f"原件第 {sequence + start} 行",
                **facts,
            }
    return result
