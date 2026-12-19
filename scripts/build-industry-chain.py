"""Turn audited public-source receipts into a small, reviewable public snapshot."""

import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys

from lxml import html

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "scripts/industry_chain/sources.json"
PRIVATE = ROOT / "data/private/industry-chain"
PUBLIC = ROOT / "public/data/industry-chain"
sys.path.insert(0, str(ROOT / "scripts"))
from industry_chain.fetch import digest, read_body, read_json, write_json  # noqa: E402

DATE_RE = re.compile(r"20\d{2}[-年/.]\d{1,2}[-月/.]\d{1,2}")
RATING = {"五级养老机构": "5", "四级养老机构": "4", "三级养老机构": "3"}
EXHIBITOR_SUFFIX = re.compile(r"(公司|企业|中心|协会|研究所|研究院|代表处|分公司|公社|学会|集团|医院|合作社|基金会|大学)$")


def stable_slug(value, fallback):
    ascii_slug = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()[:80]
    return ascii_slug or f"{fallback}-{digest(value.encode('utf-8'))[:12]}"


def iso_date(value):
    match = DATE_RE.search(value or "")
    if not match:
        return None
    digits = re.findall(r"\d+", match.group())
    return f"{int(digits[0]):04d}-{int(digits[1]):02d}-{int(digits[2]):02d}"


def source_items(registry, source_id):
    item_source_id = "G12" if source_id == "G23" else source_id
    values = []
    for item in registry["items"]:
        if item_source_id not in item["sourceIds"]:
            continue
        match = re.fullmatch(r"EL-(\d{3})", str(item["id"]))
        if not match:
            raise ValueError(f"Invalid workbook item id: {item['id']}")
        number = int(match.group(1))
        if not 1 <= number <= 63:
            raise ValueError(f"Workbook item id out of range: {item['id']}")
        values.append(number)
    return values


def source_record(registry, source_id, receipt, **fields):
    source = next(x for x in registry["sources"] if x["id"] == source_id)
    record_id = fields.pop("id")
    return {
        "id": record_id,
        "kind": fields.pop("kind", "institution"),
        "name": fields.pop("name"),
        "region": fields.pop("region", None),
        "status": fields.pop("status"),
        "publishedAt": fields.pop("publishedAt", None),
        "sources": [{"sourceId": source_id, "name": source["name"], "url": receipt["finalUrl"],
                     "observedAt": receipt["observedAt"]}],
        "itemIds": source_items(registry, source_id),
        **fields,
    }


def html_root(body, content_type):
    try:
        text = body.decode("utf-8-sig", errors="replace")
        return html.fromstring(text) if "html" in content_type.lower() or text.lstrip().startswith("<") else None
    except (ValueError, html.etree.ParserError):
        return None


def records_from_g07(registry, receipt):
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    content = root.xpath('//*[contains(@id,"ivs_content") or contains(@class,"Article_content")]')
    paragraphs = [" ".join(node.text_content().split()) for node in (content[0].xpath('.//p') if content else root.xpath('//p'))]
    paragraphs = [value for value in paragraphs if value]
    records = []
    current_rating = None
    for token in paragraphs:
        heading = next((label for label in RATING if token.startswith(label)), None)
        if heading:
            current_rating = RATING[heading]
            continue
        if not current_rating or not token or len(token) < 4:
            continue
        if token in {"上海市养老机构等级（三级及以上）评定结果公示", "公示时间", "有效期三年"}:
            continue
        if re.search(r"^(如对|2026年|上海市民政局|为贯彻|经上海市|五级|四级|三级)", token) or re.search(r"电话|评定|公示", token):
            continue
        if len(token) > 80 or not re.search(r"(养老|护理|敬老|养护|福利|颐养|康养|老年|照护|乐园)", token):
            continue
        slug = stable_slug(token, "institution")
        records.append(source_record(registry, "G07", receipt, id=f"g07-{current_rating}-{slug}",
                                     name=token, region="上海市", status="final-rating", publishedAt="2026-08-31",
                                     rating=current_rating))
    unique = {}
    for record in records:
        unique[(record["name"], record["rating"])] = record
    return list(unique.values())


