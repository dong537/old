from __future__ import annotations

import re
from datetime import date
from typing import Iterable
from urllib.parse import SplitResult, parse_qs, urlencode, urljoin, urlsplit, urlunsplit

from lxml.html import HtmlElement


ANNOUNCEMENT_HOST = 'www.ccgp.gov.cn'
SEARCH_HOST = 'search.ccgp.gov.cn'
SEARCH_PATH = '/bxsearch'
ANNOUNCEMENT_PATH = re.compile(r'/cggg/(?:dfgg|zygg)/([a-z]+)/([0-9]{6})/t([0-9]{8})_[0-9]+\.htm', re.I)
NOTICE_TYPES = {
    'gkzb': 'tender', 'yqzb': 'tender', 'jzxcs': 'tender', 'jzxtp': 'tender', 'xjgg': 'tender',
    'zbgg': 'award', 'cjgg': 'award',
}
DATE_PATTERN = re.compile(r'(?<![0-9])([0-9]{4})[-/.年月]([0-9]{1,2})[-/.月]([0-9]{1,2})(?:日)?(?![0-9])')
AMOUNT_PATTERN = re.compile(r'^(?:[¥￥]\s*)?[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?\s*(?:亿元|万元|元)(?:\s*[（(]人民币[）)])?')
NAME_LABELS = ('采购项目名称', '项目名称')
NUMBER_LABELS = ('项目编号', '采购项目编号', '招标编号')
REGION_LABELS = ('行政区域',)
DEADLINE_LABELS = ('提交投标文件截止时间', '投标截止时间', '响应文件提交截止时间', '递交响应文件截止时间', '截止时间')
AMOUNT_LABELS = {
    'tender': ('预算金额', '项目预算', '采购预算'),
    'award': ('总中标金额', '总成交金额', '中标（成交）金额', '中标金额', '成交金额'),
}
FIELD_LABELS = frozenset((*NAME_LABELS, *NUMBER_LABELS, *REGION_LABELS, *DEADLINE_LABELS, *AMOUNT_LABELS['tender'], *AMOUNT_LABELS['award']))


def _https_parts(url: str, host: str, *, allow_http: bool = False) -> SplitResult | None:
    try:
        parsed = urlsplit(url)
    except ValueError:
        return None
    schemes = {'https', 'http'} if allow_http else {'https'}
    return parsed if parsed.scheme in schemes and parsed.netloc.lower() == host else None


def _notice_parts(url: str) -> tuple[str, str, str] | None:
    parsed = _https_parts(url, ANNOUNCEMENT_HOST, allow_http=True)
    route = ANNOUNCEMENT_PATH.fullmatch(parsed.path) if parsed else None
    notice_type = route[1].lower() if route else ''
    if not route or notice_type not in NOTICE_TYPES or route[2] != route[3][:6]:
        return None
    try:
        published = date(int(route[3][:4]), int(route[3][4:6]), int(route[3][6:8]))
    except ValueError:
        return None
    return parsed.path, NOTICE_TYPES[notice_type], published.isoformat()


def search_urls(source_url: str, keywords: Iterable[str], start_date: str, end_date: str) -> list[str]:
    """Build bounded, first-page government procurement search URLs."""
    source = _https_parts(source_url, ANNOUNCEMENT_HOST)
    if source is None or source.path not in {'', '/'} or source.query or source.fragment:
        raise ValueError('中国政府采购网搜索需要官方首页作为入口。')
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)
    if end < start:
        raise ValueError('采购搜索结束日期早于开始日期。')

    params = {
        'searchtype': '1', 'page_index': '1', 'bidSort': '0', 'buyerName': '',
        'projectId': '', 'pinMu': '0', 'bidType': '0', 'dbselect': 'bidx',
        'start_time': start.isoformat().replace('-', ':'),
        'end_time': end.isoformat().replace('-', ':'), 'timeType': '6',
        'displayZone': '', 'zoneId': '', 'pppStatus': '0', 'agentName': '',
    }
    cleaned = dict.fromkeys(keyword.strip() for keyword in keywords if keyword.strip())
    return [urlunsplit(('https', SEARCH_HOST, SEARCH_PATH, urlencode({**params, 'kw': keyword}), '')) for keyword in cleaned]


