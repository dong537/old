"""Offline contract tests for the bounded V5 hourly wrapper and installer."""

from __future__ import annotations

import json
import io
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
WRAPPER = PROJECT / 'scripts/run-mca-v5-continuation-scheduled.py'
INSTALLER = PROJECT / 'scripts/install-mca-v5-continuation-task.ps1'


def row(phase, *, cycle=2, pages=205, details=63, slots=107,
        checkpoint='old', mirror='oldmirror', **extra):
    return {'schemaVersion': 1, 'kind': 'mca-v5-continuation',
            'phase': phase, 'cycle': cycle,
            'savedPageCount': pages, 'completedDetailCount': details,
            'cumulativeRequestSlots': slots,
            'checkpointSha256': checkpoint,
            'mirrorSnapshotSha256': mirror,
            'priorCheckpointSha256': checkpoint,
            'requestsSent': 0,
            'nationalComplete': False, 'snapshotVerified': False,
            'publishable': False, **extra}


def prior_ack():
    return {'schemaVersion': 1, 'kind': 'mca-v5-scheduler-reviewed-cycle',
            'cycleNumber': 1, 'phase': 'ok', 'source': 'manual-adoption',
            'checkpointSha256': 'old',
            'mirrorSnapshotSha256': 'oldmirror',
            'savedPageCount': 205, 'completedDetailCount': 63,
            'cumulativeRequestSlots': 107, 'publishable': False}