def records_from_g17(registry, receipt):
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    records = []
    seen = set()
    for row in root.xpath("//table//tr"):
        cells = [" ".join(cell.text_content().split()) for cell in row.xpath("./th|./td")]
        if len(cells) < 3 or cells[1] in {"机构名称", ""} or cells[1] in seen:
            continue
        if not cells[1].startswith("上海"):
            continue
        seen.add(cells[1])
        slug = stable_slug(cells[1], "institution")
        records.append(source_record(registry, "G17", receipt, id=f"g17-{slug}",
                                     name=cells[1], region="上海市", status="proposed-designation",
                                     publishedAt="2026-12-01", address=cells[2]))
    return records


def records_from_g11(registry, receipt):
    try:
        from industry_chain.attachments import demonstration_names
    except ImportError:
        return []
    rows = demonstration_names(read_body(PRIVATE, receipt))
    records = []
    for region, name in rows:
        slug = stable_slug(name, "institution")
        records.append(source_record(registry, "G11", receipt, id=f"g11-{slug}",
                                     name=name, region=region, status="demonstration", kind="institution",
                                     publishedAt="2026-11-23"))
    return records


def records_from_procurement(registry, source_id, receipt):
    from industry_chain.procurement import announcement
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    fields = announcement(root, receipt["finalUrl"])
    if not fields:
        return []
    slug = stable_slug(fields["name"], "procurement")
    optional = {key: value for key, value in fields.items()
                if key in {"projectNumber", "region", "amount", "endDate"}}
    return [source_record(registry, source_id, receipt, id=f"{source_id.lower()}-{slug}-{digest(receipt['finalUrl'].encode())[:10]}",
                          name=fields["name"], kind="procurement", status=fields["status"],
                          publishedAt=fields.get("publishedAt"), **optional)]


def records_from_g18(registry, receipt):
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    records = []
    for entry in root.xpath('//ul[contains(concat(" ", normalize-space(@class), " "), " exhibitions-list ")]/li//a'):
        text = " ".join(entry.text_content().split())
        name_match = re.match(r"(?P<name>.+?)(?=\s+(?:国家及地区：|展位号：|参展品类：))", text)
        category = re.search(r"参展品类：\s*(.+?)(?=\s+(?:展位号：|国家及地区：)|$)", text)
        booth = re.search(r"展位号：\s*(.+?)(?=\s+(?:国家及地区：|参展品类：)|$)", text)
        if not name_match or not EXHIBITOR_SUFFIX.search(name_match["name"].strip()):
            continue
        name = name_match["name"].strip()
        fields = {"kind": "supplier", "status": "exhibition-listed"}
        country = re.search(r"国家及地区：\s*([^\s]+)", text)
        if country:
            fields["region"] = country.group(1)
        if category:
            fields["serviceType"] = category.group(1).strip()
        if booth:
            fields["booth"] = booth.group(1).strip()
        records.append(source_record(registry, "G18", receipt,
                                     id=f"g18-{stable_slug(name, 'supplier')}", name=name, **fields))
    return records


def records_from_g20(registry, receipt):
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    records = []
    seen = set()
    required = {"租赁点名称", "租赁点类型", "所属区", "详细地址", "服务商"}
    for table in root.xpath("//table"):
        header = [" ".join(cell.text_content().split()) for cell in table.xpath(".//tr[1]/th|.//tr[1]/td")]
        if not required.issubset(set(header)):
            continue
        for row in table.xpath(".//tr[position()>1]"):
            cells = [" ".join(cell.text_content().split()) for cell in row.xpath("./th|./td")]
            if len(cells) < len(header):
                continue
            values = dict(zip(header, cells))
            name = values.get("租赁点名称", "")
            district = values.get("所属区", "")
            if not name or not district or (name, district) in seen:
                continue
            seen.add((name, district))
            fields = {"kind": "service", "status": "directory-listed", "region": f"上海市{district}"}
            public_fields = {"serviceType": values.get("租赁点类型"), "address": values.get("详细地址"),
                             "organization": values.get("服务商"), "serviceHours": values.get("开放时间"),
                             "serviceAvailability": values.get("开放状态")}
            fields.update({key: value for key, value in public_fields.items() if value})
            records.append(source_record(registry, "G20", receipt,
                                         id=f"g20-{stable_slug(district + '|' + name, 'service-point')}",
                                         name=name, **fields))
    return records


