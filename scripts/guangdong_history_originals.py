"""Restore omitted public fields from exact, locally frozen official originals."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import xlrd

try:
    from .guangdong_additional_history import RosterTables, additional_fields, normalized
    from .guangdong_maoming_history import maoming_fields
except ImportError:
    from guangdong_additional_history import RosterTables, additional_fields, normalized
    from guangdong_maoming_history import maoming_fields


SHANWEI_PATH = Path("data/private/guangdong-eldercare-source/source-raw/汕尾202607机构一览表.png")
SHANWEI_SHA256 = "7aeafec77644a56219401bb7107ccd31b7ab7879a21445d312af368ce5393fe8"
SHANWEI_URL = "https://www.shanwei.gov.cn/swmz/ztzt/zdly/yljgjbxx/content/post_1261153.html"
ZHONGSHAN_PATH = Path("data/private/guangdong-eldercare-source/research-batch8/pearl-city-extra/raw/zhongshan-filing-20261010-attachment.xls")
ZHONGSHAN_SHA256 = "0fc848436ffea0080966de6ea41cf6ac159c61ce13f61f652daeafc208695184"
ZHONGSHAN_URL = "http://www.zs.gov.cn/mzj/ylfwly/ylfwxygl/content/post_2657554.html"
JIANGMEN_PATH = Path("data/private/guangdong-eldercare-source/research-batch3/east-south/raw/jiangmen-2026.html")
JIANGMEN_SHA256 = "fe9938a42c67ab1aca5bed55f86c4db0de406411ae83c8ff2fc9570c6d951bf0"
JIANGMEN_URL = "https://www.jiangmen.gov.cn/bmpd/jmsmzj/zdlyxxgk/mzxxgk/yljgjbxx/content/post_3547469.html"
JIAOLING_PATH = Path("data/private/guangdong-eldercare-source/research-batch3/meizhou-expansion/source-raw/jiaoling-2026-roster.html")
JIAOLING_SHA256 = "73d56dfa6b321e1046c15065ba56c39a3f2c0641fa3e15590ddc4702d716b2f1"
JIAOLING_IMAGE_SHA256 = "46810a5a16025cc0096e79e57217739901079f7daf2e1bd6b16a2e54be450370"
JIAOLING_URL = "https://www.jiaoling.gov.cn/xxgk/xxgkzdly/mzxxgk/yljg/content/post_2941218.html"

# Non-personal columns transcribed and visually checked against the hash-locked
# original image on 2026-12-14. This was model review, not human verification.
# The printed date is 2026年7月6日. The source has no bed-count column.
SHANWEI_ROWS = (
    ("城区", "第一养老汕尾市城区颐养院（汕尾市城区福利院）", "汕尾市城区福利三区东路66号 汕尾市城区社会福利中心（光荣院）"),
    ("海丰县", "海丰县社会福利院（海丰县中心敬老院）", "海丰县城东镇东园村委西侧"),
    ("海丰县", "海丰县梅陇镇敬老院", "海丰县梅陇镇梅峰寺北侧"),
    ("海丰县", "海丰城东医院", "海丰县城东镇二环路东侧"),
    ("海丰县", "汕尾泰林医院", "海丰县梅陇镇月池村直界路口127县道旁"),
    ("陆丰市", "陆丰市爱智康养有限公司（陆丰市爱智康养园）", "陆丰市潭西镇崔陂村庄厝埔西路北侧 潭西交警中队东侧50米处"),
    ("陆河县", "陆河爱邦医院", "陆河县河田镇埔江100号"),
    ("陆河县", "陆河县敬老院", "陆河县河口镇城东四路"),
    ("陆河县", "陆河县水唇镇卫生院医养结合服务中心", "陆河县水唇镇水唇大道189号"),
    ("陆河县", "陆河县中医院", "陆河县河口镇南部新城陆河县中医院"),
    ("华侨管理区", "华侨管理区敬老院", "汕尾市华侨管理区茶厂路1号"),
)


def shanwei_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    if hashlib.sha256((root / SHANWEI_PATH).read_bytes()).hexdigest() != SHANWEI_SHA256:
        raise ValueError("Shanwei original source SHA-256 mismatch")
    selected = [(record, row) for record, row in zip(records, frozen_rows) if record["city"] == "汕尾"]
    if len(selected) != len(SHANWEI_ROWS):
        raise ValueError("Shanwei frozen/public record count changed")
    result = {}
    for sequence, ((record, frozen), (district, name, address)) in enumerate(zip(selected, SHANWEI_ROWS), 1):
        details = json.loads(frozen["details"])
        if (
            record["sourceUrl"] != SHANWEI_URL or frozen["source_url"] != SHANWEI_URL
            or frozen["city"] != "汕尾" or details["source_sha256"] != SHANWEI_SHA256
            or str(details["source_row"]) != str(sequence)
            or details["source_as_of"] != "2026-07-06"
            or normalized(record["name"]) != normalized(name)
            or frozen["institution_name"] != record["name"]
        ):
            raise ValueError(f"Shanwei original source row/identity mismatch at sequence {sequence}")
        result[record["id"]] = {
            "sourceSha256": SHANWEI_SHA256,
            "sourceHashRole": "original-document",
            "sourceRow": f"官方序号 {sequence}",
            "sourceAsOf": "2026-07-06",
            "district": district,
            "address": address,
        }
    return result


def zhongshan_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    source = (root / ZHONGSHAN_PATH).read_bytes()
    if hashlib.sha256(source).hexdigest() != ZHONGSHAN_SHA256:
        raise ValueError("Zhongshan original source SHA-256 mismatch")
    selected = [(record, row) for record, row in zip(records, frozen_rows) if record["city"] == "中山"]
    if len(selected) != 29:
        raise ValueError("Zhongshan frozen/public record count changed")
    workbook = xlrd.open_workbook(file_contents=source, on_demand=True)
    try:
        sheet = workbook.sheet_by_name("Sheet1 (2)")
        header = ("序号", "养老机构名称", "机构性质", "联系人", "联系电话", "通讯地址", "床位数量（张）", "备注")
        if (sheet.nrows != 32 or sheet.ncols != 8
                or normalized(sheet.cell_value(0, 0)) != "中山市养老机构备案信息表"
                or normalized(sheet.cell_value(1, 0)) != "更新时间：2026年10月10日"
                or tuple(normalized(value) for value in sheet.row_values(2)) != header):
            raise ValueError("Zhongshan original table header/count/as-of changed")
        result = {}
        for sequence, (record, frozen) in enumerate(selected, 1):
            details = json.loads(frozen["details"])
            row = sheet.row_values(sequence + 2)
            if (record["sourceUrl"] != ZHONGSHAN_URL or frozen["source_url"] != ZHONGSHAN_URL
                    or frozen["city"] != "中山" or frozen["institution_name"] != record["name"]
                    or details["source_sha256"] != ZHONGSHAN_SHA256
                    or details["source_sheet"] != sheet.name or details["source_row"] != sequence + 3
                    or row[0] != sequence or normalized(row[1]) != normalized(record["name"])):
                raise ValueError(f"Zhongshan original source row/identity mismatch at sequence {sequence}")
            beds = row[6]
            if not isinstance(beds, (float, int)) or beds < 0 or int(beds) != beds:
                raise ValueError(f"Zhongshan invalid official count at sequence {sequence}")
            if details["beds_as_published"] != beds or details["institution_nature_as_published"] != row[2]:
                raise ValueError(f"Zhongshan frozen/original business facts mismatch at sequence {sequence}")
            result[record["id"]] = {
                "sourceSha256": ZHONGSHAN_SHA256,
                "sourceHashRole": "original-document",
                "sourceRow": f"Sheet1 (2)!A{sequence + 3}:H{sequence + 3};序号{sequence}",
                "sourceAsOf": "2026-10-10",
                "institutionNature": str(row[2]).strip() or None,
                "address": str(row[5]).strip() or None,
                "totalBeds": int(beds),
            }
        return result
    finally:
        workbook.release_resources()


def jiangmen_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    source = (root / JIANGMEN_PATH).read_bytes()
    if hashlib.sha256(source).hexdigest() != JIANGMEN_SHA256:
        raise ValueError("Jiangmen original source SHA-256 mismatch")
    selected = [(record, row) for record, row in zip(records, frozen_rows) if record["city"] == "江门"]
    parser = RosterTables()
    parser.feed(source.decode("utf-8"))
    candidates = [rows for rows in parser.tables if len(rows) == 90]
    header = ("序号", "县（市、区）", "机构名称", "地址", "运营模式", "床位数（张）", "联系电话")
    if len(selected) != 89 or len(candidates) != 1 or tuple(candidates[0][0]) != header:
        raise ValueError("Jiangmen original table header/count changed")
    result = {}
    for sequence, ((record, frozen), row) in enumerate(zip(selected, candidates[0][1:]), 1):
        details = json.loads(frozen["details"])
        if (len(row) != 7 or row[0] != str(sequence)
                or record["sourceUrl"] != JIANGMEN_URL or frozen["source_url"] != JIANGMEN_URL
                or frozen["city"] != "江门" or frozen["institution_name"] != record["name"]
                or str(details["source_row_number"]) != str(sequence)
                or normalized(row[2]) != normalized(record["name"])
                or normalized(details["address"]) != normalized(row[3]) or str(details["beds"]) != row[5]
                or details["district"] != row[1]):
            raise ValueError(f"Jiangmen original source row/identity mismatch at sequence {sequence}")
        result[record["id"]] = {
            "sourceSha256": JIANGMEN_SHA256,
            "sourceHashRole": "original-document",
            "sourceRow": f"官方序号 {sequence}",
            "institutionNature": row[4] or None,
            "address": row[3],
        }
    return result


def jiaoling_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    """Preserve the year stated by the image roster, separately from publication."""
    if len(records) != len(frozen_rows):
        raise ValueError("Frozen/public source identity count mismatch")
    source = (root / JIAOLING_PATH).read_bytes()
    image = (root / JIAOLING_PATH.with_name("jiaoling-2026.png")).read_bytes()
    if (hashlib.sha256(source).hexdigest() != JIAOLING_SHA256
            or hashlib.sha256(image).hexdigest() != JIAOLING_IMAGE_SHA256
            or "蕉岭县2026年养老机构信息表" not in source.decode("utf-8")):
        raise ValueError("Jiaoling original source hash/title changed")
    selected = [(record, row) for record, row in zip(records, frozen_rows)
                if record["sourceUrl"] == JIAOLING_URL]
    if len(selected) != 5:
        raise ValueError("Jiaoling frozen/public record count changed")
    result = {}
    for sequence, (record, frozen) in enumerate(selected, 1):
        details = json.loads(frozen["details"])
        if (record["id"] != f"gd-src-{643 + sequence:06d}"
                or record["city"] != "梅州" or frozen["city"] != "梅州"
                or frozen["source_url"] != JIAOLING_URL
                or frozen["institution_name"] != record["name"]
                or details["source_sha256"] != JIAOLING_IMAGE_SHA256
                or details["source_page_sha256"] != JIAOLING_SHA256
                or str(details["source_row"]) != str(sequence)
                or details["source_image_body_row"] != sequence
                or details["source_period"] != "2026年"):
            raise ValueError(f"Jiaoling original source row/identity mismatch at sequence {sequence}")
        result[record["id"]] = {
            "sourceSha256": JIAOLING_IMAGE_SHA256,
            "sourceHashRole": "original-document",
            "sourceRow": f"官方序号 {sequence}",
            "sourceAsOf": "2026年",
            "address": details["address_as_published"],
        }
    return result


def supplemental_original_fields(root: Path, records: list[dict], frozen_rows: list[dict]) -> dict[str, dict]:
    """Project 472 exact source observations without merging institution identities."""
    result = additional_fields(root, records, frozen_rows)
    result.update(maoming_fields(root, records, frozen_rows))
    result.update(shanwei_fields(root, records, frozen_rows))
    result.update(zhongshan_fields(root, records, frozen_rows))
    result.update(jiangmen_fields(root, records, frozen_rows))
    result.update(jiaoling_fields(root, records, frozen_rows))
    return result
