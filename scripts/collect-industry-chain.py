"""Collect the workbook's public reference documents into private receipts."""

import argparse
from collections import Counter, deque
from datetime import date, timedelta
from pathlib import Path
import re
from urllib.parse import parse_qs, urldefrag, urljoin, urlsplit

from lxml import html

from industry_chain.fetch import Fetcher, allowed, now, read_body, read_json, write_json


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "scripts/industry_chain/sources.json"
WORKSPACE = ROOT / "data/private/industry-chain"
KEYWORDS = ("养老", "养老护理", "适老化", "康复辅具", "智慧养老")
ATTACHMENT_SOURCES = {"G03", "G06", "G07", "G08", "G09", "G11", "G16", "G17", "G20"}
ATTACHMENT = re.compile(r"\.(pdf|xlsx|xls)$", re.I)
PAGED = {
    "G10": re.compile(r"/szzt2010/szyl/ylfw/ylzcdcx/(?:index(?:_\d+)?\.(?:html|htm)|content/[^/]+\.html)?$"),
    "G18": re.compile(r"/exhibition$"),
}
BLOCKED_SOURCES = {
    "G01": "existing-mca-collector",
    "G02": "captcha-required",
    "G04": "reuse-terms-unconfirmed",
    "G13": "query-and-reuse-terms-unconfirmed",
    "G14": "registry-lookup-access-restricted",
    "G15": "no-single-url",
    "G25": "internal-reference",
}
MAX_ATTACHMENT_DEPTH = 2


def parse_html(body, content_type=""):
    if not ("html" in content_type.lower() or body.lstrip().startswith(b"<")):
        return None
    try:
        charset = re.search(r"charset\s*=\s*['\"]?([-\w]+)", content_type, re.I)
        encoding = charset.group(1) if charset else None
        if encoding and encoding.lower() in {"gb2312", "gbk", "gb18030", "gb_2312-80"}:
            body = body.decode("gb18030", errors="replace")
        elif encoding:
            body = body.decode(encoding, errors="replace")
        else:
            for encoding in ("utf-8-sig", "gb18030"):
                try:
                    body = body.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
        return html.fromstring(body)
    except (ValueError, LookupError, html.etree.ParserError):
        return None


def discovered_links(root, source_id, url, depth):
    if source_id == "G12":
        from industry_chain.procurement import next_page, result_links
        if urlsplit(url).hostname == "search.ccgp.gov.cn":
            following = next_page(root, url)
            return [*result_links(root, url), *([following] if following else [])]
        return []
    links = []
    for anchor in root.xpath("//a[@href]"):
        target = urldefrag(urljoin(url, anchor.get("href").strip()))[0]
        path = urlsplit(target).path
        if target == url:
            continue
        if source_id in ATTACHMENT_SOURCES and depth < MAX_ATTACHMENT_DEPTH and ATTACHMENT.search(path):
            links.append(target)
        elif source_id in PAGED and PAGED[source_id].fullmatch(path):
            if source_id != "G18" or parse_qs(urlsplit(target).query).get("cate_id") == ["7"]:
                links.append(target)
    return list(dict.fromkeys(links))


def source_hosts(source):
    hosts = {urlsplit(source["url"]).hostname}
    if source["id"] == "G12":
        hosts.add("search.ccgp.gov.cn")
    if source["id"] in {"G03", "G06", "G08", "G09", "G10"}:
        hosts.update({"www.sz.gov.cn", "mzj.sz.gov.cn"})
    return hosts


def collect_source(source, args, fetcher):
    source_id = source["id"]
    if source_id in BLOCKED_SOURCES or source["access"] != "public" or not source["url"]:
        return {"state": "manual" if source["access"] != "excluded" else "excluded",
                "reason": BLOCKED_SOURCES.get(source_id, "manual-source"), "receipts": []}

    urls = [source["url"]]
    if source_id == "G12":
        from industry_chain.procurement import search_urls
        urls.extend(search_urls(source["url"], args.keyword or KEYWORDS, args.start.isoformat(), args.end.isoformat()))
    queue = deque((url, 0) for url in urls)
    hosts = source_hosts(source)
    seen = set()
    receipts = []
    out_of_scope_links = set()
    while queue and len(seen) < args.max_pages:
        url, depth = queue.popleft()
        if url in seen:
            continue
        seen.add(url)
        receipt = fetcher.get(source_id, url, hosts)
        receipts.append(receipt)
        if receipt["state"] != "ok":
            continue
        target = receipt["finalUrl"]
        body = read_body(WORKSPACE, receipt)
        root = parse_html(body, receipt["contentType"])
        if root is not None:
            for link in discovered_links(root, source_id, target, depth):
                if link in seen:
                    continue
                if allowed(link, hosts):
                    if source_id == "G18":
                        queue.appendleft((link, depth + 1))
                    else:
                        queue.append((link, depth + 1))
                else:
                    out_of_scope_links.add(link)

    counts = Counter(item["state"] for item in receipts)
    pending = len({url for url, _ in queue} - seen)
    if counts["ok"]:
        state = "partial" if pending or out_of_scope_links or counts["ok"] != len(receipts) else "retrieved"
    else:
        state = "blocked" if counts["blocked"] else "error"
    return {"state": state, "pendingLinks": pending, "outOfScopeLinks": sorted(out_of_scope_links),
            "receiptCounts": dict(counts), "receipts": receipts}


def settings():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="append", help="Repeat for individual G source IDs. Defaults to the full registry.")
    parser.add_argument("--max-pages", type=int, default=40, help="Request URL budget per source per run.")
    parser.add_argument("--delay", type=float, default=2, help="Minimum seconds between requests to the same host.")
    parser.add_argument("--timeout", type=float, default=12, help="Timeout for each network operation.")
    parser.add_argument("--refresh", action="store_true", help="Request pages again instead of reusing receipts.")
    parser.add_argument("--keyword", action="append", help="Government procurement search keyword. Repeat for multiple.")
    parser.add_argument("--start", type=date.fromisoformat, default=date.today() - timedelta(days=30))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    if args.max_pages < 1 or args.delay < 1 or args.timeout <= 0 or args.start > args.end:
        parser.error("Require --max-pages >= 1, --delay >= 1, --timeout > 0 and --start <= --end.")
    return args


def main():
    args = settings()
    registry = read_json(REGISTRY)
    selected = set(args.source or (source["id"] for source in registry["sources"]))
    unknown = selected - {source["id"] for source in registry["sources"]}
    if unknown:
        raise SystemExit(f"Unknown source IDs: {', '.join(sorted(unknown))}")
    run_path = WORKSPACE / "latest.json"
    report = read_json(run_path) if run_path.exists() else {"schemaVersion": 1, "sources": {}}
    fetcher = Fetcher(WORKSPACE, args.delay, args.timeout, args.refresh)
    for source in registry["sources"]:
        if source["id"] not in selected:
            continue
        if source["id"] == "G12" and not (ROOT / "scripts/industry_chain/procurement.py").is_file():
            raise SystemExit("Procurement adapter is missing.")
        result = collect_source(source, args, fetcher)
        result["collectedAt"] = now()
        if source["id"] == "G12":
            result["query"] = {"start": args.start.isoformat(), "end": args.end.isoformat(),
                               "keywords": list(args.keyword or KEYWORDS)}
        report["sources"][source["id"]] = result
        write_json(run_path, report)
        print(f"{source['id']} {result['state']} {result.get('receiptCounts', {})}", flush=True)


if __name__ == "__main__":
    main()