def records_from_g24(registry, receipt):
    root = html_root(read_body(PRIVATE, receipt), receipt["contentType"])
    if root is None:
        return []
    article = " ".join(root.text_content().split())
    pattern = re.compile(
        r"截至2025年末，全国共有各类养老机构和设施(?P<facilities>[0-9.]+万个).*?"
        r"养老床位合计(?P<beds>[0-9.]+万张)。其中，注册登记的养老机构(?P<registered>[0-9.]+万个)，"
        r"床位(?P<registered_beds>[0-9.]+万张)（护理型床位占比(?P<nursing_share>[0-9.]+%)）；"
        r"社区养老服务机构和设施(?P<community>[0-9.]+万个)，床位(?P<community_beds>[0-9.]+万张)。")
    match = pattern.search(article)
    if not match:
        return []
    values = match.groupdict()
    summary = (f"截至2025年末，全国共有各类养老机构和设施{values['facilities']}，养老床位合计{values['beds']}。"
               f"注册登记的养老机构{values['registered']}，床位{values['registered_beds']}，"
               f"护理型床位占比{values['nursing_share']}。社区养老服务机构和设施{values['community']}，"
               f"床位{values['community_beds']}。以上为来源报道中的统计口径。")
    published = iso_date(root.xpath('string(//meta[@name="PubDate"]/@content)'))
    return [source_record(registry, "G24", receipt, id="g24-2025-eldercare-capacity",
                          name="2025年全国养老服务设施统计", kind="publication", region="全国",
                          status="statistical-report", publishedAt=published, summary=summary)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-partial", action="store_true", help="Write records despite partial source runs.")
    args = parser.parse_args()
    registry = read_json(REGISTRY)
    latest = PRIVATE / "latest.json"
    if not latest.exists():
        raise SystemExit("No collection report. Run collect-industry-chain.py first.")
    report = read_json(latest)
    records = []
    builders = (("G07", records_from_g07), ("G11", records_from_g11), ("G17", records_from_g17))
    for source_id, builder in builders:
        source_run = report["sources"].get(source_id, {})
        if source_run.get("state") == "partial" and not args.allow_partial:
            continue
        for receipt in source_run.get("receipts", []):
            if receipt.get("state") != "ok":
                continue
            records.extend(builder(registry, receipt))
    direct_builders = {"G12": None, "G23": None, "G18": records_from_g18,
                       "G20": records_from_g20, "G24": records_from_g24}
    for source_id, builder in direct_builders.items():
        source_run = report["sources"].get(source_id, {})
        if source_run.get("state") == "partial" and not args.allow_partial:
            continue
        for receipt in source_run.get("receipts", []):
            if receipt.get("state") == "ok":
                if builder:
                    records.extend(builder(registry, receipt))
                else:
                    records.extend(records_from_procurement(registry, source_id, receipt))
    unique = {record["id"]: record for record in records}
    records = sorted(unique.values(), key=lambda x: (x["name"], x["id"]))
    for record in records:
        if not record["sources"][0]["url"].startswith("https://") or (not record["itemIds"] and record["kind"] != "publication"):
            raise SystemExit(f"Invalid public record: {record['id']}")
        if record["status"] not in {"directory-listed", "final-rating", "proposed-designation", "demonstration",
                                    "exhibition-listed", "statistical-report", "tender", "award"}:
            raise SystemExit(f"Unexpected status: {record['status']}")
    record_source_ids = sorted({source["sourceId"] for record in records for source in record["sources"]})
    observed = max((r["sources"][0]["observedAt"] for r in records), default=None)
    manifest = {
        "schemaVersion": 1,
        "generatedAt": observed,
        "recordCount": len(records),
        "coverage": {"collectionReportSourceIds": sorted(report["sources"]), "recordSourceIds": record_source_ids,
                     "scope": "selected records extracted from successful public-source receipts in the persisted collection report; cached receipts may be included"},
        "sources": [{"id": s["id"], "name": s["name"], "url": s["url"], "access": s["access"]}
                    for s in registry["sources"] if s["id"] in {"G07", "G11", "G12", "G17", "G18", "G20", "G23", "G24"}],
    }
    write_json(PUBLIC / "records.v1.json", {"schemaVersion": 1, "records": records})
    write_json(PUBLIC / "manifest.v1.json", manifest)
    print(f"records={len(records)} manifest={PUBLIC / 'manifest.v1.json'}")


if __name__ == "__main__":
    main()
