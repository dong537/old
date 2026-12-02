"""One-time, fail-closed adoption of two manually reviewed V5 cycles.

--check only validates. --adopt publishes scheduler acknowledgements for
cycles 1 and 2 after the immutable controller history and local evidence have
both been checked. This tool never performs official-site requests, removes a
stop, installs a task, or changes a collection original.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import uuid


PROJECT = Path(__file__).resolve().parents[1]
ROOT = (PROJECT / 'data/private/mca-institutions-2026-11-18').resolve()
MIRROR = (PROJECT.parent / 'newdata/mca-private-raw-20261119').resolve()
ACK_DIR = (PROJECT / 'data/private/mca-v5-continuation-scheduler-20261120'
           '/acks').resolve()
CONTROLLER = PROJECT / 'scripts/run-mca-interleave-v5-continuation.py'
STATUS_REL = Path('batch-runs/interleave-v5-continuation.status.json')
STOP_REL = Path('batch-runs/interleave-v5-continuation.stop')
CHECKPOINT_DIR = Path('batch-runs/interleave-v5-continuation-checkpoints')
HEX_SHA = re.compile(r'[0-9a-f]{64}\Z')


def canonical(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True,
                       separators=(',', ':')) + '\n').encode('utf-8')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value: object) -> bool:
    return isinstance(value, str) and HEX_SHA.fullmatch(value) is not None


def read_canonical(path: Path) -> tuple[dict, bytes, str]:
    raw = path.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict) or raw != canonical(value):
        raise RuntimeError(f'{path.name}: noncanonical JSON evidence')
    return value, raw, sha(raw)


def checkpoints(root: Path, number: int) -> tuple[Path, Path, Path]:
    stem = CHECKPOINT_DIR / f'cycle-{number:04d}'
    return (root / stem.with_suffix('.json'),
            root / stem.with_name(stem.name + '.waiting-status.json'),
            root / stem.with_name(stem.name + '.mirror-receipt.json'))


def ensure_false_flags(value: dict) -> bool:
    return all(value.get(key) is False for key in
               ('nationalComplete', 'snapshotVerified', 'publishable'))


def expected_acks(root: Path, current: dict, history: dict,
                  proof: dict) -> list[dict]:
    """Recompute both handoff rows from immutable on-disk cycle evidence."""
    if (not isinstance(current, dict) or not isinstance(history, dict)
            or not isinstance(proof, dict)
            or current.get('schemaVersion') != 1
            or current.get('kind') != 'mca-v5-continuation'
            or current.get('phase') not in ('ready', 'waiting_capacity')
            or current.get('cycle') != 3
            or current.get('requestsSent') != 0
            or not ensure_false_flags(current)
            or history.get('schemaVersion') != 1
            or history.get('kind') != 'mca-v5-continuation'
            or history.get('phase') != 'verified_waiting'
            or history.get('completedCycles') != 2
            or history.get('cycle') != 3
            or history.get('requestsSent') != 0
            or not ensure_false_flags(history)):
        raise RuntimeError('V5 check/history is not two verified waiting cycles')
    prior_cp = proof.get('cycle7CheckpointSha256')
    ledger = proof.get('recoveryLedgerSha256')
    attestation_sha = proof.get('attestationSha256')
    prior_slots = proof.get('priorRequestSlots')
    first_slots = proof.get('firstRequestSlots')
    if (not digest(prior_cp) or not digest(ledger)
            or not digest(attestation_sha)
            or type(prior_slots) is not int or type(first_slots) is not int
            or prior_slots < 0 or first_slots < 0
            or prior_slots + first_slots != 99):
        raise RuntimeError('V5 recovery baseline invalid')
    pages, details, cumulative = 205, 58, 99
    expected: list[dict] = []
    last_waiting_raw = None
    first_implementation = None
    for number in (1, 2):
        cp_path, waiting_path, receipt_path = checkpoints(root, number)
        cp, _cp_raw, cp_sha = read_canonical(cp_path)
        waiting, waiting_raw, waiting_sha = read_canonical(waiting_path)
        receipt, _receipt_raw, _receipt_sha = read_canonical(receipt_path)
        new_pages = cp.get('newListPages')
        new_details = cp.get('newCompleteDetails')
        slots = cp.get('requestSlots')
        files = cp.get('fileSha256')
        implementation = cp.get('implementationSha256')
        if (cp.get('schemaVersion') != 1
                or cp.get('kind') != 'mca-v5-continuation-cycle'
                or cp.get('cycleNumber') != number
                or cp.get('priorCheckpointSha256') != prior_cp
                or cp.get('attestationSha256') != attestation_sha
                or not isinstance(implementation, dict)
                or not implementation
                or (first_implementation is not None
                    and implementation != first_implementation)
                or not isinstance(files, dict)
                or files.get('ledgerBefore') != ledger
                or not digest(files.get('ledgerFinal'))
                or type(new_pages) is not int
                or type(new_details) is not int
                or type(slots) is not int
                or not ensure_false_flags(cp)):
            raise RuntimeError(f'V5 cycle {number} checkpoint chain invalid')
        if number == 1:
            if (new_pages != 0 or not 1 <= new_details <= 5
                    or not 1 <= slots <= 26
                    or cp.get('firstRunId') is not None
                    or cp.get('detailRunId') != 'inc-20261119-0016'
                    or cp.get('firstOutcome') != 'detail_recovery'):
                raise RuntimeError('V5 cycle 1 recovery count invalid')
        elif (not 1 <= new_pages <= 10 or not 0 <= new_details <= 5
              or not 1 <= slots <= 37
              or cp.get('firstRunId') != 'firstpage-20261119-auto-0023'
              or cp.get('detailRunId') != 'inc-20261119-0017'
              or cp.get('firstOutcome') != 'partial'):
            raise RuntimeError('V5 cycle 2 first-page/detail count invalid')
        pages += new_pages
        details += new_details
        cumulative += slots
        if (cp.get('savedPageCount') != pages
                or cp.get('completedDetailCount') != details
                or waiting.get('schemaVersion') != 1
                or waiting.get('kind') != 'mca-v5-continuation'
                or waiting.get('phase') != 'waiting'
                or waiting.get('completedCycles') != number
                or waiting.get('checkpointName') != cp_path.name
                or waiting.get('checkpointSha256') != cp_sha
                or waiting.get('mirrorReceiptName') != receipt_path.name
                or waiting.get('savedPageCount') != pages
                or waiting.get('completedDetailCount') != details
                or waiting.get('cumulativeRequestSlots') != cumulative
                or waiting.get('ledgerFinalSha256') != files['ledgerFinal']
                or not ensure_false_flags(waiting)
                or receipt.get('schemaVersion') != 1
                or receipt.get('kind') != 'mca-v5-continuation-mirror-receipt'
                or receipt.get('cycleNumber') != number
                or receipt.get('checkpointSha256') != cp_sha
                or receipt.get('waitingStatusSha256') != waiting_sha
                or receipt.get('cumulativeRequestSlots') != cumulative
                or not digest(receipt.get('mirrorSnapshotSha256'))
                or not digest(receipt.get('sourceInventorySha256'))
                or receipt.get('publishable') is not False):
            raise RuntimeError(f'V5 cycle {number} waiting/receipt mismatch')
        expected.append({
            'schemaVersion': 1,
            'kind': 'mca-v5-scheduler-reviewed-cycle',
            'phase': 'ok', 'cycleNumber': number,
            'source': 'manual-adoption',
            'checkpointSha256': cp_sha,
            'mirrorSnapshotSha256': receipt['mirrorSnapshotSha256'],
            'savedPageCount': pages,
            'completedDetailCount': details,
            'cumulativeRequestSlots': cumulative,
            'publishable': False,
        })
        prior_cp, ledger = cp_sha, files['ledgerFinal']
        last_waiting_raw = waiting_raw
        first_implementation = implementation
    if (last_waiting_raw is None
            or (root / STATUS_REL).read_bytes() != last_waiting_raw):
        raise RuntimeError('V5 live status differs from cycle 2 waiting proof')
    for observation, checkpoint_key, mirror_key in (
        (current, 'priorCheckpointSha256', 'priorMirrorSnapshotSha256'),
        (history, 'checkpointSha256', 'mirrorSnapshotSha256'),
    ):
        if (observation.get(checkpoint_key) != prior_cp
                or observation.get(mirror_key) !=
                    expected[-1]['mirrorSnapshotSha256']
                or observation.get('savedPageCount') != pages
                or observation.get('completedDetailCount') != details
                or observation.get('cumulativeRequestSlots') != cumulative):
            raise RuntimeError('V5 controller result differs from two-cycle chain')
    return expected


def existing_acks(ack_dir: Path, expected: list[dict]) -> set[int]:
    if not ack_dir.exists():
        return set()
    names = {path.name for path in ack_dir.iterdir()}
    if not names <= {'cycle-0001.json', 'cycle-0002.json'}:
        raise RuntimeError('unexpected V5 scheduler ack file')
    if 'cycle-0002.json' in names and 'cycle-0001.json' not in names:
        raise RuntimeError('V5 cycle 2 ack exists without cycle 1')
    found = set()
    for number, row in enumerate(expected, start=1):
        path = ack_dir / f'cycle-{number:04d}.json'
        if not path.exists():
            continue
        value, _raw, _digest = read_canonical(path)
        if (set(value) != set(row) | {'verifiedAtUtc'}
                or any(value.get(key) != item for key, item in row.items())
                or not isinstance(value.get('verifiedAtUtc'), str)):
            raise RuntimeError(f'V5 cycle {number} existing ack differs')
        try:
            timestamp = datetime.fromisoformat(value['verifiedAtUtc'])
        except ValueError as error:
            raise RuntimeError('V5 existing ack timestamp invalid') from error
        if timestamp.tzinfo is None:
            raise RuntimeError('V5 existing ack timestamp lacks timezone')
        found.add(number)
    return found


def atomic_exclusive(path: Path, value: dict) -> None:
    """Publish complete canonical bytes with an exclusive same-volume link."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # A power loss can leave a staging file. Keep it outside the ack
    # inventory, which intentionally rejects every unexpected file there.
    temporary = (path.parent.parent /
                 ('.' + path.name + '.' + uuid.uuid4().hex + '.tmp'))
    try:
        with os.fdopen(os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                               0o600), 'wb') as output:
            output.write(canonical(value))
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def controller_module() -> dict:
    return runpy.run_path(str(CONTROLLER), run_name='mca_v5_adoption_readonly')


