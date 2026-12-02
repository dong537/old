"""A V3 first-page child must fail closed on an uncaught collector error."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/collect-mca-area-first-pages-v3.py'
M = runpy.run_path(str(SCRIPT), run_name='mca_v3_first_cli_test')


class V3FirstPageCliTests(unittest.TestCase):
    def test_guard_runs_before_collector_and_receives_first_stage(self):
        calls = []
        fake = {'run_batch': lambda *a, **kw:
                calls.append((a, kw)) or {'exitCode': 1, 'publishable': False},
                'SEED_PATH': Path('seed'), 'TREE_DIR': Path('tree'),
                'OUTPUT_DIR': Path('first')}
        with patch.dict(M['main'].__globals__, {
                'preflight': lambda run_id: calls.append(('guard', run_id)),
                'load_runtime': lambda: fake}):
            code = M['main'](['--run-id', 'firstpage-20261119-auto-0012',
                              '--max-areas', '20', '--max-requests', '20'])
        self.assertEqual(code, 1)
        self.assertEqual(calls[0], ('guard', 'firstpage-20261119-auto-0012'))
        self.assertEqual(calls[1][1]['max_areas'], 20)
        self.assertEqual(calls[1][1]['max_requests'], 20)

    def test_guard_failure_never_loads_collector(self):
        with patch.dict(M['main'].__globals__, {
                'preflight': lambda _id: (_ for _ in ()).throw(
                    RuntimeError('V3 state missing')),
                'load_runtime': lambda: self.fail('collector must not load')}):
            with self.assertRaisesRegex(RuntimeError, 'V3 state'):
                M['main'](['--run-id', 'firstpage-20261119-auto-0012'])

    def test_unhandled_collector_exception_returns_two_and_diagnostic(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            fake = {
                'run_batch': lambda *_a, **_kw: (_ for _ in ()).throw(
                    LookupError('uncaught first-page defect')),
                'SEED_PATH': root / 'seed', 'TREE_DIR': root / 'tree',
                'OUTPUT_DIR': root / 'first',
            }
            output = io.StringIO()
            with patch.dict(M['main'].__globals__, {
                    'preflight': lambda _id: None, 'load_runtime': lambda: fake,
                    'PRIVATE_ROOT': root}), redirect_stdout(output):
                code = M['main'](['--run-id', 'firstpage-20261119-auto-0012'])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(output.getvalue())['exitCode'], 2)
            files = list((root / 'errors').glob('v3-child-*.json'))
            self.assertEqual(len(files), 1)
            report = json.loads(files[0].read_text(encoding='utf-8'))
            self.assertEqual(report['stage'], 'first-page-controller')
            self.assertEqual(report['errorType'], 'LookupError')


if __name__ == '__main__':
    unittest.main()