class ScheduledV5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = runpy.run_path(str(WRAPPER), run_name='test_v5_scheduler')
        cls.private_stop = tempfile.TemporaryDirectory()
        cls.module['run_cycle'].__globals__['STOP_PATH'] = (
            Path(cls.private_stop.name) / 'test-v5.stop')
        cls.addClassCleanup(cls.private_stop.cleanup)

    def harness(self, replies, ack=None, *, disable_fails=False):
        remaining = list(replies)
        events = {'calls': [], 'acks': [], 'records': [],
                  'stops': [], 'disables': []}

        def invoke(name, action, *, max_areas=10, max_ids=5):
            events['calls'].append((name, action, max_areas, max_ids))
            expected_name, expected_action, response = remaining.pop(0)
            self.assertEqual((name, action), (expected_name, expected_action))
            return response

        def disable():
            events['disables'].append(True)
            if disable_fails:
                raise OSError('Task Scheduler unavailable')

        deps = {'invoke': invoke, 'load_ack': lambda _cycle: ack,
                'save_ack': lambda value: events['acks'].append(value),
                'record': lambda value: events['records'].append(value),
                'stop': lambda value: events['stops'].append(value),
                'disable': disable}
        return deps, events, remaining

    def test_real_child_stdout_contract_accepts_first_status_then_final(self):
        first = {'runId': 'firstpage-20261119-auto-0023',
                 'phase': 'finished', 'exitCode': 1,
                 'publishable': False, 'rateLimited': False,
                 'error': None, 'newlySaved': 10, 'requestsThisRun': 11}
        final = row('waiting', cycle=2, pages=215, details=68,
                    slots=131, newListPages=10, newCompleteDetails=5,
                    requestSlots=24, requestsSent=24)
        stdout = '\n'.join(json.dumps(value) for value in (first, final)) + '\n'
        completed = subprocess.CompletedProcess([], 0, stdout, '')
        with mock.patch.object(subprocess, 'run', return_value=completed):
            code, parsed = self.module['invoke_json']('controller', 'once')
        self.assertEqual((code, parsed), (0, final))

    def test_real_child_stdout_contract_rejects_mismatched_first_status(self):
        final = row('waiting', cycle=2, pages=215, details=68,
                    slots=131, newListPages=10, newCompleteDetails=5,
                    requestSlots=24, requestsSent=24)
        for first in (
            {'runId': 'firstpage-20261119-auto-0022', 'phase': 'finished',
             'exitCode': 0, 'publishable': False, 'rateLimited': False,
             'error': None, 'newlySaved': 10, 'requestsThisRun': 11},
            {'runId': 'firstpage-20261119-auto-0023', 'phase': 'blocked',
             'exitCode': 2, 'publishable': False, 'rateLimited': False,
             'error': 'blocked', 'newlySaved': 10, 'requestsThisRun': 11},
        ):
            stdout = '\n'.join(json.dumps(value) for value in (first, final)) + '\n'
            with self.subTest(first=first), mock.patch.object(
                subprocess, 'run', return_value=subprocess.CompletedProcess(
                    [], 0, stdout, '')):
                with self.assertRaisesRegex(RuntimeError, 'once_invalid_json'):
                    self.module['invoke_json']('controller', 'once')

    def test_other_actions_and_extra_stdout_are_rejected(self):
        final = row('ready')
        stdout = json.dumps(final) + '\n' + json.dumps(final) + '\n'
        for action in ('check', 'history'):
            with self.subTest(action=action), mock.patch.object(
                subprocess, 'run', return_value=subprocess.CompletedProcess(
                    [], 0, stdout, '')):
                with self.assertRaisesRegex(RuntimeError, 'invalid_json'):
                    self.module['invoke_json']('controller', action)

    def test_child_command_uses_absolute_paths_and_scheduler_parent_pid(self):
        import os
        completed = subprocess.CompletedProcess([], 0,
                                                json.dumps(row('ready')) + '\n', '')
        with mock.patch.object(subprocess, 'run', return_value=completed) as runner:
            self.module['invoke_json']('controller', 'check')
        command = runner.call_args.args[0]
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(command[1], str(PROJECT / 'scripts/run-mca-interleave-v5-continuation.py'))
        self.assertEqual(command[2:], ['--check', '--max-areas', '10',
                                       '--max-ids', '5', '--scheduler-parent-pid',
                                       str(os.getpid())])
        self.assertEqual(runner.call_args.kwargs['cwd'], PROJECT)

    def test_four_child_calls_fit_task_execution_limit_with_margin(self):
        completed = subprocess.CompletedProcess([], 0,
                                                json.dumps(row('ready')) + '\n', '')
        timeouts = {}
        with mock.patch.object(subprocess, 'run', return_value=completed) as runner:
            for action in ('check', 'history', 'once'):
                self.module['invoke_json']('controller', action)
                timeouts[action] = runner.call_args.kwargs['timeout']
        # One check, a prior history, one once, a post history, then up to
        # 45 seconds to disable the task. The XML hard stop is PT2H.
        self.assertLessEqual(timeouts['check'], 300)
        self.assertLessEqual(timeouts['history'], 300)
        self.assertLessEqual(timeouts['once'], 3600)
        self.assertLessEqual(timeouts['check'] + 2 * timeouts['history']
                             + timeouts['once'] + 45, 5400)

    def test_cycle_one_needs_manual_grey_before_scheduling(self):
        check = row('ready', cycle=1, pages=205, details=58, slots=99,
                    checkpoint='cycle7')
        deps, events, remaining = self.harness([
            ('controller', 'check', (0, check))])
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'manual_grey_required')
        self.assertEqual(len(events['calls']), 1)
        self.assertEqual((len(events['stops']), len(events['disables'])), (1, 1))
        self.assertEqual(remaining, [])

    def test_manual_adoption_verifies_cycle_one_and_creates_ack(self):
        check = row('ready', cycle=2)
        history = row('verified_waiting', cycle=1,
                      completedCycles=1)
        deps, events, remaining = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, history))])
        result = self.module['adopt_current'](
            invoke=deps['invoke'], load_ack=deps['load_ack'],
            save_ack=deps['save_ack'])
        self.assertEqual(result['phase'], 'manual_adopted')
        self.assertEqual(events['acks'][0]['cycleNumber'], 1)
        self.assertEqual(events['acks'][0]['source'], 'manual-adoption')
        self.assertEqual(events['acks'][0]['cumulativeRequestSlots'], 107)
        self.assertEqual(remaining, [])

    def test_ready_cycle_checks_prior_then_once_and_history(self):
        check = row('ready')
        prior = row('verified_waiting', cycle=1,
                    completedCycles=1)
        once = row('waiting', pages=215, details=68, slots=131,
                   checkpoint='new', mirror='newmirror',
                   newListPages=10, newCompleteDetails=5,
                   requestSlots=24, requestsSent=24)
        after = row('verified_waiting', pages=215, details=68, slots=131,
                    checkpoint='new', mirror='newmirror',
                    completedCycles=2)
        deps, events, remaining = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior)),
            ('controller', 'once', (0, once)),
            ('controller', 'history', (0, after))], ack=prior_ack())
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'ok', result)
        self.assertEqual([name + ':' + action for name, action, _, _
                          in events['calls']],
                         ['controller:check', 'controller:history',
                          'controller:once', 'controller:history'])
        self.assertTrue(all((areas, ids) == (10, 5)
                            for _, _, areas, ids in events['calls']))
        self.assertEqual(events['acks'][0]['cycleNumber'], 2)
        self.assertEqual(events['acks'][0]['cumulativeRequestSlots'], 131)
        self.assertEqual(result['cycleRequestSlots'], 24)
        self.assertEqual((events['stops'], events['disables'], remaining),
                         ([], [], []))

    def test_capacity_wait_verifies_prior_without_once(self):
        check = row('waiting_capacity')
        prior = row('verified_waiting', cycle=1,
                    completedCycles=1)
        deps, events, remaining = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior))], ack=prior_ack())
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(result['requestsSent'], 0)
        self.assertEqual((events['acks'], events['stops'], remaining),
                         ([], [], []))

    def test_terminal_stage_verifies_history_and_disables_without_requests(self):
        check = row('first_pages_complete', cycle=3)
        prior = row('verified_first_pages_complete', cycle=2,
                    completedCycles=2)
        ack = {**prior_ack(), 'cycleNumber': 2, 'source': 'scheduled'}
        deps, events, remaining = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior))], ack=ack)
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'terminal_verified')
        self.assertEqual(result['requestsSent'], 0)
        self.assertEqual((len(events['disables']), events['stops'], remaining),
                         (1, [], []))

    def test_missing_prior_ack_stops_before_once(self):
        deps, events, _ = self.harness([
            ('controller', 'check', (0, row('ready')))])
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['reasonCode'], 'prior_ack_missing')
        self.assertEqual(len(events['calls']), 1)
        self.assertEqual((len(events['stops']), len(events['disables'])), (1, 1))

    def test_post_history_drift_stops_without_ok_ack(self):
        check = row('ready')
        prior = row('verified_waiting', cycle=1, completedCycles=1)
        once = row('waiting', pages=215, details=68, slots=131,
                   checkpoint='new', mirror='newmirror',
                   newListPages=10, newCompleteDetails=5,
                   requestSlots=24, requestsSent=24)
        bad = row('verified_waiting', pages=215, details=68, slots=130,
                  checkpoint='new', mirror='newmirror', completedCycles=2)
        deps, events, _ = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior)),
            ('controller', 'once', (0, once)),
            ('controller', 'history', (0, bad))], ack=prior_ack())
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(events['acks'], [])
        self.assertEqual((len(events['stops']), len(events['disables'])), (1, 1))

    def test_blocked_once_stops_and_disable_failure_still_records_stop(self):
        check = row('ready')
        prior = row('verified_waiting', cycle=1, completedCycles=1)
        failed = row('blocked', requestsSent=None, error='HTTP 429')
        deps, events, _ = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior)),
            ('controller', 'once', (2, failed))],
            ack=prior_ack(), disable_fails=True)
        result = self.module['run_cycle'](**deps)
        self.assertEqual(result['reasonCode'], 'controller_once_failed')
        self.assertEqual(result['disableErrorType'], 'OSError')
        self.assertEqual((len(events['stops']), len(events['disables'])), (1, 1))
        self.assertEqual(events['acks'], [])

    def test_preflight_only_accepts_adopted_cycle_two(self):
        check = row('waiting_capacity')
        prior = row('verified_waiting', cycle=1, completedCycles=1)
        deps, events, _ = self.harness([
            ('controller', 'check', (0, check)),
            ('controller', 'history', (0, prior))], ack=prior_ack())
        result = self.module['preflight'](
            invoke=deps['invoke'], load_ack=deps['load_ack'])
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(result['requestsSent'], 0)

    def test_wrong_working_directory_stops_before_child(self):
        deps, events, _ = self.harness([])
        with mock.patch.dict(self.module['run_cycle'].__globals__,
                             {'PROJECT': PROJECT / 'wrong-cwd'}):
            result = self.module['run_cycle'](**deps)
        self.assertEqual(result['reasonCode'], 'project_working_directory_invalid')
        self.assertEqual(events['calls'], [])
        self.assertEqual(len(events['stops']), 1)

    def test_main_invalid_run_batch_uses_emergency_stop_path(self):
        deps, events, _ = self.harness([])
        original = self.module['run_cycle']
        output = io.StringIO()
        with mock.patch.dict(self.module['main'].__globals__,
                             {'run_cycle': lambda **kwargs: original(**deps, **kwargs)}), \
                redirect_stdout(output):
            exit_code = self.module['main']([
                '--run', '--max-areas', '9', '--max-ids', '5'])
        self.assertEqual(exit_code, 2)
        self.assertEqual(json.loads(output.getvalue())['reasonCode'],
                         'batch_size_not_reviewed')
        self.assertEqual((len(events['stops']), len(events['disables'])),
                         (1, 1))

    def test_main_wrong_cwd_uses_emergency_stop_path(self):
        deps, events, _ = self.harness([])
        original = self.module['run_cycle']
        output = io.StringIO()
        with mock.patch.dict(self.module['main'].__globals__,
                             {'PROJECT': PROJECT / 'wrong-cwd',
                              'run_cycle': lambda **kwargs: original(**deps, **kwargs)}), \
                redirect_stdout(output):
            exit_code = self.module['main'](['--run'])
        self.assertEqual(exit_code, 2)
        self.assertEqual(json.loads(output.getvalue())['reasonCode'],
                         'project_working_directory_invalid')
        self.assertEqual((len(events['stops']), len(events['disables'])),
                         (1, 1))

    def test_main_parse_errors_stop_and_disable_before_any_child(self):
        for argv in ([], ['--run', '--max-areas', 'not-an-integer'],
                     ['--run', '--unknown-option']):
            with self.subTest(argv=argv):
                deps, events, _ = self.harness([])
                original = self.module['run_cycle']
                output, errors = io.StringIO(), io.StringIO()
                with mock.patch.dict(self.module['main'].__globals__,
                                     {'run_cycle': lambda **kwargs: original(
                                         **deps, **kwargs)}), \
                        redirect_stdout(output), redirect_stderr(errors):
                    exit_code = self.module['main'](argv)
                self.assertEqual(exit_code, 2)
                self.assertEqual(json.loads(output.getvalue())['reasonCode'],
                                 'scheduler_arguments_invalid')
                self.assertEqual((len(events['stops']), len(events['disables']),
                                  events['calls']), (1, 1, []))

    def test_main_help_exits_without_stop(self):
        deps, events, _ = self.harness([])
        original = self.module['run_cycle']
        output = io.StringIO()
        with mock.patch.dict(self.module['main'].__globals__,
                             {'run_cycle': lambda **kwargs: original(**deps, **kwargs)}), \
                redirect_stdout(output):
            exit_code = self.module['main'](['--help'])
        self.assertEqual(exit_code, 0)
        self.assertIn('--run', output.getvalue())
        self.assertEqual((events['stops'], events['disables'], events['calls']),
                         ([], [], []))