@contextmanager
def live_locks(root: Path):
    controller = controller_module()
    modules = controller['V4']['V3']['modules']()
    site_lock = modules['fetcher']['exclusive_run_lock']
    tree_lock = modules['tree']['controller_lock']
    with site_lock(root / 'batch-runs/stage-handoff-lock'):
        with tree_lock(root / 'batch-runs'):
            with site_lock(root):
                yield


def live_observer(root: Path) -> tuple[dict, dict, dict]:
    if root.resolve() != ROOT:
        raise RuntimeError('V5 adoption source root differs')
    controller = controller_module()
    current = controller['check'](
        root, mirror=MIRROR, max_areas=10, max_ids=5)
    history = controller['history'](root, mirror=MIRROR)
    proof, proof_sha = controller['load_proof'](
        root, MIRROR, initial=False)
    return current, history, {**proof, 'attestationSha256': proof_sha}


def adopt_two_cycles(*, root: Path = ROOT, ack_dir: Path = ACK_DIR,
                     observer=live_observer, lock_context=live_locks,
                     commit: bool = False) -> dict:
    """Validate all source evidence first; then publish zero, one or two acks."""
    root, ack_dir = Path(root).resolve(), Path(ack_dir).resolve()
    with lock_context(root):
        if (root / STOP_REL).exists():
            raise RuntimeError('V5 stop is present; adoption forbidden')
        current, history, proof = observer(root)
        expected = expected_acks(root, current, history, proof)
        found = existing_acks(ack_dir, expected)
        missing = [number for number in (1, 2) if number not in found]
        if commit:
            for number in missing:
                row = {**expected[number - 1],
                       'verifiedAtUtc': datetime.now(timezone.utc).isoformat()}
                atomic_exclusive(ack_dir / f'cycle-{number:04d}.json', row)
        return {
            'phase': ('already_adopted' if commit and not missing else
                      'adopted_two_cycles' if commit else 'ready_to_adopt'),
            'cycle': 3, 'newAcks': missing if commit else [],
            'missingAcks': [] if commit else missing,
            'savedPageCount': expected[-1]['savedPageCount'],
            'completedDetailCount': expected[-1]['completedDetailCount'],
            'cumulativeRequestSlots': expected[-1]['cumulativeRequestSlots'],
            'checkpointSha256': expected[-1]['checkpointSha256'],
            'mirrorSnapshotSha256': expected[-1]['mirrorSnapshotSha256'],
            'requestsSent': 0, 'publishable': False,
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--adopt', action='store_true')
    args = parser.parse_args(argv)
    try:
        if Path.cwd().resolve() != PROJECT:
            raise RuntimeError('project working directory required')
        result = adopt_two_cycles(commit=args.adopt)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as error:
        print(json.dumps({'phase': 'blocked', 'errorType': type(error).__name__,
                          'error': str(error), 'requestsSent': 0,
                          'publishable': False}, ensure_ascii=False), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
