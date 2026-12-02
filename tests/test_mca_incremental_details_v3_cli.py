"""The V3 CLI must inject the bounded transport into the audited queue."""

from pathlib import Path
from contextlib import redirect_stdout
import io
import json
import runpy
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/collect-mca-incremental-details-v3.py'
M = runpy.run_path(str(SCRIPT), run_name='mca_v3_cli_test')


class V3IncrementalCliTests(unittest.TestCase):
    def test_load_runtime_binds_new_detail_transport_to_same_fetcher(self):
        runtime = M['load_runtime']()
        fetcher = runtime['FETCHER']
        self.assertIs(runtime['DETAIL']['FETCHER'], fetcher)
        self.assertIs(runtime['run_batch'].__globals__['FETCHER'], fetcher)
        self.assertTrue(any(cell.cell_contents is fetcher
                            for cell in fetcher['collect_detail'].__closure__))

    def test_main_uses_only_run_batch_with_explicit_bounds(self):
        calls = []
        fake = {'run_batch': lambda *a, **kw:
                calls.append((a, kw)) or {'exitCode': 1, 'publishable': False},
                'SEED_PATH': Path('seed'), 'TREE_DIR': Path('tree'),
                'FIRST_DIR': Path('first'), 'OUTPUT_DIR': Path('detail')}
        with patch.dict(M['main'].__globals__, {
                'load_runtime': lambda: fake, 'preflight': lambda _id: None}):
            self.assertEqual(M['main'](['--run-id', 'inc-20261119-0006',
                                        '--max-ids', '1', '--max-requests', '6']), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][4], 'inc-20261119-0006')
        self.assertEqual(calls[0][1]['max_ids'], 1)
        self.assertEqual(calls[0][1]['max_requests'], 6)

    def test_absent_v3_state_blocks_before_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(RuntimeError, 'V3 state'):
                M['preflight']('inc-20261119-0006', root=Path(folder),
                               controller={'verify_migration': lambda *_a: ({}, 'a' * 64)})

    def test_wrong_active_run_or_implementation_blocks_before_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'batch-runs/interleave-v3.status.json'
            path.parent.mkdir(parents=True)
            state = {
                'kind': 'mca-reviewed-interleave-v3', 'phase': 'running',
                'stage': 'incremental-detail-controller',
                'activeDetailRunId': 'inc-20261119-0007',
                'recoveryAttestationSha256': 'a' * 64,
                'frozenV2StatusSha256': 'b' * 64,
                'v2Cycle1CheckpointSha256': 'c' * 64,
                'implementationSha256': {'code': 'd' * 64},
                'publishable': False,
            }
            path.write_text(__import__('json').dumps(state), encoding='utf-8')
            controller = {
                'verify_migration': lambda *_a: ({'frozenV2StatusSha256': 'b' * 64,
                                                  'v2Cycle1CheckpointSha256': 'c' * 64},
                                                 'a' * 64),
                'implementation': lambda: {'code': 'd' * 64},
            }
            with self.assertRaisesRegex(RuntimeError, 'V3 state'):
                M['preflight']('inc-20261119-0006', root=root,
                               controller=controller)
            state['activeDetailRunId'] = 'inc-20261119-0006'
            state['implementationSha256'] = {'code': 'e' * 64}
            path.write_text(json.dumps(state), encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'V3 state'):
                M['preflight']('inc-20261119-0006', root=root,
                               controller=controller)

    def test_first_page_guard_requires_first_page_stage_and_id(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'batch-runs/interleave-v3.status.json'
            path.parent.mkdir(parents=True)
            state = {
                'kind': 'mca-reviewed-interleave-v3', 'phase': 'running',
                'stage': 'first-page-controller',
                'activeFirstPageRunId': 'firstpage-20261119-auto-0012',
                'recoveryAttestationSha256': 'a' * 64,
                'frozenV2StatusSha256': 'b' * 64,
                'v2Cycle1CheckpointSha256': 'c' * 64,
                'implementationSha256': {'code': 'd' * 64},
                'publishable': False,
            }
            path.write_text(json.dumps(state), encoding='utf-8')
            controller = {
                'verify_migration': lambda *_a: ({'frozenV2StatusSha256': 'b' * 64,
                                                  'v2Cycle1CheckpointSha256': 'c' * 64},
                                                 'a' * 64),
                'implementation': lambda: {'code': 'd' * 64},
            }
            self.assertIsNone(M['preflight'](
                'firstpage-20261119-auto-0012', root=root,
                controller=controller, stage='first-page-controller'))
            with self.assertRaisesRegex(RuntimeError, 'V3 state'):
                M['preflight']('firstpage-20261119-auto-0013', root=root,
                               controller=controller, stage='first-page-controller')

    def test_failed_guard_never_enters_run_batch(self):
        with patch.dict(M['main'].__globals__, {
                'preflight': lambda _id: (_ for _ in ()).throw(
                    RuntimeError('V3 attestation missing')),
                'load_runtime': lambda: self.fail('queue must not load')}):
            with self.assertRaisesRegex(RuntimeError, 'attestation missing'):
                M['main'](['--run-id', 'inc-20261119-0006'])

    def test_unhandled_queue_exception_returns_two_with_private_diagnostic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = {
                'run_batch': lambda *_a, **_kw: (_ for _ in ()).throw(
                    LookupError('uncaught queue defect')),
                'SEED_PATH': root / 'seed', 'TREE_DIR': root / 'tree',
                'FIRST_DIR': root / 'first', 'OUTPUT_DIR': root / 'detail',
            }
            output = io.StringIO()
            with patch.dict(M['main'].__globals__, {
                    'load_runtime': lambda: fake, 'preflight': lambda _id: None,
                    'PRIVATE_ROOT': root}), redirect_stdout(output):
                code = M['main'](['--run-id', 'inc-20261119-0006'])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(output.getvalue())['exitCode'], 2)
            files = list((root / 'errors').glob('v3-child-*.json'))
            self.assertEqual(len(files), 1)
            report = json.loads(files[0].read_text(encoding='utf-8'))
            self.assertEqual(report['runId'], 'inc-20261119-0006')
            self.assertEqual(report['errorType'], 'LookupError')
            self.assertIn('uncaught queue defect', report['traceback'])


if __name__ == '__main__':
    unittest.main()
