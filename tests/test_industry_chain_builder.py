import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("build_industry_chain", ROOT / "scripts/build-industry-chain.py")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


def archived_receipt(directory, source_id, url, body, content_type="text/html; charset=utf-8"):
    digest = hashlib.sha256(body).hexdigest()
    path = directory / source_id / "responses" / digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return {
        "sourceId": source_id,
        "finalUrl": url,
        "observedAt": "2026-12-19T15:00:00Z",
        "contentType": content_type,
        "sha256": digest,
        "bytes": len(body),
    }


class IndustryChainBuilderTest(unittest.TestCase):
    def test_rating_list_preserves_group_and_stable_ids(self):
        body = """<main id="ivs_content"><p>五级养老机构（★★★★★）</p><p>上海市第一社会福利院</p>
          <p>上海市第二社会福利院</p><p>四级养老机构（★★★★）</p><p>上海护理院</p></main>""".encode()
        with tempfile.TemporaryDirectory() as temporary:
            builder_private = Path(temporary)
            original_private = BUILDER.PRIVATE
            BUILDER.PRIVATE = builder_private
            try:
                receipt = archived_receipt(builder_private, "G07", "https://mzj.sh.gov.cn/list.html", body)
                registry = {"sources": [{"id": "G07", "name": "等级评定", "url": receipt["finalUrl"]}],
                            "items": [{"id": f"EL-{number:03d}", "sourceIds": ["G07"]} for number in (10, 11)]}
                records = BUILDER.records_from_g07(registry, receipt)
            finally:
                BUILDER.PRIVATE = original_private

        self.assertEqual([("上海市第一社会福利院", "5"), ("上海市第二社会福利院", "5"),
                          ("上海护理院", "4")],
                         sorted((record["name"], record["rating"]) for record in records))
        self.assertEqual(len(records), len({record["id"] for record in records}))
        self.assertTrue(all(record["itemIds"] == [10, 11] for record in records))

    def test_procurement_record_uses_official_fields_without_contact_data(self):
        url = "https://www.ccgp.gov.cn/cggg/dfgg/gkzb/202611/t20261105_27627779.htm"
        body = """<html><div class="vF_detail_header"><h2>养老辅具采购项目</h2></div>
          <span class="vF_detail_time">2026-11-05</span><div class="vF_detail_content">
          <p>项目编号：PUBLIC-01</p><p>行政区域：上海市</p><p>预算金额：20 万元</p>
          <p>项目联系人：私人姓名</p><p>项目联系电话：13800000000</p></div></html>""".encode()
        with tempfile.TemporaryDirectory() as temporary:
            builder_private = Path(temporary)
            original_private = BUILDER.PRIVATE
            BUILDER.PRIVATE = builder_private
            try:
                receipt = archived_receipt(builder_private, "G23", url, body)
                registry = {"sources": [{"id": "G23", "name": "采购示例", "url": url}],
                            "items": [{"id": "EL-054", "sourceIds": ["G12"]}]}
                record = BUILDER.records_from_procurement(registry, "G23", receipt)[0]
            finally:
                BUILDER.PRIVATE = original_private

        self.assertEqual("procurement", record["kind"])
        self.assertEqual("PUBLIC-01", record["projectNumber"])
        self.assertEqual([54], record["itemIds"])
        serialized = json.dumps(record, ensure_ascii=False)
        self.assertNotIn("私人姓名", serialized)
        self.assertNotIn("13800000000", serialized)

    def test_exhibitors_are_separate_companies_without_contact_fields(self):
        body = """<ul class="exhibitions-list"><li>
          <a>养老辅具创新有限公司 国家及地区：中国 展位号：A01 参展品类：助行移动辅具、养老用品和服务</a>
          <a>康复护理科技有限公司 国家及地区：中国 展位号：B02 参展品类：康复设备</a>
        </li></ul>""".encode()
        with tempfile.TemporaryDirectory() as temporary:
            private = Path(temporary)
            original = BUILDER.PRIVATE
            BUILDER.PRIVATE = private
            try:
                receipt = archived_receipt(private, "G18", "https://www.crexpo.cn/exhibition?cate_id=7", body)
                registry = {"sources": [{"id": "G18", "name": "展商列表", "url": receipt["finalUrl"]}],
                            "items": [{"id": "EL-035", "sourceIds": ["G18"]}]}
                records = BUILDER.records_from_g18(registry, receipt)
            finally:
                BUILDER.PRIVATE = original

        self.assertEqual(2, len(records))
        self.assertEqual({"养老辅具创新有限公司", "康复护理科技有限公司"}, {record["name"] for record in records})
        self.assertEqual({"exhibition-listed"}, {record["status"] for record in records})
        self.assertTrue(all(record["itemIds"] == [35] for record in records))

    def test_assistive_rental_points_omit_contact_columns(self):
        body = """<table><tr><th>租赁点名称</th><th>租赁点类型</th><th>所属区</th><th>所属街镇</th>
          <th>详细地址</th><th>开放时间</th><th>服务商</th><th>咨询电话</th><th>服务商联系方式</th>
          <th>服务商联系人</th><th>开放状态</th></tr>
          <tr><td>长宁区新华路街道社区辅具租赁点</td><td>综合为老服务中心</td><td>长宁区</td>
          <td>新华路街道</td><td>番禺路222号</td><td>08:30-17:00</td><td>租赁服务有限公司</td>
          <td>12345678</td><td>13900000000</td><td>私人姓名</td><td>正常</td></tr></table>""".encode()
        with tempfile.TemporaryDirectory() as temporary:
            private = Path(temporary)
            original = BUILDER.PRIVATE
            BUILDER.PRIVATE = private
            try:
                receipt = archived_receipt(private, "G20", "https://mzj.sh.gov.cn/rental.html", body)
                registry = {"sources": [{"id": "G20", "name": "辅具租赁点", "url": receipt["finalUrl"]}],
                            "items": [{"id": "EL-039", "sourceIds": ["G20"]}]}
                record = BUILDER.records_from_g20(registry, receipt)[0]
            finally:
                BUILDER.PRIVATE = original

        self.assertEqual("租赁服务有限公司", record["organization"])
        self.assertEqual("正常", record["serviceAvailability"])
        self.assertNotIn("12345678", json.dumps(record, ensure_ascii=False))
        self.assertNotIn("私人姓名", json.dumps(record, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
