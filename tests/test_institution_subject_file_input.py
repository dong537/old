"""Behavior tests for direct institution CSV and QCC workbook inputs."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/institution-subject-file-input.py"


def load_module(filename: str):
    spec = importlib.util.spec_from_file_location(filename.replace("-", "_"), ROOT / "scripts" / filename)
    assert spec is not None and spec.loader is not None
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


COLUMNS = load_module("export-yanglao-snapshot.py").COLUMNS
QCC_HEADERS = load_module("build-qcc-national.py").EXPECTED_HEADERS


def credit_code(prefix: str) -> str:
    alphabet = "0123456789ABCDEFGHJKLMNPQRTUWXY"
    weights = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
    total = sum(alphabet.index(char) * weight for char, weight in zip(prefix, weights))
    return prefix + alphabet[(31 - total % 31) % 31]


def institution(**changes: str) -> dict[str, str]:
    return {
        **dict.fromkeys(COLUMNS, ""), "org_id": "0" * 31 + "1", "name": "甲养老院",
        "area": "广东省广州市越秀区", "area_code": "440104000000",
        "address": "广州市越秀区甲路1号", "status": "ok",
        "updated_at": "2026-11-30T10:11:12", "intro": "机构简介",
        "service_detail": "照护服务", "service_team": "服务团队",
        "service_radius_explain": "服务范围", "phone": "13900000000", "contact": "不得导出联系人",
        **changes,
    }


def registered_subject(**changes: object) -> dict[str, object]:
    return {
        **dict.fromkeys(QCC_HEADERS), "企业名称": "甲养老院登记主体",
        "统一社会信用代码": credit_code("91440101MA0000001"), "所属省份": "广东省",
        "所属城市": "广州市", "所属区县": "越秀区", "注册地址": "广州市越秀区甲路1号",
        "企业(机构)类型": "民办非企业单位", "登记状态": "正常",
        "有效手机号": "13900000000", "邮箱": "private@example.com", **changes,
    }


def write_csv(path: Path, rows: list[dict[str, str]], columns=COLUMNS) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path: Path, rows: list[dict[str, object]], headers=QCC_HEADERS) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "查询结果"
    sheet.append(["导出免责声明"])
    sheet.append(headers)
    for row in rows:
        sheet.append([row.get(header) for header in headers])
    workbook.save(path)
    workbook.close()


class InstitutionSubjectFileInputTests(unittest.TestCase):
    def loader(self):
        self.assertTrue(SCRIPT.is_file(), "direct source-file loader is missing")
        return load_module(SCRIPT.name).load_files

    def sources(self, root: Path, institutions=None, subjects=None):
        csv_path = root / "institutions.csv"
        qcc_dir = root / "qcc"
        qcc_dir.mkdir()
        write_csv(csv_path, institutions if institutions is not None else [institution()])
        write_xlsx(qcc_dir / "source.xlsx", subjects if subjects is not None else [registered_subject()])
        return csv_path, qcc_dir

    def test_reads_only_matching_fields_with_original_file_evidence(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory))
            institutions, registry, provenance = load_files(csv_path, qcc_dir)
            record = institutions[0]
            self.assertEqual(record["id"], "0" * 31 + "1")
            self.assertEqual((record["province"], record["city"], record["district"]),
                             ("广东省", "广州市", "越秀区"))
            self.assertEqual(record["body"], {"intro": "机构简介", "service_detail": "照护服务",
                                            "service_team": "服务团队", "service_radius_explain": "服务范围"})
            self.assertEqual(record["sourceRows"], [2])
            self.assertEqual(record["evidence"], {"kind": "sourceCsv", "path": str(csv_path.resolve()),
                "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(), "rowNumber": 2,
                "updatedAtLocal": "2026-11-30T10:11:12", "sourcePage": None, "sourceStatus": "ok"})
            self.assertEqual(set(record), {"id", "name", "province", "city", "district", "address",
                                           "body", "evidence", "sourceRows"})
            subject = registry[0]
            xlsx = qcc_dir / "source.xlsx"
            self.assertEqual(subject, {
                "name": "甲养老院登记主体", "creditCode": credit_code("91440101MA0000001"),
                "province": "广东省", "city": "广州市", "district": "越秀区",
                "address": "广州市越秀区甲路1号", "subjectType": "民办非企业单位",
                "registrationStatus": "正常", "evidence": {"kind": "qccSourceXlsx",
                    "path": str(xlsx.resolve()), "sha256": hashlib.sha256(xlsx.read_bytes()).hexdigest(),
                    "sheet": "查询结果", "rowNumber": 3},
            })
            self.assertEqual(provenance["totalRows"], 1)
            self.assertEqual(provenance["uniqueInstitutionIds"], 1)
            self.assertEqual(provenance["registrySourceRows"], 1)
            self.assertEqual(provenance["registryValidRows"], 1)
            self.assertEqual(provenance["registryUniqueCodes"], 1)
            self.assertEqual({entry["path"] for entry in provenance["files"]},
                             {str(csv_path.resolve()), str(xlsx.resolve())})

    def test_excludes_failed_rows_and_preserves_separate_same_name_ids(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [institution(),
                institution(org_id="0" * 31 + "2", status="stale"),
                institution(org_id="0" * 31 + "3", status="failed", name="", area="")])
            institutions, _registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual([row["id"] for row in institutions], ["0" * 31 + "1", "0" * 31 + "2"])
            self.assertEqual([row["evidence"]["sourceStatus"] for row in institutions], ["ok", "stale"])
            self.assertEqual(provenance["totalRows"], 3)
            self.assertEqual(provenance["uniqueInstitutionIds"], 2)
            self.assertEqual(provenance["failedRows"], 1)
            self.assertEqual(provenance["statusCounts"], {"ok": 1, "stale": 1, "failed": 1})
            self.assertEqual(provenance["failedInstitutions"], [{"id": "0" * 31 + "3", "name": "",
                "area": "", "address": "广州市越秀区甲路1号", "rowNumber": 4, "status": "failed"}])

    def test_deduplicates_only_identical_id_rows_and_keeps_source_row_numbers(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [institution(), institution()])
            institutions, _registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual(len(institutions), 1)
            self.assertEqual(institutions[0]["sourceRows"], [2, 3])
            self.assertEqual(provenance["duplicateRows"], 1)

    def test_conflicting_duplicate_id_in_unexported_field_still_fails(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [institution(), institution(phone="13800000000")])
            with self.assertRaisesRegex(ValueError, "duplicate.*2.*3"):
                load_files(csv_path, qcc_dir)

    def test_parses_municipalities_autonomous_prefectures_regions_and_leagues(self):
        load_files = self.loader()
        cases = [
            ("上海市嘉定区", "310114000000", "上海市", "上海市", "嘉定区"),
            ("云南省大理白族自治州云龙县", "532929000000", "云南省", "大理白族自治州", "云龙县"),
            ("黑龙江省大兴安岭地区漠河市", "232701000000", "黑龙江省", "大兴安岭地区", "漠河市"),
            ("内蒙古自治区阿拉善盟阿拉善左旗", "152921000000", "内蒙古自治区", "阿拉善盟", "阿拉善左旗"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            rows = [institution(org_id=f"{index + 1:032x}", area=area, area_code=code)
                    for index, (area, code, *_expected) in enumerate(cases)]
            csv_path, qcc_dir = self.sources(Path(directory), rows)
            institutions, _registry, _provenance = load_files(csv_path, qcc_dir)
            self.assertEqual([(row["province"], row["city"], row["district"]) for row in institutions],
                             [tuple(case[2:]) for case in cases])

    def test_preserves_province_direct_counties_without_guessing_prefecture_city(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [
                institution(area="河南省济源市", area_code="419001000000"),
                institution(org_id="0" * 31 + "2", area="湖北省省直辖县级行政区划仙桃市", area_code="429004000000"),
                institution(org_id="0" * 31 + "3", area="海南省白沙黎族自治县", area_code="469025000000"),
            ])
            institutions, _registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual([row["city"] for row in institutions], ["", "", ""])
            self.assertEqual([row["district"] for row in institutions],
                             ["济源市", "省直辖县级行政区划仙桃市", "白沙黎族自治县"])
            self.assertEqual(provenance["institutionMissingCityRows"], 3)
            self.assertEqual(len(provenance["administrativeIssues"]), 3)

    def test_keeps_66_prefix_corps_area_as_explicit_administrative_issue(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [institution(
                area="新疆生产建设兵团第一师阿拉尔市", area_code="669901000000")])
            institutions, _registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual((institutions[0]["province"], institutions[0]["city"], institutions[0]["district"]),
                             ("新疆维吾尔自治区", "", "第一师阿拉尔市"))
            self.assertEqual(provenance["administrativeIssues"][0]["reason"], "xpccAdministrativeArea")

    def test_leaves_unknown_city_empty_and_preserves_raw_area_in_issue(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), [institution(area="广东省未知地区说明", area_code="440000000000")])
            institutions, _registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual(institutions[0]["city"], "")
            self.assertEqual(provenance["administrativeIssues"][0]["area"], "广东省未知地区说明")

    def test_records_missing_and_invalid_codes_without_emitting_registry_subjects(self):
        load_files = self.loader()
        valid = credit_code("91440101MA0000001")
        wrong = valid[:-1] + ("0" if valid[-1] != "0" else "1")
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), subjects=[registered_subject(),
                registered_subject(企业名称="缺代码", 统一社会信用代码=None),
                registered_subject(企业名称="格式错误", 统一社会信用代码="bad"),
                registered_subject(企业名称="校验错误", 统一社会信用代码=wrong)])
            _institutions, registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual(len(registry), 1)
            self.assertEqual(provenance["registrySourceRows"], 4)
            self.assertEqual(provenance["registryMissingCodes"], 1)
            self.assertEqual(provenance["registryInvalidCodes"], 2)
            self.assertEqual(provenance["registryCodeStateCounts"],
                             {"valid": 1, "missing": 1, "invalid_format": 1, "invalid_checksum": 1})
            self.assertEqual([item["evidence"]["rowNumber"] for item in provenance["registryCodeIssues"]], [4, 5, 6])
            issue = provenance["registryCodeIssues"][0]
            self.assertEqual((issue["name"], issue["province"], issue["city"], issue["address"]),
                             ("缺代码", "广东省", "广州市", "广州市越秀区甲路1号"))
            self.assertNotIn("creditCode", issue)

    def test_keeps_same_credit_code_observations_and_sorts_source_files(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory))
            write_xlsx(qcc_dir / "another.xlsx", [registered_subject(企业名称="另一名称", 登记状态="注销")])
            _institutions, registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual([row["name"] for row in registry], ["另一名称", "甲养老院登记主体"])
            self.assertEqual(provenance["registryValidRows"], 2)
            self.assertEqual(provenance["registryUniqueCodes"], 1)

    def test_missing_city_and_trailing_empty_workbook_cells_are_preserved(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory), subjects=[registered_subject(所属城市=None)])
            _institutions, registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual(registry[0]["city"], "")
            self.assertEqual(provenance["registryMissingCityRows"], 1)

    def test_rejects_changed_csv_header_and_unknown_status(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory))
            write_csv(csv_path, [institution()], tuple(reversed(COLUMNS)))
            with self.assertRaisesRegex(ValueError, "CSV.*header"):
                load_files(csv_path, qcc_dir)
            write_csv(csv_path, [institution(status="unrecognized")])
            with self.assertRaisesRegex(ValueError, "status.*2"):
                load_files(csv_path, qcc_dir)

    def test_rejects_changed_xlsx_header_and_missing_workbook_sources(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory))
            xlsx = qcc_dir / "source.xlsx"
            write_xlsx(xlsx, [registered_subject()], tuple(reversed(QCC_HEADERS)))
            with self.assertRaisesRegex(ValueError, "headers"):
                load_files(csv_path, qcc_dir)
            xlsx.unlink()
            with self.assertRaisesRegex(ValueError, "XLSX"):
                load_files(csv_path, qcc_dir)

    def test_skips_only_excel_lock_files_and_records_their_exclusion(self):
        load_files = self.loader()
        with tempfile.TemporaryDirectory() as directory:
            csv_path, qcc_dir = self.sources(Path(directory))
            lock = qcc_dir / "~$source.xlsx"
            lock.write_bytes(b"Excel temporary owner record, not an XLSX workbook")
            _institutions, registry, provenance = load_files(csv_path, qcc_dir)
            self.assertEqual(len(registry), 1)
            self.assertEqual(provenance["ignoredSourceEntries"],
                             [{"path": str(lock.resolve()), "reason": "excelLockFile"}])


if __name__ == "__main__":
    unittest.main()
