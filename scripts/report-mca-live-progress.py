"""Report read-only MCA collection progress, including private incremental details.

The legacy pipeline audit remains the baseline. Incremental details are
audited separately and counted only by distinct IDs with both endpoints.
No official-site requests, cache mutation, or individual records are emitted.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import runpy


PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'data/private/mca-institutions-2026-11-18'
BASELINE = runpy.run_path(str(PROJECT / 'scripts/audit-mca-pipeline-progress.py'),
                          run_name='mca_live_progress_baseline')
INCREMENTAL = runpy.run_path(
    str(PROJECT / 'scripts/collect-mca-incremental-details.py'),
    run_name='mca_live_progress_incremental')
INCREMENTAL_DIR = 'national-incremental-details-20261119'
ENDPOINTS = ('orgBaseDetail', 'yangLaoOrgDetail')


def source_fingerprint(root):
    """Hash report inputs so concurrent collection cannot masquerade as a snapshot."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob('*.json')):
        relative = path.relative_to(root).as_posix()
        if (relative in ('pipeline-progress-audit.json',)
                or path.name.endswith('-private.v1.json')
                or path.name.startswith('national-partial-observed-lossless-')):
            continue
        digest.update(relative.encode() + b'|')
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def existing_ids_from_baseline(root):
    """Read ID sets only in memory; the returned report contains counts only."""
    integrity, issues = BASELINE['Counter'](), BASELINE['Counter']()
    file_set = hashlib.sha256()
    timestamps = []
    values = BASELINE['defaultdict'](lambda: BASELINE['defaultdict'](set))
    short_rows = BASELINE['Counter']()
    list_ids = set()
    for stage in ('legacyCaptures', *BASELINE['PAGE_DIRS']):
        _, ids = BASELINE['inspect_pages'](
            root, stage, integrity, issues, file_set, timestamps, values, short_rows)
        list_ids.update(ids)
    _, detail_ids = BASELINE['inspect_details'](
        root, integrity, issues, file_set, timestamps)
    return list_ids, detail_ids


def inspect_incremental(root):
    directory = root / INCREMENTAL_DIR
    seed = root / 'national-area-tree-seeds-20261119.json'
    tree = root / 'area-tree-20261119'
    first = root / 'national-area-first-pages-20261119'
    queue = INCREMENTAL['build_partial_queue'](seed, tree, first)
    source = {
        'state': 'verified_partial_first_pages',
        'uniqueObservedIds': queue['uniqueIdCount'],
        'observedRows': queue['sourceObservationCount'],
        'completedAreaCount': queue['completedAreaCount'],
        'pendingAreaCount': queue['pendingAreaCount'],
        'sourceInventorySha256': queue['sourceInventorySha256'],
    }
    started = directory.exists() and any(directory.rglob('*.json'))
    if started:
        completed, attested = INCREMENTAL['scan_incremental_cache'](directory, queue)
        state = 'verified_local_cache'
    else:
        completed, attested = set(), set()
        state = 'not_started'
    checkpoint_root = directory / 'detail-checkpoints'
    partial_ids = set()
    endpoint_files = 0
    if checkpoint_root.is_dir():
        for folder in checkpoint_root.iterdir():
            if folder.is_dir():
                names = {item.name for item in folder.iterdir()}
                if names and names != {name + '.json' for name in ENDPOINTS}:
                    partial_ids.add(folder.name)
                    endpoint_files += len(names)
    return {
        'state': state, 'source': source,
        'counts': {
            'completedDualEndpointIds': len(completed),
            'attestedIds': len(attested),
            'idsWithPartialCheckpoints': len(partial_ids),
            'partialCheckpointEndpointFiles': endpoint_files,
        },
    }, completed


def report_live_progress(root=ROOT):
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('private MCA cache root does not exist')
    before = source_fingerprint(root)
    baseline = BASELINE['audit'](root)
    incremental = None
    combined = None
    error = None
    state = 'consistent'
    try:
        incremental, incremental_ids = inspect_incremental(root)
        baseline_list_ids, baseline_detail_ids = existing_ids_from_baseline(root)
        if (len(baseline_list_ids) != baseline['observed']['uniqueIdsFromValidPages']
                or len(baseline_list_ids & baseline_detail_ids)
                != baseline['observed']['idsWithValidDetailPairs']):
            raise ValueError('baseline_changed_during_report')
        union = baseline_detail_ids | incremental_ids
        combined = {
            'validDetailIdUnion': len(union),
            'baselineIncrementalOverlap': len(baseline_detail_ids & incremental_ids),
            'observedIdsWithCompleteDetails': len(baseline_list_ids & union),
            'observedIdsMissingCompleteDetails': len(baseline_list_ids - union),
            'incrementalCompletedIdsOutsideValidPages': len(incremental_ids - baseline_list_ids),
        }
    except (OSError, ValueError, TypeError, KeyError) as failure:
        state = 'error'
        error = {'phase': 'incremental_cache', 'code': type(failure).__name__}
        incremental = {'state': 'error', 'source': None, 'counts': None}
    after = source_fingerprint(root)
    if before != after:
        state = 'inconsistent'
        error = {'phase': 'source_fingerprint', 'code': 'source_changed_during_report'}
        combined = None
    if state != 'consistent':
        combined = None
    return {
        'schemaVersion': 1, 'scope': 'private_read_only_mca_live_progress',
        'auditedAtUtc': datetime.now(timezone.utc).isoformat(),
        'state': state, 'error': error,
        'nationalComplete': False, 'snapshotVerified': False, 'publishable': False,
        'baseline': baseline, 'incremental': incremental, 'combined': combined,
    }


def chinese_summary(report):
    baseline = report['baseline']
    observed = baseline['observed']
    incremental = report['incremental']
    counts = incremental['counts'] if incremental else None
    lines = [
        f"报告状态：{report['state']}。",
        f"历史/正式来源可验证列表 ID：{observed['uniqueIdsFromValidPages']}；"
        f"完整双端点详情：{observed['idsWithValidDetailPairs']}。",
    ]
    if counts is not None:
        lines.append(f"增量详情缓存：{incremental['state']}；"
                     f"完整双端点详情 {counts['completedDualEndpointIds']} 个 ID，"
                     f"单端点/部分检查点 {counts['idsWithPartialCheckpoints']} 个 ID。")
    else:
        lines.append('增量详情缓存校验失败，不能把失败当作零条。')
    if report['combined'] is not None:
        lines.append(
            f"去重后完整详情 {report['combined']['validDetailIdUnion']} 个 ID；"
            f"其中列表中尚缺完整详情 {report['combined']['observedIdsMissingCompleteDetails']} 个。")
    lines.append('这些是本地已保存观察，不能视为全国全量，也不能直接公开发布。')
    return chr(10).join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    report = report_live_progress(args.root)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json
          else chinese_summary(report))
    return 0 if report['state'] == 'consistent' else 2


if __name__ == '__main__':
    raise SystemExit(main())
