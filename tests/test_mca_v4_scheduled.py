"""Offline scheduler behavior; no Task Scheduler or official-site calls."""

import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock


PROJECT = Path(__file__).resolve().parents[1]
SCHEDULED = runpy.run_path(
    str(PROJECT / 'scripts/run-mca-v4-continuation-scheduled.py'),
    run_name='test_mca_v4_scheduled')
SYNC = runpy.run_path(
    str(PROJECT / 'scripts/sync-mca-newdata.py'),
    run_name='test_mca_v4_scheduler_inventory')


class ScheduledCycleTests(unittest.TestCase):
    def harness(self, replies, prior_ack=None, disable_failure=False):
        pending = list(replies)
        calls, acks, records, stops, disables = [], [], [], [], []

        def invoke(name, action, *, max_areas=1, max_ids=1):
            calls.append((name, action, max_areas, max_ids))
            expected_name, expected_action, response = pending.pop(0)
            self.assertEqual((name, action), (expected_name, expected_action))
            return response

        def disable():
            disables.append(True)
            if disable_failure:
                raise OSError('task service unavailable')

        return {
            'invoke': invoke,
            'load_ack': lambda _cycle: prior_ack,
            'save_ack': lambda item: acks.append(item),
            'record': lambda item: records.append(item),
            'stop': lambda item: stops.append(item),
            'disable': disable,
        }, (pending, calls, acks, records, stops, disables)

    def test_ready_cycle_requires_prior_ack_then_post_verifier(self):
        ready = {'phase': 'ready', 'cycle': 2,
                 'priorCheckpointSha256': 'old',
                 'priorSavedPageCount': 160,
                 'priorCompletedDetailCount': 42,
                 'requestsSent': 0, 'publishable': False}
        old = {'phase': 'verified_waiting', 'completedCycles': 1,
               'checkpointSha256': 'old', 'mirrorSnapshotSha256': 'oldmirror',
               'requestSlots': 5, 'publishable': False}
        once = {'phase': 'waiting', 'cycle': 2,
                'newListPages': 1, 'newCompleteDetails': 1,
                'checkpointSha256': 'new',
                'mirrorSnapshotSha256': 'newmirror', 'publishable': False}
        new = {'phase': 'verified_waiting', 'completedCycles': 2,
               'savedPageCount': 161, 'completedDetailCount': 43,
               'checkpointSha256': 'new', 'mirrorSnapshotSha256': 'newmirror',
               'requestSlots': 9, 'publishable': False}
        replies = [('controller', 'check', (0, ready)),
                   ('history', 'check', (0, old)),
                   ('controller', 'once', (0, once)),
                   ('history', 'check', (0, new))]
        deps, events = self.harness(replies, prior_ack={
            'cycleNumber': 1, 'checkpointSha256': 'old',
            'mirrorSnapshotSha256': 'oldmirror', 'phase': 'ok',
            'cumulativeRequestSlots': 5, 'publishable': False})
        result = SCHEDULED['run_cycle'](**deps)
        pending, calls, acks, records, stops, disables = events
        self.assertEqual(result['phase'], 'ok', result)
        self.assertEqual([name + ':' + action for name, action, _, _ in calls],
                         ['controller:check', 'history:check',
                          'controller:once', 'history:check'])
        self.assertEqual(acks[0]['cycleNumber'], 2)
        self.assertEqual(acks[0]['checkpointSha256'], 'new')
        self.assertEqual(acks[0]['cumulativeRequestSlots'], 9)
        self.assertEqual(result['cycleRequestSlots'], 4)
        self.assertEqual(records[-1]['phase'], 'ok')
        self.assertEqual((pending, stops, disables), ([], [], []))

    def test_waiting_capacity_verifies_prior_without_once(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 2,
                   'requestsSent': 0, 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'checkpointSha256': 'old',
                 'mirrorSnapshotSha256': 'oldmirror',
                 'requestSlots': 5, 'publishable': False}
        ack = {'phase': 'ok', 'cycleNumber': 1,
               'checkpointSha256': 'old',
               'mirrorSnapshotSha256': 'oldmirror',
               'cumulativeRequestSlots': 5, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, waiting)),
            ('history', 'check', (0, proof))], prior_ack=ack)
        result = SCHEDULED['run_cycle'](**deps)
        pending, calls, acks, records, stops, disables = events
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual([name + ':' + action for name, action, _, _ in calls],
                         ['controller:check', 'history:check'])
        self.assertEqual((pending, acks, stops, disables), ([], [], [], []))

    def test_waiting_capacity_without_prior_ack_blocks(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 2,
                   'requestsSent': 0, 'publishable': False}
        deps, events = self.harness([('controller', 'check', (0, waiting))])
        result = SCHEDULED['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'prior_ack_missing')
        self.assertEqual(len(events[1]), 1)
        self.assertEqual((len(events[4]), len(events[5])), (1, 1))

    def test_waiting_capacity_preflight_accepts_verified_prior(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 2,
                   'requestsSent': 0, 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'checkpointSha256': 'old',
                 'mirrorSnapshotSha256': 'oldmirror',
                 'requestSlots': 5, 'publishable': False}
        ack = {'phase': 'ok', 'cycleNumber': 1,
               'checkpointSha256': 'old',
               'mirrorSnapshotSha256': 'oldmirror',
               'cumulativeRequestSlots': 5, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, waiting)),
            ('history', 'check', (0, proof))], prior_ack=ack)
        result = SCHEDULED['preflight'](
            invoke=deps['invoke'], load_ack=deps['load_ack'])
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(events[0], [])

    def test_ten_page_five_detail_cycle_forwards_one_bounded_batch(self):
        ready = {'phase': 'ready', 'cycle': 1,
                 'priorSavedPageCount': 159,
                 'priorCompletedDetailCount': 41,
                 'requestsSent': 0, 'publishable': False}
        once = {'phase': 'waiting', 'cycle': 1,
                'newListPages': 10, 'newCompleteDetails': 5,
                'checkpointSha256': 'new',
                'mirrorSnapshotSha256': 'mirror', 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'savedPageCount': 169, 'completedDetailCount': 46,
                 'checkpointSha256': 'new',
                 'mirrorSnapshotSha256': 'mirror', 'requestSlots': 24,
                 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, ready)),
            ('controller', 'once', (0, once)),
            ('history', 'check', (0, proof))])
        result = SCHEDULED['run_cycle'](
            **deps, max_areas=10, max_ids=5)
        self.assertEqual(result['phase'], 'ok', result)
        self.assertEqual(events[1], [
            ('controller', 'check', 10, 5),
            ('controller', 'once', 10, 5),
            ('history', 'check', 1, 1)])
        self.assertEqual(result['cycleRequestSlots'], 24)
        self.assertEqual((events[4], events[5]), ([], []))

    def test_expanded_preflight_checks_same_controller_capacity(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 1,
                   'requestsSent': 0, 'publishable': False}
        deps, events = self.harness([('controller', 'check', (0, waiting))])
        result = SCHEDULED['preflight'](
            invoke=deps['invoke'], load_ack=deps['load_ack'],
            max_areas=10, max_ids=5)
        self.assertEqual(result['phase'], 'waiting_capacity')
        self.assertEqual(events[1], [('controller', 'check', 10, 5)])

    def test_missing_prior_ack_fails_closed_before_once(self):
        ready = {'phase': 'ready', 'cycle': 2,
                 'priorCheckpointSha256': 'old',
                 'requestsSent': 0, 'publishable': False}
        deps, events = self.harness([('controller', 'check', (0, ready))])
        result = SCHEDULED['run_cycle'](**deps)
        pending, calls, acks, records, stops, disables = events
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'prior_ack_missing')
        self.assertEqual([name for name, _, _, _ in calls], ['controller'])
        self.assertEqual((len(stops), len(disables)), (1, 1))
        self.assertEqual((pending, acks), ([], []))

    def test_blocked_child_stops_and_disables_without_history(self):
        ready = {'phase': 'ready', 'cycle': 1,
                 'requestsSent': 0, 'publishable': False}
        failed = {'phase': 'blocked', 'cycle': 1,
                  'error': 'HTTP 429', 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, ready)),
            ('controller', 'once', (2, failed))])
        result = SCHEDULED['run_cycle'](**deps)
        pending, calls, acks, records, stops, disables = events
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual((len(calls), len(stops), len(disables)), (2, 1, 1))
        self.assertEqual((pending, acks), ([], []))

    def test_post_verifier_mismatch_stops_before_ok_receipt(self):
        ready = {'phase': 'ready', 'cycle': 1,
                 'priorSavedPageCount': 159,
                 'priorCompletedDetailCount': 41,
                 'requestsSent': 0, 'publishable': False}
        once = {'phase': 'waiting', 'cycle': 1,
                'newListPages': 1, 'newCompleteDetails': 1,
                'checkpointSha256': 'new',
                'mirrorSnapshotSha256': 'mirror', 'publishable': False}
        wrong = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'savedPageCount': 160, 'completedDetailCount': 42,
                 'checkpointSha256': 'other',
                 'mirrorSnapshotSha256': 'mirror', 'requestSlots': 4,
                 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, ready)),
            ('controller', 'once', (0, once)),
            ('history', 'check', (0, wrong))])
        result = SCHEDULED['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(events[2], [])
        self.assertEqual((len(events[4]), len(events[5])), (1, 1))

    def test_disable_failure_still_writes_emergency_stop(self):
        deps, events = self.harness([
            ('controller', 'check', (2, {'phase': 'blocked',
                                        'publishable': False}))],
            disable_failure=True)
        result = SCHEDULED['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['disableErrorType'], 'OSError')
        self.assertEqual((len(events[4]), len(events[5])), (1, 1))

    def test_expanded_budget_is_rejected_before_any_child(self):
        deps, events = self.harness([])
        result = SCHEDULED['run_cycle'](**deps, max_areas=20, max_ids=12)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(events[1], [])
        self.assertEqual((len(events[4]), len(events[5])), (1, 1))

    def test_misconfigured_working_directory_stops_before_child(self):
        deps, events = self.harness([])
        globals_ = SCHEDULED['run_cycle'].__globals__
        with mock.patch.dict(globals_, {'PROJECT': PROJECT / 'wrong-cwd'}):
            result = SCHEDULED['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'blocked')
        self.assertEqual(result['reasonCode'], 'project_working_directory_invalid')
        self.assertEqual(events[1], [])
        self.assertEqual((len(events[4]), len(events[5])), (1, 1))

    def test_manual_adoption_requires_history_before_ack(self):
        ready = {'phase': 'ready', 'cycle': 2,
                 'priorCheckpointSha256': 'old',
                 'requestsSent': 0, 'publishable': False}
        old = {'phase': 'verified_waiting', 'completedCycles': 1,
               'checkpointSha256': 'old', 'mirrorSnapshotSha256': 'mirror',
               'requestSlots': 5, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, ready)),
            ('history', 'check', (0, old))])
        result = SCHEDULED['adopt_current'](
            invoke=deps['invoke'], load_ack=deps['load_ack'],
            save_ack=deps['save_ack'])
        self.assertEqual(result['phase'], 'manual_adopted')
        self.assertEqual(events[2][0]['source'], 'manual-adoption')
        self.assertEqual(events[2][0]['cumulativeRequestSlots'], 5)
        self.assertEqual([name for name, _, _, _ in events[1]],
                         ['controller', 'history'])

    def test_manual_adoption_accepts_waiting_without_prior_checkpoint_field(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 2,
                   'requestsSent': 0, 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'checkpointSha256': 'old',
                 'mirrorSnapshotSha256': 'mirror',
                 'requestSlots': 5, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, waiting)),
            ('history', 'check', (0, proof))])
        result = SCHEDULED['adopt_current'](
            invoke=deps['invoke'], load_ack=deps['load_ack'],
            save_ack=deps['save_ack'])
        self.assertEqual(result['phase'], 'manual_adopted')
        self.assertEqual(events[2][0]['checkpointSha256'], 'old')

    def test_expanded_adoption_checks_same_controller_capacity(self):
        waiting = {'phase': 'waiting_capacity', 'cycle': 2,
                   'requestsSent': 0, 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'checkpointSha256': 'old',
                 'mirrorSnapshotSha256': 'mirror',
                 'requestSlots': 5, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, waiting)),
            ('history', 'check', (0, proof))])
        result = SCHEDULED['adopt_current'](
            invoke=deps['invoke'], load_ack=deps['load_ack'],
            save_ack=deps['save_ack'], max_areas=10, max_ids=5)
        self.assertEqual(result['phase'], 'manual_adopted')
        self.assertEqual(events[1][0], ('controller', 'check', 10, 5))

    def test_terminal_precheck_uses_history_and_disables_without_once(self):
        terminal = {'phase': 'first_pages_complete', 'completedCycles': 42,
                    'checkpointSha256': 'last', 'requestsSent': 0,
                    'publishable': False}
        proof = {'phase': 'first_pages_complete', 'completedCycles': 42,
                 'checkpointSha256': 'last', 'mirrorSnapshotSha256': 'mirror',
                 'requestSlots': 100, 'publishable': False}
        deps, events = self.harness([
            ('controller', 'check', (0, terminal)),
            ('history', 'check', (0, proof))])
        result = SCHEDULED['run_cycle'](**deps)
        self.assertEqual(result['phase'], 'terminal_verified')
        self.assertEqual([name for name, _, _, _ in events[1]],
                         ['controller', 'history'])
        self.assertEqual((len(events[4]), len(events[5])), (0, 1))

    def test_post_history_request_slots_cannot_go_backwards(self):
        pre = {'priorSavedPageCount': 159, 'priorCompletedDetailCount': 41}
        once = {'phase': 'waiting', 'cycle': 2, 'newListPages': 1,
                'newCompleteDetails': 1, 'checkpointSha256': 'new',
                'mirrorSnapshotSha256': 'mirror'}
        proof = {'phase': 'verified_waiting', 'completedCycles': 2,
                 'savedPageCount': 160, 'completedDetailCount': 42,
                 'checkpointSha256': 'new',
                 'mirrorSnapshotSha256': 'mirror', 'requestSlots': 8,
                 'publishable': False}
        with self.assertRaisesRegex(SCHEDULED['GateError'], 'post_history_invalid'):
            SCHEDULED['verified_result'](
                pre, once, lambda *_: (0, proof), prior_slots=9)

    def test_prior_history_request_slots_must_match_ack(self):
        pre = {'cycle': 2, 'priorCheckpointSha256': 'old'}
        ack = {'phase': 'ok', 'cycleNumber': 1,
               'checkpointSha256': 'old',
               'mirrorSnapshotSha256': 'mirror',
               'cumulativeRequestSlots': 5, 'publishable': False}
        proof = {'phase': 'verified_waiting', 'completedCycles': 1,
                 'checkpointSha256': 'old',
                 'mirrorSnapshotSha256': 'mirror',
                 'requestSlots': 4, 'publishable': False}
        with self.assertRaisesRegex(SCHEDULED['GateError'], 'prior_history_invalid'):
            SCHEDULED['verified_prior'](
                pre, lambda *_: (0, proof), lambda _cycle: ack)

    def test_post_history_request_slots_must_be_integer(self):
        pre = {'priorSavedPageCount': 159, 'priorCompletedDetailCount': 41}
        once = {'phase': 'waiting', 'cycle': 2, 'newListPages': 1,
                'newCompleteDetails': 1, 'checkpointSha256': 'new',
                'mirrorSnapshotSha256': 'mirror'}
        proof = {'phase': 'verified_waiting', 'completedCycles': 2,
                 'savedPageCount': 160, 'completedDetailCount': 42,
                 'checkpointSha256': 'new',
                 'mirrorSnapshotSha256': 'mirror', 'requestSlots': True,
                 'publishable': False}
        with self.assertRaisesRegex(SCHEDULED['GateError'], 'post_history_invalid'):
            SCHEDULED['verified_result'](
                pre, once, lambda *_: (0, proof), prior_slots=0)


