"""Build the public v3.35 community-facilities projection.

The source CSV is a versioned snapshot outside this repository.  This script
does not mutate it and refuses to publish when the snapshot hash or source
identity differs from the switch receipt.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path(
    r"C:\Users\Lenovo\Desktop\search\national-eldercare-master\data\master_org_v335_final.csv"
)
DEFAULT_QC = PROJECT / ".." / "national-eldercare-master" / "qc" / "v335_active_switch_check.json"
DEFAULT_OUTPUT = PROJECT / "public" / "data" / "community-facilities"

EXPECTED_RECORD_COUNT = 46_173
SOURCE_ID = "mca-community-20261215"
FACILITY_CLASS = "村级/社区设施"
SOURCE = {
    "id": SOURCE_ID,
    "publisher": "民政部全国养老服务信息平台",
    "title": "全国养老服务信息平台-社区养老服务机构和设施全量导出",
    "url": "https://yanglao.mca.gov.cn/#/index/communityServiceList",
    "asOf": "2026-12-15",
    "license": "公开可引用",
}

_COORDINATES = re.compile(r"[-+]?\d{1,3}\.\d+\s*[,，]\s*[-+]?\d{1,3}\.\d+")
_IDENTITY_NUMBER = re.compile(r"(?<!\d)\d{15}(?:\d{2}[0-9Xx])?(?!\d)")
_SHORT_FRAGMENT = re.compile(r"^(?:\d{1,5}号(?:楼)?|\d{1,5}组|街上组)$")
_MASKED = re.compile(r"(?:已遮蔽|遮蔽|\*{2,}|暂无地址)")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _slug(prefix: str, value: str) -> str:
    return f"{prefix}-{hashlib.sha256(value.encode('utf-8')).hexdigest()[:12]}"


def _address_projection(name: str, raw: str, cleaned: str) -> tuple[str | None, str]:
    raw = raw.strip()
    cleaned = cleaned.strip()
    if not raw:
        return None, "not_provided"
    compact_name = re.sub(r"\s+", "", name)
    compact_address = re.sub(r"\s+", "", raw)
    compact_cleaned = re.sub(r"\s+", "", cleaned)
    suspicious = (
        compact_name != "" and (compact_address == compact_name or compact_cleaned == compact_name)
        or bool(_COORDINATES.search(raw) or _COORDINATES.search(cleaned))
        or bool(_IDENTITY_NUMBER.search(compact_address) or _IDENTITY_NUMBER.search(compact_cleaned))
        or bool(_SHORT_FRAGMENT.fullmatch(compact_address) or _SHORT_FRAGMENT.fullmatch(compact_cleaned))
        or bool(_MASKED.search(raw) or _MASKED.search(cleaned))
        or compact_address.endswith("法人登记机关")
        or compact_cleaned.endswith("法人登记机关")
        or not cleaned
    )
    if suspicious:
        return None, "suspect"
    return cleaned, "recorded"


def _load_expected_hash(qc_path: Path) -> str:
    try:
        document = json.loads(qc_path.read_text(encoding="utf-8"))
        expected = document["sha256"]["master_v335"]
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError("qc_receipt_invalid") from error
    if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("qc_receipt_invalid")
    return expected


def _validate_source_row(row: dict[str, str], seen: set[str]) -> None:
    record_id = (row.get("org_id") or "").strip()
    if not record_id:
        raise ValueError("missing_id")
    if record_id in seen:
        raise ValueError("duplicate_id:" + record_id)
    seen.add(record_id)
    if row.get("src_id") != SOURCE_ID or row.get("facility_class") != FACILITY_CLASS:
        raise ValueError("source_identity")
    if row.get("can_publish") != "是" or row.get("src_license") != SOURCE["license"]:
        raise ValueError("publication_gate")
    for key in ("src_publisher", "src_title", "src_url", "src_as_of"):
        expected_key = {"src_publisher": "publisher", "src_title": "title", "src_url": "url", "src_as_of": "asOf"}[key]
        if row.get(key) != SOURCE[expected_key]:
            raise ValueError("source_identity")


def _project_row(row: dict[str, str]) -> dict[str, Any]:
    name = (row.get("org_name_norm") or "").strip()
    if not name:
        raise ValueError("missing_name")
    province = (row.get("province_g") or "").strip()
    if not province:
        raise ValueError("missing_province")
    city = (row.get("city_g") or "").strip() or None
    district = (row.get("district_g") or "").strip() or None
    address, address_status = _address_projection(
        name,
        row.get("address") or "",
        row.get("addr_clean") or "",
    )
    return {
        "id": row["org_id"].strip(),
        "name": name,
        "province": province,
        "city": city,
        "district": district,
        "address": address,
        "addressStatus": address_status,
        "facilityClass": FACILITY_CLASS,
        "source": dict(SOURCE),
    }


def build_dataset(
    source_path: Path,
    output_dir: Path | None = None,
    *,
    qc_path: Path | None = None,
    expected_record_count: int = EXPECTED_RECORD_COUNT,
) -> dict[str, Any]:
    """Validate the active snapshot and return manifest/chunk data.

    ``output_dir`` is accepted for callers that share the writer interface. It
    is intentionally unused here so validation cannot leave a partial export.
    """
    del output_dir
    source_path = Path(source_path)
    qc_path = Path(qc_path) if qc_path is not None else DEFAULT_QC
    expected_hash = _load_expected_hash(qc_path)
    actual_hash = _sha256(source_path)
    if actual_hash != expected_hash:
        raise ValueError("source_hash_mismatch")

    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    with source_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {
            "org_id", "org_name_norm", "province_g", "city_g", "district_g",
            "address", "addr_clean", "facility_class", "src_id", "src_publisher",
            "src_title", "src_url", "src_as_of", "src_license", "can_publish",
        }
        if not required.issubset(reader.fieldnames or set()):
            raise ValueError("source_columns")
        for row in reader:
            if row.get("src_id") != SOURCE_ID:
                continue
            _validate_source_row(row, seen)
            records.append(_project_row(row))
    if len(records) != expected_record_count:
        raise ValueError(f"record_count:{len(records)}")

    grouped: dict[tuple[str, str | None], list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault((record["province"], record["city"]), []).append(record)

    chunks: dict[str, dict[str, Any]] = {}
    province_groups: dict[str, list[dict[str, Any]]] = {}
    for (province, city), city_records in sorted(grouped.items(), key=lambda item: (item[0][0], item[0][1] or "")):
        province_slug = _slug("p", province)
        city_slug = "unassigned" if city is None else _slug("c", province + "\0" + city)
        key = f"{province_slug}/{city_slug}"
        chunks[key] = {
            "schemaVersion": "1.0",
            "province": province,
            "city": city,
            "recordCount": len(city_records),
            "records": city_records,
        }
        province_groups.setdefault(province, []).append({
            "slug": city_slug,
            "name": city,
            "label": city or "未标注地市",
            "count": len(city_records),
            "url": f"/data/community-facilities/{province_slug}/{city_slug}/chunk.v1.json",
        })

    provinces = []
    for province in sorted(province_groups):
        province_slug = _slug("p", province)
        cities = sorted(province_groups[province], key=lambda city: city["label"])
        provinces.append({
            "slug": province_slug,
            "name": province,
            "count": sum(city["count"] for city in cities),
            "cities": cities,
        })

    manifest = {
        "schemaVersion": "1.0",
        "datasetId": "community-facilities",
        "snapshotId": "community-facilities-2026-12-15-v3.35",
        "recordCount": len(records),
        "source": dict(SOURCE),
        "provinces": provinces,
    }
    first_province = provinces[0]
    first_city = first_province["cities"][0]
    initial_chunk = chunks[f'{first_province["slug"]}/{first_city["slug"]}']
    initial = {
        "schemaVersion": "1.0",
        "datasetId": "community-facilities",
        "province": initial_chunk["province"],
        "city": initial_chunk["city"],
        "recordCount": min(10, initial_chunk["recordCount"]),
        "records": initial_chunk["records"][:10],
    }
    return {"manifest": manifest, "initial": initial, "chunks": chunks}


def _atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_dataset(dataset: dict[str, Any], output_dir: Path) -> None:
    """Write all derived files through per-file atomic replacement."""
    output_dir = Path(output_dir)
    _atomic_write_json(output_dir / "manifest.v1.json", dataset["manifest"])
    _atomic_write_json(output_dir / "initial.v1.json", dataset["initial"])
    for key, chunk in dataset["chunks"].items():
        _atomic_write_json(output_dir / key / "chunk.v1.json", chunk)


def main() -> None:
    parser = argparse.ArgumentParser(description="生成社区养老服务设施公开投影")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--qc", type=Path, default=DEFAULT_QC)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    dataset = build_dataset(args.source, args.output, qc_path=args.qc)
    write_dataset(dataset, args.output)
    print(f"社区设施公开投影：{dataset['manifest']['recordCount']} 条，{len(dataset['chunks'])} 个城市分片")


if __name__ == "__main__":
    main()