def _search_parts(url: str) -> SplitResult | None:
    parsed = _https_parts(url, SEARCH_HOST)
    return parsed if parsed and parsed.path == SEARCH_PATH else None


def _text(node: HtmlElement) -> str:
    return ' '.join(node.text_content().split())


def result_links(root: HtmlElement, page_url: str) -> list[str]:
    """Return only canonical announcement links from the procurement result list."""
    if not _search_parts(page_url):
        return []
    results = root.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " vT-srch-result-list-bid ")]//a[@href]')
    links = {}
    for link in results:
        href = link.get('href').strip()
        parsed = _notice_parts(urljoin(page_url, href))
        if parsed:
            canonical = urlunsplit(('https', ANNOUNCEMENT_HOST, parsed[0], '', ''))
            links[canonical] = None
    return list(links)


def next_page(root: HtmlElement, page_url: str) -> str | None:
    """Follow an explicit next link while preserving the search filters."""
    current = _search_parts(page_url)
    if not current:
        return None
    current_query = parse_qs(current.query, keep_blank_values=True)
    current_page = current_query.pop('page_index', [])
    if len(current_page) != 1 or not re.fullmatch(r'[1-9][0-9]{0,5}', current_page[0]):
        return None
    for link in root.xpath('//a[@href]'):
        if 'next' not in (link.get('rel') or '').lower().split() and _text(link) not in {'下一页', '下页'}:
            continue
        target = _search_parts(urljoin(page_url, link.get('href').strip()))
        if not target:
            continue
        target_query = parse_qs(target.query, keep_blank_values=True)
        target_page = target_query.pop('page_index', [])
        if target_query == current_query and target_page == [str(int(current_page[0]) + 1)]:
            return urlunsplit(('https', SEARCH_HOST, SEARCH_PATH, target.query, ''))
    return None


def _fields(root: HtmlElement) -> dict[str, str]:
    fields = {}
    for row in root.xpath('//tr'):
        cells = [_text(cell) for cell in row.xpath('./th|./td')]
        for label, value in zip(cells, cells[1:]):
            label = label.rstrip(':： ')
            if label in FIELD_LABELS and value and value.rstrip(':： ') not in FIELD_LABELS:
                fields.setdefault(label, value)

    detail = root.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " vF_detail_content ")]')
    for container in detail:
        for paragraph in container.xpath('.//p|.//li'):
            label, separator, value = _text(paragraph).replace('：', ':', 1).partition(':')
            if separator and label.strip() in FIELD_LABELS and value.strip():
                fields.setdefault(label.strip(), value.strip())
    return fields


def _first(fields: dict[str, str], labels: Iterable[str]) -> str | None:
    return next((fields[label] for label in labels if label in fields and fields[label] not in {'无', '暂无', '-', '—', '/'}), None)


def _source_date(value: str | None) -> str | None:
    match = DATE_PATTERN.search(value or '')
    if match:
        try:
            return date(*map(int, match.groups())).isoformat()
        except ValueError:
            pass
    return None


def announcement(root: HtmlElement, page_url: str) -> dict[str, str] | None:
    """Project public procurement facts from a canonical tender or award page."""
    parsed = _notice_parts(page_url)
    if not parsed:
        return None
    page_text = _text(root)
    if any(marker in page_text for marker in ('访问过于频繁', '请求过于频繁', '安全验证', '验证码')):
        return None
    _, status, route_date = parsed
    fields = _fields(root)
    headings = root.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " vF_detail_header ")]//*[self::h1 or self::h2]')
    name = _first(fields, NAME_LABELS) or next(filter(None, map(_text, headings)), None)
    if not name:
        return None
    publication_times = root.xpath('//*[contains(concat(" ", normalize-space(@class), " "), " vF_detail_time ")]')
    published_at = next(filter(None, (_source_date(_text(node)) for node in publication_times)), route_date)
    output = {'name': name, 'publishedAt': published_at, 'status': status}
    for key, labels in (('projectNumber', NUMBER_LABELS), ('region', REGION_LABELS)):
        value = _first(fields, labels)
        if value:
            output[key] = value
    amount = AMOUNT_PATTERN.match(_first(fields, AMOUNT_LABELS[status]) or '')
    if amount:
        output['amount'] = amount[0].strip()
    if status == 'tender':
        end_date = _source_date(_first(fields, DEADLINE_LABELS))
        if end_date:
            output['endDate'] = end_date
    return output