class SchedulerDefinitionTests(unittest.TestCase):
    def test_cli_forwards_expanded_bounds_to_all_actions(self):
        calls = []

        def fake_run_cycle(*, max_areas, max_ids):
            calls.append(('run', max_areas, max_ids))
            return {'phase': 'ok'}

        def fake_preflight(*, max_areas, max_ids):
            calls.append(('preflight', max_areas, max_ids))
            return {'phase': 'eligible'}

        def fake_adopt_current(*, max_areas, max_ids):
            calls.append(('adopt', max_areas, max_ids))
            return {'phase': 'manual_adopted'}

        globals_ = SCHEDULED['main'].__globals__
        replacements = {'run_cycle': fake_run_cycle,
                        'preflight': fake_preflight,
                        'adopt_current': fake_adopt_current,
                        'PROJECT': Path.cwd().resolve()}
        with mock.patch.dict(globals_, replacements), mock.patch('builtins.print'):
            for action in ('--run', '--preflight', '--adopt-current'):
                self.assertEqual(SCHEDULED['main'](
                    [action, '--max-areas', '10', '--max-ids', '5']), 0)
        self.assertEqual(calls, [('run', 10, 5),
                                 ('preflight', 10, 5),
                                 ('adopt', 10, 5)])

    def test_controller_once_parses_first_page_report_then_final_result(self):
        first = {'runId': 'firstpage-20261119-auto-0019',
                 'phase': 'finished', 'exitCode': 1, 'publishable': False}
        final = {'phase': 'waiting', 'cycle': 5,
                 'newListPages': 1, 'newCompleteDetails': 1,
                 'publishable': False}
        output = json.dumps(first) + '\n' + json.dumps(final) + '\n'
        process = subprocess.CompletedProcess([], 0, output, '')
        with mock.patch.object(SCHEDULED['subprocess'], 'run',
                               return_value=process):
            code, result = SCHEDULED['invoke_json']('controller', 'once')
        self.assertEqual(code, 0)
        self.assertEqual(result, final)

    def test_controller_once_retains_blocked_final_result(self):
        first = {'runId': 'firstpage-20261119-auto-0019',
                 'phase': 'finished', 'exitCode': 2, 'publishable': False}
        final = {'phase': 'blocked', 'cycle': 5,
                 'error': 'FetchError: HTTP 429', 'publishable': False}
        process = subprocess.CompletedProcess(
            [], 2, json.dumps(first) + '\n' + json.dumps(final) + '\n', '')
        with mock.patch.object(SCHEDULED['subprocess'], 'run',
                               return_value=process):
            code, result = SCHEDULED['invoke_json']('controller', 'once')
        self.assertEqual((code, result), (2, final))

    def test_child_output_rejects_noise_or_unrelated_first_page(self):
        first = {'runId': 'firstpage-20261119-auto-0019',
                 'phase': 'finished', 'exitCode': 1, 'publishable': False}
        final = {'phase': 'waiting', 'cycle': 5, 'publishable': False}
        wrong = {**first, 'runId': 'firstpage-20261119-auto-0099'}
        cases = [
            ('noise\n' + json.dumps(final) + '\n', 'controller', 'once'),
            (json.dumps(first) + '\nnoise\n' + json.dumps(final) + '\n',
             'controller', 'once'),
            (json.dumps(wrong) + '\n' + json.dumps(final) + '\n',
             'controller', 'once'),
            (json.dumps(first) + '\n' + json.dumps(final) + '\n',
             'history', 'check'),
        ]
        for output, name, action in cases:
            with self.subTest(name=name, action=action, output=output):
                process = subprocess.CompletedProcess([], 0, output, '')
                with mock.patch.object(SCHEDULED['subprocess'], 'run',
                                       return_value=process):
                    with self.assertRaisesRegex(
                            SCHEDULED['GateError'],
                            f'{name}_{action}_invalid_json'):
                        SCHEDULED['invoke_json'](name, action)

    def test_scheduler_receipts_do_not_change_official_source_inventory(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / 'project'
            scripts = project / 'scripts'
            scripts.mkdir(parents=True)
            shutil.copyfile(
                PROJECT / 'scripts/run-mca-v4-continuation-scheduled.py',
                scripts / 'run-mca-v4-continuation-scheduled.py')
            isolated = runpy.run_path(
                str(scripts / 'run-mca-v4-continuation-scheduled.py'),
                run_name='test_mca_v4_scheduler_isolated')
            root = isolated['ROOT']
            root.mkdir(parents=True)
            before = SYNC['inventory'](root)
            ack = {'phase': 'ok', 'cycleNumber': 1,
                   'source': 'manual-adoption',
                   'checkpointSha256': 'a' * 64,
                   'mirrorSnapshotSha256': 'b' * 64,
                   'cumulativeRequestSlots': 5,
                   'publishable': False}
            isolated['save_ack'](ack)
            isolated['record']({'phase': 'waiting_capacity',
                                'requestsSent': 0, 'publishable': False})
            self.assertEqual(isolated['load_ack'](1)['checkpointSha256'],
                             'a' * 64)
            self.assertEqual(SYNC['inventory'](root), before)
            self.assertTrue(isolated['STOP_PATH'].is_relative_to(root))

    @unittest.skipUnless(shutil.which('powershell.exe'), 'PowerShell unavailable')
    def test_task_readback_checks_existing_hourly_trigger_and_new_arguments(self):
        script = PROJECT / 'scripts/install-mca-v4-continuation-task.ps1'
        source = script.read_text(encoding='utf-8')
        self.assertIn('Test-TaskContract $Existing', source)
        self.assertIn('Test-TaskContract $Created', source)
        command = r'''
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile(
    '__SCRIPT__', [ref]$tokens, [ref]$errors)
if ($errors.Count -ne 0) { throw 'PowerShell syntax error' }
$contract = $ast.Find({ param($node)
    $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
    $node.Name -eq 'Test-TaskContract'
}, $true)
if ($null -eq $contract) { throw 'Task contract function missing' }
Invoke-Expression $contract.Extent.Text
$task = [pscustomobject]@{
    State = 'Disabled'
    Settings = [pscustomobject]@{ MultipleInstances = 'IgnoreNew' }
    Actions = @([pscustomobject]@{
        Execute = 'python.exe'; WorkingDirectory = 'project'; Arguments = '--run'
    })
    Triggers = @([pscustomobject]@{
        Repetition = [pscustomobject]@{ Interval = 'PT1H' }
    })
}
$valid = Test-TaskContract $task 'python.exe' 'project' '--run'
$task.Triggers[0].Repetition.Interval = 'PT5M'
$wrongInterval = Test-TaskContract $task 'python.exe' 'project' '--run'
$task.Triggers[0].Repetition.Interval = 'PT1H'
$task.Actions[0].Arguments = '--other'
$wrongArguments = Test-TaskContract $task 'python.exe' 'project' '--run'
@{ valid = $valid; wrongInterval = $wrongInterval;
   wrongArguments = $wrongArguments } | ConvertTo-Json -Compress
'''.replace('__SCRIPT__', str(script).replace("'", "''"))
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
             command], cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout),
                         {'valid': True, 'wrongInterval': False,
                          'wrongArguments': False})

    def test_ack_and_emergency_stop_are_exclusive_private_files(self):
        with tempfile.TemporaryDirectory() as folder:
            globals_ = SCHEDULED['save_ack'].__globals__
            replacement = {'ACK_DIR': Path(folder) / 'acks',
                           'STOP_PATH': Path(folder) / 'continuation.stop'}
            with mock.patch.dict(globals_, replacement):
                ack = {'phase': 'ok', 'cycleNumber': 1,
                       'source': 'manual-adoption',
                       'checkpointSha256': 'a' * 64,
                       'mirrorSnapshotSha256': 'b' * 64,
                       'cumulativeRequestSlots': 5,
                       'publishable': False}
                SCHEDULED['save_ack'](ack)
                self.assertEqual(SCHEDULED['load_ack'](1)['checkpointSha256'],
                                 'a' * 64)
                with self.assertRaises(FileExistsError):
                    SCHEDULED['save_ack'](ack)
                SCHEDULED['emergency_stop']({'reasonCode': 'test_failure'})
                original = replacement['STOP_PATH'].read_bytes()
                SCHEDULED['emergency_stop']({'reasonCode': 'later_failure'})
                self.assertEqual(replacement['STOP_PATH'].read_bytes(), original)

    @unittest.skipUnless(shutil.which('powershell.exe') and sys.platform == 'win32',
                         'Task Scheduler COM requires Windows')
    def test_rendered_xml_is_accepted_by_task_scheduler_parser(self):
        # Parsing a definition neither registers nor starts a task.
        script = PROJECT / 'scripts/install-mca-v4-continuation-task.ps1'
        command = r'''
$ErrorActionPreference = 'Stop'
$xml = & powershell.exe -NoProfile -NonInteractive -File '__SCRIPT__' -RenderXml -PythonExe '__PYTHON__' | Out-String
if ($LASTEXITCODE -ne 0) { throw 'render failed' }
$service = New-Object -ComObject Schedule.Service
$service.Connect()
$task = $service.NewTask(0)
$task.XmlText = $xml
'parsed'
'''.replace('__SCRIPT__', str(script).replace("'", "''"))
        command = command.replace('__PYTHON__', sys.executable.replace("'", "''"))
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
             command], cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('parsed', result.stdout)

    @unittest.skipUnless(shutil.which('powershell.exe'), 'PowerShell unavailable')
    def test_rendered_task_is_disabled_hourly_and_single_instance(self):
        script = PROJECT / 'scripts/install-mca-v4-continuation-task.ps1'
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-File',
             str(script), '-RenderXml', '-PythonExe', sys.executable],
            cwd=PROJECT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        root = ET.fromstring(result.stdout)
        ns = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        self.assertEqual(root.findtext('t:Settings/t:Enabled', namespaces=ns),
                         'false')
        self.assertEqual(root.findtext(
            't:Settings/t:MultipleInstancesPolicy', namespaces=ns), 'IgnoreNew')
        self.assertEqual(root.findtext(
            't:Triggers/t:CalendarTrigger/t:Repetition/t:Interval',
            namespaces=ns), 'PT1H')
        self.assertEqual(root.findtext(
            't:Actions/t:Exec/t:Command', namespaces=ns), sys.executable)
        self.assertEqual(root.findtext(
            't:Actions/t:Exec/t:WorkingDirectory', namespaces=ns), str(PROJECT))
        arguments = root.findtext('t:Actions/t:Exec/t:Arguments', namespaces=ns)
        self.assertIn(str(PROJECT / 'scripts/run-mca-v4-continuation-scheduled.py'),
                      arguments)
        self.assertIn('--run --max-areas 10 --max-ids 5', arguments)
        self.assertIn(
            '$Wrapper --preflight --max-areas 10 --max-ids 5',
            script.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