class InstallerV5Tests(unittest.TestCase):
    def test_rendered_xml_is_disabled_hourly_single_instance(self):
        command = ['powershell.exe', '-NoProfile', '-NonInteractive',
                   '-File', str(INSTALLER), '-PythonExe', sys.executable,
                   '-RenderXml']
        result = subprocess.run(command, cwd=PROJECT, capture_output=True,
                                text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        root = ET.fromstring(result.stdout)
        ns = {'x': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        def find(path):
            item = root.find(path, ns)
            self.assertIsNotNone(item, path)
            return item.text
        self.assertEqual(find('x:Settings/x:Enabled'), 'false')
        self.assertEqual(find('x:Settings/x:MultipleInstancesPolicy'), 'IgnoreNew')
        self.assertEqual(find('x:Triggers/x:CalendarTrigger/x:Repetition/x:Interval'),
                         'PT1H')
        self.assertEqual(find('x:Actions/x:Exec/x:Command'), sys.executable)
        self.assertIn('run-mca-v5-continuation-scheduled.py',
                      find('x:Actions/x:Exec/x:Arguments'))
        self.assertIn('--max-areas 10 --max-ids 5',
                      find('x:Actions/x:Exec/x:Arguments'))

    def test_existing_task_contract_rejects_early_termination_settings(self):
        source = INSTALLER.read_text(encoding='utf-8-sig')
        start = source.index('function Test-TaskContract')
        end = source.index('$StartBoundary', start)
        function = source[start:end]
        fixture = r'''
$Task = [pscustomobject]@{
  State='Disabled'
  Settings=[pscustomobject]@{
    MultipleInstances='IgnoreNew'; AllowHardTerminate=$true
    StartWhenAvailable=$false; RunOnlyIfNetworkAvailable=$true
    ExecutionTimeLimit='PT2H'
  }
  Actions=@([pscustomobject]@{Execute='python'; WorkingDirectory='root'; Arguments='args'})
  Triggers=@([pscustomobject]@{Repetition=[pscustomobject]@{Interval='PT1H'}})
}
if (-not (Test-TaskContract $Task 'python' 'root' 'args')) { exit 10 }
$Task.Settings.ExecutionTimeLimit='PT1M'
if (Test-TaskContract $Task 'python' 'root' 'args') { exit 11 }
$Task.Settings.ExecutionTimeLimit='PT2H'
$Task.Settings.AllowHardTerminate=$false
if (Test-TaskContract $Task 'python' 'root' 'args') { exit 12 }
$Task.Settings.AllowHardTerminate=$true
$Task.Settings.StartWhenAvailable=$true
if (Test-TaskContract $Task 'python' 'root' 'args') { exit 13 }
$Task.Settings.StartWhenAvailable=$false
$Task.Settings.RunOnlyIfNetworkAvailable=$false
if (Test-TaskContract $Task 'python' 'root' 'args') { exit 14 }
'''
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
             function + fixture], cwd=PROJECT, capture_output=True,
            text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0,
                         f'{result.returncode}: {result.stdout}\n{result.stderr}')


if __name__ == '__main__':
    unittest.main()
