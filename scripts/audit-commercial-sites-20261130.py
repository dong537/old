"""Audit public eldercare sites with low-frequency, read-only requests."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


SITES = [
    "https://www.yanglaocn.com/",
    "https://yanglao5.com/",
    "https://www.xyanglao.com/",
    "https://www.anyang100.com/",
    "https://www.yanglao.com.cn/",
    "https://chunzuo.com/",
    "https://www.yanglaob.com/",
    "https://www.kangyangtong.cn/",
    "https://changshoudianping.cn/",
    "https://www.linkolder.com/",
    "https://www.anyanglian.com/",
    "https://www.szylfw.cn/",
    "https://www.yanglaodaohang.com.cn/",
    "https://www.ayyl.com.cn/",
    "https://guang.zhilaowang.com/",
]

USER_AGENT = "EldercareSourceResearch/1.0 (public evidence review)"
TIMEOUT = (10, 20)
INTER_REQUEST_DELAY_SECONDS = 2.5


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_name(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return re.sub(r"[^a-z0-9.-]+", "_", host)


def fetch(session: requests.Session, url: str) -> dict[str, Any]:
    started = time.monotonic()
    try:
        response = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        body = response.content
        return {
            "requestedUrl": url,
            "finalUrl": response.url,
            "status": response.status_code,
            "contentType": response.headers.get("content-type", ""),
            "contentLength": len(body),
            "elapsedMs": round((time.monotonic() - started) * 1000),
            "headers": {
                key.lower(): value
                for key, value in response.headers.items()
                if key.lower() in {"content-type", "content-length", "location", "server", "retry-after"}
            },
            "body": body,
            "error": None,
        }
    except requests.RequestException as exc:
        return {
            "requestedUrl": url,
            "finalUrl": None,
            "status": None,
            "contentType": None,
            "contentLength": 0,
            "elapsedMs": round((time.monotonic() - started) * 1000),
            "headers": {},
            "body": b"",
            "error": f"{type(exc).__name__}: {exc}",
        }


def extract_home_signals(body: bytes, base_url: str) -> dict[str, Any]:
    if not body:
        return {"title": None, "textLength": 0, "links": [], "fieldHints": {}}
    soup = BeautifulSoup(body, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    text = soup.get_text(" ", strip=True)
    labels = {
        "institutionName": ["\u673a\u6784\u540d\u79f0", "\u517b\u8001\u9662", "\u517b\u8001\u673a\u6784", "\u673a\u6784"],
        "address": ["\u5730\u5740", "\u6240\u5728\u5730\u5740", "\u8be6\u7ec6\u5730\u5740"],
        "phone": ["\u7535\u8bdd", "\u8054\u7cfb\u7535\u8bdd", "\u54a8\u8be2\u7535\u8bdd", "\u8054\u7cfb\u65b9\u5f0f"],
        "bedCount": ["\u5e8a\u4f4d", "\u5e8a\u4f4d\u6570"],
        "legalEntityName": ["\u6cd5\u5b9a\u4ee3\u8868\u4eba", "\u4e3b\u4f53", "\u8fd0\u8425\u4e3b\u4f53", "\u4e3e\u529e\u5355\u4f4d", "\u6cd5\u4eba"],
        "unifiedSocialCreditCode": ["\u7edf\u4e00\u793e\u4f1a\u4fe1\u7528\u4ee3\u7801", "\u4fe1\u7528\u4ee3\u7801"],
    }
    hints = {key: sorted({label for label in values if label in text}) for key, values in labels.items()}
    links: list[dict[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = urljoin(base_url, anchor.get("href", "").strip())
        if not href.startswith(("http://", "https://")):
            continue
        label = anchor.get_text(" ", strip=True)
        if len(links) < 100:
            links.append({"label": label[:120], "url": href})
    return {"title": title, "textLength": len(text), "links": links, "fieldHints": hints}


def write_capture(site_dir: Path, kind: str, result: dict[str, Any]) -> dict[str, Any]:
    body = result.pop("body", b"")
    raw_path = site_dir / f"{kind}.raw"
    raw_path.write_bytes(body)
    result["rawFile"] = raw_path.name
    result["rawSha256"] = sha256(body)
    return result


def classify_access(home: dict[str, Any], robots: dict[str, Any]) -> str:
    status = home.get("status")
    if status in {401, 403, 429}:
        return f"blocked_{status}"
    if status is None:
        return "unreachable"
    if status >= 500:
        return "server_error"
    if status != 200:
        return f"home_{status}"
    robots_status = robots.get("status")
    if robots_status in {401, 403, 429}:
        return f"home200_robots_{robots_status}"
    return "home200"


def audit(output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.5",
            "Cache-Control": "no-cache",
        }
    )
    sites: list[dict[str, Any]] = []
    for index, site in enumerate(SITES):
        name = safe_name(site)
        site_dir = output_dir / name
        site_dir.mkdir(parents=True, exist_ok=True)

        home = fetch(session, site)
        home_signals = extract_home_signals(home.get("body", b""), home.get("finalUrl") or site)
        home_meta = dict(home)
        home_meta["signals"] = home_signals
        home_meta = write_capture(site_dir, "home", home_meta)
        (site_dir / "home.meta.json").write_text(
            json.dumps(home_meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        time.sleep(INTER_REQUEST_DELAY_SECONDS)
        robots = fetch(session, urljoin(site, "/robots.txt"))
        robots_meta = write_capture(
            site_dir, "robots", dict(robots)
        )
        (site_dir / "robots.meta.json").write_text(
            json.dumps(robots_meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        sites.append(
            {
                "site": site,
                "host": name,
                "home": home_meta,
                "robots": robots_meta,
                "accessStatus": classify_access(home_meta, robots_meta),
                "listEntry": None,
                "detailPattern": None,
                "fieldsObserved": home_signals["fieldHints"],
                "companyEvidence": [],
                "licenseNotes": ["Homepage/robots audit only; no redistribution authorization inferred."],
            }
        )
        if index < len(SITES) - 1:
            time.sleep(INTER_REQUEST_DELAY_SECONDS)

    report = {
        "schemaVersion": 2,
        "capturedAtUtc": datetime.now(timezone.utc).isoformat(),
        "userAgent": USER_AGENT,
        "requestPolicy": {
            "requestsPerSite": 2,
            "serial": True,
            "interRequestDelaySeconds": INTER_REQUEST_DELAY_SECONDS,
            "noBypass": True,
            "noRetryOnRateLimit": True,
        },
        "sites": sites,
        "limitations": [
            "\u672c\u8f6e\u53ea\u5ba1\u8ba1\u9996\u9875\u548c robots.txt\uff0c\u4e0d\u4ee3\u8868\u673a\u6784\u5168\u91cf\u540d\u5f55\u3002",
            "\u5546\u4e1a\u7ad9\u70b9\u5b57\u6bb5\u987b\u4ee5\u5b98\u65b9\u6765\u6e90\u6216\u6388\u6743\u5de5\u5546\u6750\u6599\u72ec\u7acb\u6838\u9a8c\u540e\u624d\u80fd\u516c\u5f00\u3002",
            "403\u3001 429\u3001\u9a8c\u8bc1\u7801\u3001\u767b\u5f55\u5899\u6216 TLS/\u4ee3\u7406\u9519\u8bef\u4e0d\u4f1a\u88ab\u7ed5\u8fc7\u3002",
        ],
    }
    (output_dir / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.output)
    counts: dict[str, int] = {}
    for item in report["sites"]:
        status = item["accessStatus"]
        counts[status] = counts.get(status, 0) + 1
    print(json.dumps({"output": str(args.output), "sites": len(report["sites"]), "accessStatus": counts}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
