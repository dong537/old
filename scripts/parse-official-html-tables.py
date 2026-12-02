"""Parse three locked official HTML snapshots into a private candidate index.

This does not establish current operation, institution identity, or republication rights.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from lxml import html


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / 'data/private/official-html-lists/2026-11-19'
OUTPUT_FILE = SOURCE_DIR / 'candidate-index.json'
SOURCES = (
    {'key': 'wenzhou-202606', 'file': 'wenzhou-202606.html',
     'sourcePage': 'https://www.wenzhou.gov.cn/col/col1229696361/art/2026/art_028ba3f500604e4592bcfc105412e69e.html',
     'sha256': '5b64123da393dae56fe941a7b13a6b259bd758e5330028aa045dee760964765c',
     'metadataSha256': 'f35157d48587f56d146df775f58a8ce11f20c89fc837e9c15560e32b185e442e',
     'title': '2026年06月全市养老服务机构列表',
     'headers': ('序号', '机构名称', '区域名称', '登记地址', '联系电话'),
     'nameColumn': '机构名称', 'expectedRows': 239, 'expectedSkippedTotalRows': 0,
     'publishedAt': '2026-06-12', 'geographicScope': '浙江省温州市全市名录'},
    {'key': 'jiaojiang-2026', 'file': 'jiaojiang-2026.html',
     'sourcePage': 'https://www.jj.gov.cn/col/col1229787888/art/2026/art_712b7198a3a9446e8797688a85ad61f2.html',
     'sha256': 'a78b054d456b5cfa517bdfcec76811e3acb311a260a8d17bbb525eca3f9c699e',
     'metadataSha256': '9c1ef22a200136506d6cdaa7dcdf89c35a3e7743a68009f63b7febd6390e4ff3',
     'title': '2026年养老机构基本信息表',
     'headers': ('序号', '所属辖区', '机构名称', '机构法人', '机构负责人',
                 '养老机构地址', '总床位数', '护理型床位数', '普通型床位数',
                 '其中：认知障碍床位数'),
     'nameColumn': '机构名称', 'expectedRows': 23, 'expectedSkippedTotalRows': 1,
     'publishedAt': '2026-07-14', 'geographicScope': '浙江省台州市椒江区名录'},
    {'key': 'hechuan-2026', 'file': 'hechuan-2026.html',
     'sourcePage': 'https://www.hc.gov.cn/bmjd/bm_100475/mzj/zwgk_101251/jczwgkzl/ylfwlyjczw/ylfwjgxxgk/202608/t20260818_15947642.html',
     'sha256': '2eb2bc5ac0fd20091436115dfcc94ba6785847dca1597d48f44fa04c3e8205ab',
     'metadataSha256': '514b15ff00cecfaad45c3bb0d37abf5d1aebe11c5612f3d3a2a7d298cc0c05ca',
     'title': '重庆市合川区养老服务机构备案名单（2026年）_重庆市合川区人民政府',
     'headers': ('序号', '机构名称', '机构地址', '备案时间', '备案编号',
                 '备案床位（张）', '价格区间（元）', '联系电话'),
     'nameColumn': '机构名称', 'expectedRows': 74, 'expectedSkippedTotalRows': 0,
     'publishedAt': '2026-08-18', 'geographicScope': '重庆市合川区备案名单'},
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cell_text(cell) -> str:
    return ''.join(cell.itertext()).strip()


def direct_rows(table) -> list:
    return table.xpath('./tr|./tbody/tr|./thead/tr')


def expand_row(row, spans: dict[int, tuple[str, int]], width: int) -> tuple[list[str], list[str]]:
    grid: list[str | None] = [None] * width
    for column, (value, remaining) in list(spans.items()):
        grid[column] = value
        if remaining == 1:
            del spans[column]
        else:
            spans[column] = (value, remaining - 1)
    physical = []
    column = 0
    for cell in row.xpath('./td|./th'):
        value = cell_text(cell)
        physical.append(value)
        while column < width and grid[column] is not None:
            column += 1
        try:
            colspan = int(cell.get('colspan') or '1')
            rowspan = int(cell.get('rowspan') or '1')
        except ValueError as error:
            raise ValueError('invalid HTML cell span') from error
        if colspan < 1 or rowspan < 1 or column + colspan > width:
            raise ValueError('HTML table span exceeds header width')
        for target in range(column, column + colspan):
            if grid[target] is not None:
                raise ValueError('overlapping HTML table spans')
            grid[target] = value
            if rowspan > 1:
                spans[target] = (value, rowspan - 1)
        column += colspan
    if any(value is None for value in grid):
        raise ValueError('HTML row width differs from header')
    return [value for value in grid if value is not None], physical


def total_row(fields: dict[str, str], key: str, is_last: bool) -> bool:
    if key != 'jiaojiang-2026' or not is_last:
        return False
    values = list(fields.values())
    return (all(not value for value in values[:6])
            and all(re.fullmatch(r'[0-9]+', value) for value in values[6:]))


def status_signal(fields: dict[str, str]) -> dict | None:
    for label in ('所属辖区', '机构名称', '区域名称'):
        value = fields.get(label) or ''
        for token in ('暂停运营', '停止运营', '暂停营业', '停业', '停办'):
            if token in value:
                return {'text': token, 'evidenceField': label}
    return None


def extract_rows(raw: bytes, spec: dict) -> tuple[list[dict], int, int]:
    document = html.fromstring(raw, parser=html.HTMLParser(encoding='utf-8'))
    matches = []
    for index, table in enumerate(document.xpath('//table')):
        rows = direct_rows(table)
        if rows:
            headers = tuple(cell_text(cell) for cell in rows[0].xpath('./td|./th'))
            if headers == spec['headers']:
                matches.append((index, rows))
    if len(matches) != 1:
        raise ValueError(f"{spec['key']}: expected one exact-header table, got {len(matches)}")
    table_index, rows = matches[0]
    spans: dict[int, tuple[str, int]] = {}
    observations = []
    skipped = 0
    for html_row, row in enumerate(rows[1:], start=2):
        values, physical = expand_row(row, spans, len(spec['headers']))
        fields = dict(zip(spec['headers'], values))
        if total_row(fields, spec['key'], html_row == len(rows)):
            skipped += 1
            continue
        sequence_text = fields['序号']
        if not re.fullmatch(r'[0-9]+', sequence_text):
            raise ValueError(f"{spec['key']}: HTML row {html_row} has invalid sequence")
        sequence = int(sequence_text)
        if sequence != len(observations) + 1:
            raise ValueError(f"{spec['key']}: HTML row {html_row} breaks sequence")
        name = fields[spec['nameColumn']]
        if not name:
            raise ValueError(f"{spec['key']}: HTML row {html_row} lacks name")
        observations.append({'htmlTableIndex': table_index, 'htmlRow': html_row,
                             'sourceSequence': sequence, 'name': name,
                             'rawFields': fields, 'physicalCells': physical,
                             'statusSignal': status_signal(fields)})
    if spans:
        raise ValueError(f"{spec['key']}: HTML rowspans extend beyond table")
    if len(observations) != spec['expectedRows'] or skipped != spec['expectedSkippedTotalRows']:
        raise ValueError(f"{spec['key']}: unexpected row/total counts")
    return observations, table_index, skipped


def read_sources(source_dir: Path = SOURCE_DIR) -> tuple[list[dict], dict[str, dict]]:
    observations = []
    sources = {}
    for spec in SOURCES:
        path = source_dir / spec['file']
        raw = path.read_bytes()
        digest = sha256(raw)
        if digest != spec['sha256']:
            raise ValueError(f"{spec['key']}: official HTML SHA-256 differs")
        metadata_bytes = (source_dir / (spec['file'] + '.source.json')).read_bytes()
        if sha256(metadata_bytes) != spec['metadataSha256']:
            raise ValueError(f"{spec['key']}: source metadata SHA-256 differs")
        sidecar = json.loads(metadata_bytes.decode('utf-8'))
        expected = {'sourceKey': spec['key'], 'file': spec['file'],
                    'sourcePage': spec['sourcePage'], 'responseUrl': spec['sourcePage'],
                    'httpStatus': 200, 'bytes': len(raw), 'sha256': digest,
                    'title': spec['title'], 'publishedAt': spec['publishedAt'],
                    'publicationEvidence': 'meta[name=PubDate]',
                    'reusePermissionVerified': False}
        if any(sidecar.get(key) != value for key, value in expected.items()):
            raise ValueError(f"{spec['key']}: source sidecar differs")
        try:
            captured = datetime.fromisoformat(sidecar['capturedAtUtc'])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{spec['key']}: invalid capture time") from error
        if captured.tzinfo is None:
            raise ValueError(f"{spec['key']}: capture time lacks timezone")
        document = html.fromstring(raw, parser=html.HTMLParser(encoding='utf-8'))
        title = document.xpath('string(//title)').strip()
        published = document.xpath('//meta[translate(@name,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")="pubdate"]/@content')
        if title != spec['title'] or len(published) != 1 or published[0].strip() != sidecar.get('publicationRaw'):
            raise ValueError(f"{spec['key']}: HTML title or publication evidence differs")
        rows, table_index, skipped = extract_rows(raw, spec)
        for row in rows:
            observations.append({'sourceKey': spec['key'], 'sourcePage': spec['sourcePage'],
                                 'sourceSha256': digest, 'capturedAtUtc': sidecar['capturedAtUtc'],
                                 'publishedAt': spec['publishedAt'],
                                 'geographicScope': spec['geographicScope'],
                                 'sourceAsOf': None, 'identityConfirmed': False,
                                 **row})
        sources[spec['key']] = {'sourcePage': spec['sourcePage'], 'file': spec['file'],
                                'sha256': digest, 'bytes': len(raw),
                                'capturedAtUtc': sidecar['capturedAtUtc'],
                                'publishedAt': spec['publishedAt'],
                                'publicationRaw': sidecar['publicationRaw'],
                                'geographicScope': spec['geographicScope'],
                                'headers': list(spec['headers']), 'htmlTableIndex': table_index,
                                'rowCount': len(rows), 'skippedTotalRows': skipped,
                                'reusePermissionVerified': False}
    return observations, sources


def name_key(value: str) -> str:
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value))


def build_index(observations: list[dict], sources: dict[str, dict]) -> dict:
    duplicate_keys = {}
    for source_key in sources:
        counts = Counter(name_key(row['name']) for row in observations
                         if row['sourceKey'] == source_key)
        duplicates = {key: count for key, count in counts.items() if count > 1}
        if duplicates:
            duplicate_keys[source_key] = duplicates
    return {'schemaVersion': 1, 'kind': 'private-official-html-source-observations',
            'publishable': False, 'identityConfirmed': False,
            'sources': sources, 'observations': observations,
            'audit': {'totalRows': len(observations),
                      'sourceRows': {key: source['rowCount'] for key, source in sources.items()},
                      'sourceDuplicateNameKeys': duplicate_keys,
                      'explicitStatusSignalRows': sum(row['statusSignal'] is not None
                                                      for row in observations)}}


def serialize_index(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode('utf-8')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    observations, sources = read_sources()
    data = serialize_index(build_index(observations, sources))
    if args.check:
        if not OUTPUT_FILE.is_file() or OUTPUT_FILE.read_bytes() != data:
            raise ValueError('candidate index missing or differs from locked inputs')
    else:
        with OUTPUT_FILE.open('xb') as stream:
            stream.write(data)
    print(json.dumps({'rows': len(observations),
                      'bySource': {key: item['rowCount'] for key, item in sources.items()},
                      'sha256': sha256(data), 'check': args.check}, ensure_ascii=False))


if __name__ == '__main__':
    main()

