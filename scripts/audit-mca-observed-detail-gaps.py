"""Offline coverage audit for the published MCA institution observation snapshot.

This script never requests the official website. It only compares the published
index and detail files with the existing frozen private collection queue.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
PUBLIC = PROJECT / "public/data/mca-observed"
QUEUE = (
    PROJECT
    / "data/private/mca-institutions-2026-11-18"
    / "national-unified-detail-queue-v1/snapshots/unifiedqueue-20261120-0001/queue.json"
)


def read_json(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return result


def audit() -> tuple[dict, Path]:
    manifest = read_json(PUBLIC / "manifest.v1.json")
    index = read_json(PUBLIC / "index.v1.json")
    queue = read_json(QUEUE)
    rows = index["records"]
    if not isinstance(rows, list) or manifest["snapshotId"] != index["snapshotId"]:
        raise ValueError("Published index and manifest snapshot disagree")
    if len(rows) != manifest["recordCount"]:
        raise ValueError("Published record count disagrees with manifest")

    by_id = {}
    for row in rows:
        institution_id = row["mcaId"]
        if not isinstance(institution_id, str) or institution_id in by_id:
            raise ValueError("Missing or duplicate official institution ID")
        if not isinstance(row.get("hasDetail"), bool):
            raise ValueError(f"Invalid detail status: {institution_id}")
        path = row.get("detailPath")
        if row["hasDetail"]:
            if not isinstance(path, str) or not path:
                raise ValueError(f"Missing published detail path: {institution_id}")
            detail_file = (PUBLIC / path).resolve()
            if not detail_file.is_relative_to(PUBLIC.resolve()):
                raise ValueError(f"Detail path escapes published snapshot: {institution_id}")
            detail = read_json(detail_file)
            if detail.get("mcaId") != institution_id:
                raise ValueError(f"Detail ID differs from index: {institution_id}")
        elif path is not None:
            raise ValueError(f"Missing detail has a detail path: {institution_id}")
        by_id[institution_id] = row

    queue_ids = {item["institutionId"] for item in queue["items"]}
    listed = [row for row in rows if row.get("listObservationCount", 0) > 0]
    detailed = [row for row in rows if row["hasDetail"]]
    missing = [row for row in listed if not row["hasDetail"]]
    if (len(listed) != manifest["listObservedCount"]
            or len(detailed) != manifest["withDetailCount"]
            or len(rows) - len(listed) != manifest["detailOnlyCount"]
            or any(row.get("facilityTypeCode") != "1" for row in listed)):
        raise ValueError("Published coverage or institution type disagrees with manifest")

    missing_ids = {row["mcaId"] for row in missing}
    detailed_ids = {row["mcaId"] for row in detailed}
    province_counts = Counter(
        (row.get("regionPath") or "未标地区").split("/")[0] for row in missing
    )
    field_states = defaultdict(Counter)
    for row in listed:
        if not row["hasDetail"]:
            continue
        detail = read_json(PUBLIC / row["detailPath"])["platformDetail"]
        for field in ("introduction", "contactName", "contactPhone", "charges"):
            field_states[field][detail[field]["state"]] += 1
        for field in ("content", "team", "hours", "scope", "explanation"):
            field_states[f"service.{field}"][detail["service"][field]["state"]] += 1

    report = {
        "schemaVersion": 1,
        "scope": manifest["scope"],
        "snapshotId": manifest["snapshotId"],
        "sourcePage": manifest["sourcePage"],
        "snapshotCapturedAtUtc": manifest["snapshotCapturedAtUtc"],
        "generatedAtUtc": manifest["generatedAtUtc"],
        "nationalComplete": manifest["nationalComplete"],
        "counts": {
            "publishedIds": len(rows),
            "listedInstitutions": len(listed),
            "listedWithDetail": len(listed) - len(missing),
            "listedMissingDetail": len(missing),
            "detailOnlyIds": len(rows) - len(listed),
            "queueCandidateIds": len(queue_ids),
            "queueInPublishedSnapshot": len(queue_ids & set(by_id)),
            "queueAlreadyPublishedDetail": len(queue_ids & detailed_ids),
            "queueOutsidePublishedSnapshot": len(queue_ids - set(by_id)),
            "listedMissingDetailInQueue": len(missing_ids & queue_ids),
            "listedMissingDetailOutsideQueue": len(missing_ids - queue_ids),
        },
        "queueSnapshotId": QUEUE.parent.name,
        "missingByProvince": dict(sorted(province_counts.items())),
        "knownDetailFieldStates": {
            key: dict(sorted(values.items())) for key, values in sorted(field_states.items())
        },
        "missingInstitutions": [
            {
                "mcaId": row["mcaId"],
                "name": row.get("name"),
                "regionPath": row.get("regionPath"),
                "areaCode": row.get("areaCode"),
                "inFrozenQueue": row["mcaId"] in queue_ids,
            }
            for row in sorted(missing, key=lambda item: item["mcaId"])
        ],
    }
    output = PROJECT / "data/private/mca-detail-gap-audit" / f"{manifest['snapshotId']}.json"
    return report, output


def main() -> None:
    report, output = audit()
    serialized = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if output.read_text(encoding="utf-8") != serialized:
            raise ValueError(f"Existing immutable audit differs: {output}")
    else:
        output.write_text(serialized, encoding="utf-8")
    print(json.dumps({"auditPath": str(output), **report["counts"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
