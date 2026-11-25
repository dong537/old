"""Export a pinned scraper SQLite snapshot as the existing MCA CSV contract.

Failed fetches are kept separately and never presented as complete details.
The original SQLite values are preserved; display normalization belongs to the importer.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile


COLUMNS = (
    "org_id", "name", "org_type", "area", "area_code", "address",
    "contact", "phone", "found_date", "building_area", "tags",
    "services", "total_beds", "beds", "nursing_beds",
    "fee_month_min", "fee_month_max", "fee_bed_min", "fee_bed_max",
    "fee_care_min", "fee_care_max", "fee_meal_min", "fee_meal_max",
    "intro", "service_detail", "service_team", "service_time",
    "service_radius", "service_radius_explain", "point", "risk_level",
    "evaluation", "eval_count", "fee_detail_json", "images_json",
    "status", "updated_at", "cx_beds", "cx_nursing_beds",
    "cx_fee_day_min", "cx_fee_day_max", "cx_fee_detail_json",
    "rt_beds", "rt_nursing_beds", "rt_fee_day_min", "rt_fee_day_max",
    "rt_fee_detail_json", "home_fee_time_min", "home_fee_time_max",
    "home_service_project", "assess_fee_home", "assess_fee_site",
)
ID_PATTERN = re.compile(r"(?:[0-9a-fA-F]{32}|[0-9]{18}|(?:ch|aq)[A-Za-z0-9]{3,8})\Z")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_csv(path: Path, rows: list[tuple[object, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8-sig", newline="",
                                 dir=path.parent, prefix=".mca-export-",
                                 suffix=".csv", delete=False) as stream:
        temporary = Path(stream.name)
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def export(database: Path, output: Path, failed_output: Path, expected_sha: str) -> dict[str, object]:
    if output.resolve() == failed_output.resolve():
        raise ValueError("Public candidate and failed-row output must differ")
    actual_sha = sha256(database)
    if actual_sha != expected_sha:
        raise ValueError("SQLite SHA-256 differs from the reviewed snapshot")
    connection = sqlite3.connect(f"file:{database.resolve().as_posix()}?mode=ro", uri=True)
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")
        columns = tuple(row[1] for row in connection.execute("PRAGMA table_info(orgs)"))
        if columns != COLUMNS:
            raise ValueError("SQLite orgs columns differ from the MCA CSV contract")
        rows = connection.execute("SELECT * FROM orgs ORDER BY org_id").fetchall()
        ids: set[str] = set()
        accepted: list[tuple[object, ...]] = []
        failed: list[tuple[object, ...]] = []
        for row in rows:
            identifier, name, org_type, area, area_code = row[:5]
            if not isinstance(identifier, str) or not ID_PATTERN.fullmatch(identifier):
                raise ValueError("Invalid platform ID in SQLite snapshot")
            if identifier in ids:
                raise ValueError("Duplicate platform ID in SQLite snapshot")
            ids.add(identifier)
            if row[35] not in ("ok", "stale", "failed"):
                raise ValueError(f"Unexpected collector status for {identifier}")
            if row[35] == "failed":
                failed.append(row)
                continue
            if not all(isinstance(value, str) and value.strip() for value in (name, org_type, area)):
                raise ValueError(f"Missing required identity for {identifier}")
            if not isinstance(area_code, str) or not re.fullmatch(r"[0-9]{12}", area_code):
                raise ValueError(f"Invalid area code for {identifier}")
            accepted.append(row)
    finally:
        connection.close()
    if sha256(database) != actual_sha:
        raise ValueError("SQLite snapshot changed during export")
    write_csv(output, accepted)
    write_csv(failed_output, failed)
    return {
        "sourceSha256": actual_sha, "sourceRows": len(rows),
        "acceptedRows": len(accepted), "failedRows": len(failed),
        "csvSha256": sha256(output), "failedCsvSha256": sha256(failed_output),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "output", "failed_output"):
        parser.add_argument("--" + name.replace("_", "-"), required=True, type=Path)
    parser.add_argument("--expected-sha", required=True)
    args = parser.parse_args()
    try:
        result = export(args.input, args.output, args.failed_output, args.expected_sha)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
