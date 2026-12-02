"""Offline contract tests for three private official HTML tables."""

import hashlib
import io
import sys
from contextlib import redirect_stdout
from unittest.mock import patch
import json
import runpy
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/parse-official-html-tables.py'
SOURCE_DIR = ROOT / 'data/private/official-html-lists/2026-11-19'


class OfficialHtmlTablesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(SCRIPT))

    def test_nested_display_table_is_counted_once_and_all_columns_survive(self):
        source = self.module['SOURCES'][0]
        headers = ''.join('<td>' + value + '</td>' for value in source['headers'])
        raw = ('<html><body><table><tr><td>outer title</td></tr><tr><td>'
               '<table><tr>' + headers + '</tr>'
               '<tr><td>1</td><td>甲养老院</td><td>甲区</td><td>甲路</td><td>123</td></tr>'
               '<tr><td>2</td><td>乙养老院</td><td>乙区</td><td>乙路</td><td>456</td></tr>'
               '</table></td></tr></table></body></html>').encode('utf-8')
        spec = {**source, 'expectedRows': 2}
        rows, table_index, skipped = self.module['extract_rows'](raw, spec)
        self.assertEqual((table_index, skipped, len(rows)), (1, 0, 2))
        self.assertEqual([row['htmlRow'] for row in rows], [2, 3])
        self.assertEqual(rows[0]['rawFields']['机构名称'], '甲养老院')
        self.assertEqual(rows[0]['rawFields']['联系电话'], '123')
        self.assertIsNone(rows[0]['statusSignal'])

    def test_rowspan_total_and_explicit_suspension_are_distinct(self):
        source = self.module['SOURCES'][1]
        headers = ''.join('<td>' + value + '</td>' for value in source['headers'])
        raw = ('<html><table><tr>' + headers + '</tr>'
               '<tr><td>1</td><td rowspan="2">甲街道（2家）</td><td>甲养老院</td>'
               + '<td>甲</td>' * 7 + '</tr>'
               '<tr><td>2</td><td>乙养老院</td>' + '<td>乙</td>' * 7 + '</tr>'
               '<tr><td>3</td><td>大陈镇（1家暂停运营）</td><td>丙养老院</td>'
               + '<td>丙</td>' * 7 + '</tr>'
               '<tr>' + '<td></td>' * 6 + '<td>3</td>' * 4 + '</tr></table></html>')
        rows, _, skipped = self.module['extract_rows'](
            raw.encode('utf-8'), {**source, 'expectedRows': 3})
        self.assertEqual((len(rows), skipped), (3, 1))
        self.assertEqual(rows[1]['rawFields']['所属辖区'], '甲街道（2家）')
        self.assertEqual(len(rows[1]['physicalCells']), 9)
        self.assertIsNone(rows[1]['statusSignal'])
        self.assertEqual(rows[2]['statusSignal'],
                         {'text': '暂停运营', 'evidenceField': '所属辖区'})

    def test_real_snapshots_are_hash_locked_and_no_duplicate_rows_are_counted(self):
        observations, sources = self.module['read_sources']()
        counts = {key: value['rowCount'] for key, value in sources.items()}
        self.assertEqual(counts, {'wenzhou-202606': 239,
                                  'jiaojiang-2026': 23,
                                  'hechuan-2026': 74})
        self.assertEqual(len(observations), 336)
        self.assertEqual(sum(row['statusSignal'] is not None for row in observations), 1)
        self.assertEqual(sources['wenzhou-202606']['skippedTotalRows'], 0)
        self.assertEqual(sources['jiaojiang-2026']['skippedTotalRows'], 1)
        self.assertEqual(len({(r['sourceKey'], r['sourceSequence']) for r in observations}), 336)
        self.assertTrue(all(len(r['rawFields']) == len(sources[r['sourceKey']]['headers'])
                            for r in observations))
        self.assertTrue(all(r['sourceSha256'] == sources[r['sourceKey']]['sha256']
                            for r in observations))
        self.assertTrue(all(r['publishedAt'] is not None for r in observations))

    def test_changed_sidecar_time_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            for source in self.module['SOURCES']:
                name = source['file']
                shutil.copy2(SOURCE_DIR / name, target / name)
                shutil.copy2(SOURCE_DIR / (name + '.source.json'),
                             target / (name + '.source.json'))
            sidecar = target / 'wenzhou-202606.html.source.json'
            changed = json.loads(sidecar.read_text(encoding='utf-8'))
            changed['capturedAtUtc'] = '2026-11-20T00:00:00+00:00'
            sidecar.write_text(json.dumps(changed, ensure_ascii=False), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'metadata SHA-256 differs'):
                self.module['read_sources'](target)

    def test_changed_html_fails_before_building_index(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            for source in self.module['SOURCES']:
                name = source['file']
                shutil.copy2(SOURCE_DIR / name, target / name)
                shutil.copy2(SOURCE_DIR / (name + '.source.json'),
                             target / (name + '.source.json'))
            changed = target / 'wenzhou-202606.html'
            changed.write_bytes(changed.read_bytes() + b'changed')
            with self.assertRaisesRegex(ValueError, 'SHA-256 differs'):
                self.module['read_sources'](target)

    def test_index_check_detects_tampering(self):
        observations, sources = self.module['read_sources']()
        data = self.module['build_index'](observations, sources)
        self.assertFalse(data['publishable'])
        self.assertEqual(data['audit']['totalRows'], 336)
        self.assertEqual(data['audit']['sourceDuplicateNameKeys'], {})
        encoded = self.module['serialize_index'](data)
        self.assertEqual(json.loads(encoded)['audit']['totalRows'], 336)
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'candidate-index.json'
            target.write_bytes(encoded)
            main = self.module['main']
            original = main.__globals__['OUTPUT_FILE']
            main.__globals__['OUTPUT_FILE'] = target
            try:
                with patch.object(sys, 'argv', ['parse-official-html-tables.py', '--check']):
                    with redirect_stdout(io.StringIO()):
                        main()
                    target.write_bytes(encoded + b'tampered')
                    with self.assertRaisesRegex(ValueError, 'candidate index missing or differs'):
                        main()
            finally:
                main.__globals__['OUTPUT_FILE'] = original


if __name__ == '__main__':
    unittest.main()
