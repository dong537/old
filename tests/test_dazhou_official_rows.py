"""The public Darzhou projection excludes personal fields and overclaimed catalog counts."""

import hashlib
import json
import unittest

from scripts.dazhou_official_rows import (
    CATALOG, PREVIEW, ROW_COUNT, parse_dazhou_rows, validate_dazhou_catalog,
)


class DazhouOfficialRowsTests(unittest.TestCase):
    def test_frozen_open_data_preview_has_30_usable_rows(self):
        validate_dazhou_catalog(CATALOG.read_bytes())
        rows = parse_dazhou_rows(PREVIEW.read_bytes())
        self.assertEqual(len(rows), ROW_COUNT)
        self.assertEqual([row.row_number for row in rows], list(range(1, ROW_COUNT + 1)))
        self.assertEqual((rows[0].name, rows[0].beds), ("达州德源养老服务有限公司", 200))
        self.assertEqual(rows[14].name, "达州市通川区磐石敬老院")
        self.assertIsNone(rows[19].beds)
        self.assertEqual(rows[-1].name, "达州市达川区赵家镇敬老院")
        self.assertEqual(rows[0].district, "通川区")
        self.assertEqual(rows[0].established_at, "2022年5月7日")
        self.assertEqual((rows[0].full_care_beds, rows[0].day_care_beds,
                          rows[0].nursing_beds), (200, 0, 200))
        self.assertEqual((rows[0].resident_count, rows[0].staff_count), (8, 23))
        self.assertEqual(rows[0].institution_nature, "企业")
        self.assertEqual(rows[0].hardship_support, "否")
        self.assertEqual(rows[0].organizer, "企业")
        self.assertEqual((rows[0].building_area, rows[0].land_area),
                         ("14869.2", "28426.8"))
        self.assertIsNone(rows[19].established_at)
        self.assertEqual(rows[19].district, "达川区")
        self.assertEqual((rows[19].resident_count, rows[19].staff_count), (0, 0))
        self.assertTrue(all(getattr(rows[19], field) is None for field in (
            "full_care_beds", "day_care_beds",
            "nursing_beds", "building_area", "land_area", "institution_nature",
            "hardship_support", "organizer",
        )))
        self.assertEqual(set(vars(rows[0])), {
            "row_number", "name", "address", "beds", "district", "established_at",
            "full_care_beds", "day_care_beds", "nursing_beds", "building_area",
            "land_area", "institution_nature", "hardship_support", "organizer",
            "resident_count", "staff_count",
        })

    def test_hash_and_catalog_license_are_locked(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            parse_dazhou_rows(PREVIEW.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            validate_dazhou_catalog(CATALOG.read_bytes() + b"changed")
        altered = CATALOG.read_bytes().replace("可以自由利用、自由传播与分享".encode(), b"", 1)
        with self.assertRaisesRegex(ValueError, "open-data licence"):
            validate_dazhou_catalog(altered, expected_sha=hashlib.sha256(altered).hexdigest())

    def test_rejects_missing_row_or_contact_in_public_field_even_if_rehashed(self):
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"].pop()
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "row count"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["dwmc"] += " 13800000000"
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "contact data"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())

    def test_zero_beds_is_not_missing(self):
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["cwzsl"] = "0"
        changed = json.dumps(payload, ensure_ascii=False).encode()
        rows = parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())
        self.assertEqual(rows[0].beds, 0)

    def test_contact_data_cannot_enter_new_public_facts(self):
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["xbzt"] = "企业 13800000000"
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "contact data"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())

    def test_rejects_partial_or_invalid_established_date(self):
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["dwjlrqy"] = ""
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "incomplete established date"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["dwjlrqy"] = "13"
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "invalid established date"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())

    def test_area_fact_rejects_contact_data(self):
        payload = json.loads(PREVIEW.read_text(encoding="utf-8"))
        payload["data"][0]["jzmj"] = "13800000000"
        changed = json.dumps(payload, ensure_ascii=False).encode()
        with self.assertRaisesRegex(ValueError, "contact data"):
            parse_dazhou_rows(changed, expected_sha=hashlib.sha256(changed).hexdigest())


if __name__ == "__main__":
    unittest.main()
