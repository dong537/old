"""Read public source documents and keep the evidence out of the public tree."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser


USER_AGENT = "EldercareSources/1.0 (+https://github.com/dong537/old)"
MAX_BYTES = 18 * 1024 * 1024
BLOCK_STATUSES = {401, 403, 429, 451}
CHALLENGE = re.compile(r"访问过于频繁|请完成安全验证|正在进行安全验证|人机验证|访问受限|请(?:先|输入)验证码|访问被拒绝|access denied|verify you are human", re.I)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(data):
    return sha256(data).hexdigest()


def write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(data)
    try:
        os.replace(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


def write_json(path, value):
    write_bytes(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def allowed(url, hosts):
    try:
        target = urlsplit(url)
        return (target.scheme == "https" and target.hostname in hosts
                and target.port in (None, 443) and not target.username
                and not target.password and not target.fragment)
    except ValueError:
        return False


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class Fetcher:
    def __init__(self, directory, delay, timeout, refresh):
        self.directory = directory
        self.delay = delay
        self.timeout = timeout
        self.refresh = refresh
        self.robots_cache = {}
        self.last_request = {}
        self.host_block = set()
        self.opener = build_opener(NoRedirect())

    def request(self, url):
        host = urlsplit(url).netloc
        sleep(max(0, self.delay - (monotonic() - self.last_request.get(host, 0))))
        self.last_request[host] = monotonic()
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            response = self.opener.open(request, timeout=self.timeout)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read(MAX_BYTES + 1)

    def robots(self, url):
        origin = f"https://{urlsplit(url).netloc}"
        if origin not in self.robots_cache:
            robots_url = origin + "/robots.txt"
            try:
                code, headers, body = self.request(robots_url)
                if code in {301, 302, 303, 307, 308}:
                    target = urljoin(robots_url, headers.get("Location", ""))
                    if allowed(target, {urlsplit(url).hostname}) and target != robots_url:
                        code, headers, body = self.request(target)
                if code in {404, 410}:
                    body = b""
                if ((code not in {200, 404, 410}) or len(body) > MAX_BYTES
                        or body.lstrip().lower().startswith((b"<html", b"<!doctype html"))):
                    self.robots_cache[origin] = (None, f"robots-http-{code}")
                else:
                    parser = RobotFileParser(robots_url)
                    parser.parse(body.decode("utf-8-sig", errors="replace").splitlines())
                    self.robots_cache[origin] = (parser, None)
                    wait = parser.crawl_delay(USER_AGENT)
                    rate = parser.request_rate(USER_AGENT)
                    self.delay = max(self.delay, wait or 0, rate.seconds / rate.requests if rate and rate.requests else 0)
            except (URLError, OSError, ValueError) as error:
                self.robots_cache[origin] = (None, f"robots-unavailable: {error}")
        parser, error = self.robots_cache[origin]
        if error:
            return error
        return None if parser.can_fetch(USER_AGENT, url) else "robots-disallow"

    def get(self, source_id, url, hosts):
        folder = self.directory / source_id
        receipt_path = folder / "receipts" / f"{digest(url.encode())}.json"
        if not self.refresh and receipt_path.exists():
            cached = read_json(receipt_path)
            if cached["state"] == "ok":
                read_body(self.directory, cached)
            return cached
        receipt = {"sourceId": source_id, "url": url, "observedAt": now(), "state": "error"}
        target = url
        try:
            for _ in range(5):
                if not allowed(target, hosts):
                    receipt.update(state="blocked", reason="redirect-outside-source")
                    break
                if urlsplit(target).hostname in self.host_block:
                    receipt.update(state="blocked", reason="host-blocked-this-run")
                    break
                robots_error = self.robots(target)
                if robots_error:
                    receipt.update(state="blocked", reason=robots_error)
                    break
                code, headers, body = self.request(target)
                content_type = headers.get("Content-Type", "")
                receipt.update(httpStatus=code, finalUrl=target, contentType=content_type)
                if code in {301, 302, 303, 307, 308} and headers.get("Location"):
                    target = urljoin(target, headers["Location"])
                    continue
                if len(body) > MAX_BYTES:
                    receipt.update(reason="response-too-large")
                    break
                body_hash = digest(body)
                body_path = folder / "responses" / body_hash
                if not body_path.exists():
                    write_bytes(body_path, body)
                receipt.update(sha256=body_hash, bytes=len(body))
                challenge = False
                if "html" in content_type.lower() or body.lstrip().startswith(b"<"):
                    for encoding in ("utf-8", "gb18030"):
                        if CHALLENGE.search(body.decode(encoding, errors="replace")):
                            challenge = True
                            break
                if code in BLOCK_STATUSES or challenge:
                    self.host_block.add(urlsplit(target).hostname)
                    receipt.update(state="blocked", reason="access-challenge" if challenge else f"http-{code}")
                elif code == 200 and body:
                    receipt.update(state="ok")
                else:
                    receipt.update(reason=f"http-{code}" if code != 200 else "empty-response")
                break
            else:
                receipt.update(reason="redirect-limit")
        except (URLError, OSError, ValueError) as error:
            receipt.update(reason=str(error))
        write_json(receipt_path, receipt)
        return receipt


def read_body(directory, receipt):
    path = directory / receipt["sourceId"] / "responses" / receipt["sha256"]
    data = path.read_bytes()
    if digest(data) != receipt["sha256"] or len(data) != receipt["bytes"]:
        raise ValueError(f"Response does not match receipt: {path}")
    return data
