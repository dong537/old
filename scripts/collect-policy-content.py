#!/usr/bin/env python3
"""采集全国养老服务信息平台「政策与内容」栏目的内容，存成静态 JSON。

来源接口（前缀 /ylxxptapi，签名 MD5(key+"ylfwxxpt"+ts+nonce)）：
  - 资讯 informationPage（type 04）
  - 政策 policyPage（type 02）
  - 法规 lawPage（type 01）
  - 标准 standardPage（type 03）
  - 安全教育 page?type=12

输出：public/data/policy-content/ 下的 manifest + 分块 JSON。
列表含标题/来源/文号/时间；详情含全文 content（HTML 富文本）。

并发说明：详情抓取使用有限并发（默认 4），带指数退避重试；
对来源站点的压力与旧版顺序抓取相当，请勿调大并发。
"""
import hashlib
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import requests

KEY = "fc7bf098ad854022aa9a4b95261a03b6"
BASE = "https://yanglao.mca.gov.cn/ylxxptapi/mhpt/mhcontent/"
ROOT = Path(__file__).resolve().parent.parent  # eldercare-sources
OUT_DIR = ROOT / "public" / "data" / "policy-content"
MAX_WORKERS = 4
MAX_RETRIES = 3

# 栏目定义：key -> (接口, 类型名, 官方 type 值)
SECTIONS = [
    ("zhengce", "policyPage", "政策文件", "02"),
    ("fagui", "lawPage", "法律法规", "01"),
    ("biaozhun", "standardPage", "标准规范", "03"),
    ("zixun", "informationPage", "资讯动态", "04"),
    ("anquan", "page", "安全提示", "12"),
]

_local = threading.local()


def session() -> requests.Session:
    """每线程复用连接，减少 TLS 握手开销。"""
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session


def auth_headers() -> dict:
    ts = str(int(time.time() * 1000))
    nonce = str(uuid.uuid4())
    sig = hashlib.md5((KEY + "ylfwxxpt" + ts + nonce).encode()).hexdigest()
    return {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
        "Content-Type": "application/x-www-form-urlencoded",
        "X-Auth-Key": KEY,
        "X-Auth-Timestamp": ts,
        "X-Auth-Nonce": nonce,
        "X-Auth-Signature": sig,
    }


def post(url: str, data: str) -> dict:
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            r = session().post(url, data=data, headers=auth_headers(), timeout=30)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            body = r.json()
            if body.get("code") != 0:
                raise RuntimeError(f"code {body.get('code')}: {body.get('msg')}")
            return body.get("data") or {}
        except (requests.RequestException, ValueError, RuntimeError) as error:
            last_error = error
            if attempt < MAX_RETRIES - 1:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"重试 {MAX_RETRIES} 次仍失败：{last_error}")


def fetch_detail(rec: dict) -> tuple[str, dict]:
    rid = rec.get("id")
    try:
        return rid, post(BASE + "get", f"id={rid}")
    except Exception as error:
        print(f"  ! 详情失败 {str(rid)[:8]} {error}")
        return rid, {}


def clean_item(rec: dict, section_key: str) -> dict:
    """只保留展示需要的字段，剔除内部字段与空值。"""
    keep = ["id", "title", "source", "docNo", "releaseTime", "theme", "standardType", "content", "fileName"]
    out = {k: rec.get(k) for k in keep if rec.get(k) not in (None, "")}
    out["section"] = section_key
    return out


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {"schemaVersion": 1, "capturedAt": date.today().isoformat(), "sections": [], "items": []}
    all_items = {}

    for key, endpoint, label, otype in SECTIONS:
        # 拉列表（分页 size=100，一次拿全）
        page = post(BASE + endpoint, "current=1&size=100" + (f"&type={otype}" if endpoint == "page" else ""))
        records = page.get("records") or []
        total = page.get("total", len(records))
        print(f"[{label}] 列表 total={total} 本页={len(records)}")

        # 并发拉详情全文；单条失败不中断整栏目
        details: dict[str, dict] = {}
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = [pool.submit(fetch_detail, rec) for rec in records]
            for done, future in enumerate(as_completed(futures), 1):
                rid, detail = future.result()
                details[rid] = detail
                if done % 20 == 0 or done == len(records):
                    print(f"  {done}/{len(records)}")

        items = []
        for rec in records:
            rid = rec.get("id")
            detail = details.get(rid) or {}
            merged = clean_item(rec, key)
            # 详情里的 content 覆盖列表的空 content
            if detail.get("content"):
                merged["content"] = detail["content"]
            if detail.get("source") and "source" not in merged:
                merged["source"] = detail["source"]
            if detail.get("docNo") and "docNo" not in merged:
                merged["docNo"] = detail["docNo"]
            if detail.get("releaseTime") and "releaseTime" not in merged:
                merged["releaseTime"] = detail["releaseTime"]
            items.append(merged)
            all_items[rid] = merged

        # 写分块文件
        chunk_path = OUT_DIR / f"{key}.v1.json"
        chunk_path.write_text(json.dumps({"section": key, "label": label, "items": items}, ensure_ascii=False), encoding="utf-8")
        manifest["sections"].append({"key": key, "label": label, "count": len(items)})
        print(f"[{label}] 写入 {chunk_path.name} ({len(items)} 条)")

    manifest["totalCount"] = len(all_items)
    (OUT_DIR / "manifest.v1.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    print(f"\n完成：共 {manifest['totalCount']} 条，输出 {OUT_DIR}")


if __name__ == "__main__":
    main()
