"""Offline contract tests for the bounded, read-only V5 runtime probe."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import unittest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts/mca-windows-probe-v5.py'


class WindowsProbeV5Tests(unittest.TestCase):
    def module(self):
        self.assertTrue(SCRIPT.exists(), 'the independent V5 probe is missing')
        return runpy.run_path(str(SCRIPT), run_name='mca_windows_probe_v5_test')

    @staticmethod
    def runner(tasks, processes, *, calls=None):
        def run(command, **kwargs):
            if calls is not None:
                calls.append((command, kwargs))
            script = command[-1]
            if 'Get-ScheduledTask' in script:
                payload = tasks
            elif 'Get-CimInstance' in script:
                payload = processes
            else:
                raise AssertionError('unexpected local command')
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), '')
        return run

    def disabled_tasks(self, module):
        return [{'name': name, 'state': 'Disabled'} for name in module['TASK_NAMES']]

    def test_reads_all_nine_tasks_and_processes_in_separate_bounded_calls(self):
        module = self.module()
        calls = []
        report = module['observe_quiet_runtime'](
            runner=self.runner(self.disabled_tasks(module), [], calls=calls))
        self.assertEqual(len(module['TASK_NAMES']), 9)
        self.assertEqual(set(report['tasks']), set(module['TASK_NAMES']))
        self.assertEqual(set(report['tasks'].values()), {'Disabled'})
        self.assertEqual(report['processes'], [])
        self.assertEqual(set(report['timingsMs']), {'tasks', 'processes'})
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(command[0] == 'powershell.exe' for command, _ in calls))
        self.assertTrue(all(kwargs['timeout'] == 15 for _, kwargs in calls))
        self.assertIn('Get-ScheduledTask', calls[0][0][-1])
        self.assertIn('Get-CimInstance', calls[1][0][-1])
        self.assertNotIn('https://', str(calls))

    def test_non_disabled_or_missing_task_blocks_before_process_probe(self):
        module = self.module()
        for kind in ('running', 'missing'):
            with self.subTest(kind=kind):
                rows = self.disabled_tasks(module)
                if kind == 'running':
                    rows[-1]['state'] = 'Ready'
                else:
                    rows.pop()
                calls = []
                with self.assertRaises(module['RuntimeProbeError']) as caught:
                    module['observe_quiet_runtime'](
                        runner=self.runner(rows, [], calls=calls))
                self.assertEqual(caught.exception.stage, 'tasks')
                self.assertEqual(len(calls), 1)

    def test_unexpected_v4_process_blocks_without_leaking_command_line(self):
        module = self.module()
        command_line = ('C:/Python/python.exe scripts/run-mca-interleave-v4-continuation.py '
                        '--secret private-value')
        processes = [{'pid': 123456, 'name': 'python.exe',
                      'commandLine': command_line}]
        with self.assertRaises(module['RuntimeProbeError']) as caught:
            module['observe_quiet_runtime'](
                runner=self.runner(self.disabled_tasks(module), processes))
        self.assertEqual(caught.exception.stage, 'processes')
        self.assertNotIn('private-value', str(caught.exception))
        self.assertNotIn('commandLine', str(caught.exception))

    def test_only_verified_scheduler_parent_can_be_excluded(self):
        module = self.module()
        parent_pid = os.getppid()
        wrapper = PROJECT / 'scripts/run-mca-v5-continuation-scheduled.py'
        processes = [
            {'pid': os.getpid(), 'name': 'python.exe',
             'commandLine': 'python scripts/run-mca-interleave-v4-continuation.py'},
            {'pid': parent_pid, 'name': 'python.exe',
             'commandLine': (f'python.exe "{wrapper}" --run '
                             '--max-areas 10 --max-ids 5')},
        ]
        with self.assertRaises(module['RuntimeProbeError']):
            module['observe_quiet_runtime'](
                runner=self.runner(self.disabled_tasks(module), processes))
        report = module['observe_quiet_runtime'](
            scheduler_parent_pid=parent_pid,
            runner=self.runner(self.disabled_tasks(module), processes))
        self.assertEqual(report['processes'], [])
        processes[1]['commandLine'] = (
            f'python.exe "{wrapper}" --run --max-areas 99 --max-ids 5')
        with self.assertRaises(module['RuntimeProbeError']) as caught:
            module['observe_quiet_runtime'](
                scheduler_parent_pid=parent_pid,
                runner=self.runner(self.disabled_tasks(module), processes))
        self.assertEqual(caught.exception.reason, 'scheduler_parent_invalid')
        with self.assertRaises(ValueError):
            module['observe_quiet_runtime'](
                scheduler_parent_pid=parent_pid + 4,
                runner=self.runner(self.disabled_tasks(module), processes))

    def test_read_only_scheduler_modes_do_not_authorize_collection(self):
        module = self.module()
        wrapper = PROJECT / 'scripts/run-mca-v5-continuation-scheduled.py'
        process = {'pid': os.getppid(), 'name': 'python.exe',
                   'commandLine': (f'python.exe "{wrapper}" --preflight '
                                   '--max-areas 10 --max-ids 5')}
        run = self.runner(self.disabled_tasks(module), [process])
        with self.assertRaises(module['RuntimeProbeError']):
            module['observe_quiet_runtime'](
                scheduler_parent_pid=os.getppid(), runner=run)
        report = module['observe_quiet_runtime'](
            scheduler_parent_pid=os.getppid(),
            scheduler_allowed_modes=('run', 'preflight', 'adopt-current'),
            runner=run)
        self.assertEqual(report['processes'], [])
        with self.assertRaises(ValueError):
            module['observe_quiet_runtime'](
                scheduler_parent_pid=os.getppid(),
                scheduler_allowed_modes=('run', 'unexpected'), runner=run)

    def test_timeout_identifies_stage_and_does_not_retry(self):
        module = self.module()
        for stage in ('tasks', 'processes'):
            with self.subTest(stage=stage):
                calls = []

                def time_out(command, **kwargs):
                    calls.append(command)
                    if (stage == 'tasks' and 'Get-ScheduledTask' in command[-1]) or (
                            stage == 'processes' and 'Get-CimInstance' in command[-1]):
                        raise subprocess.TimeoutExpired(command, kwargs['timeout'])
                    return self.runner(self.disabled_tasks(module), [])(
                        command, **kwargs)

                with self.assertRaises(module['RuntimeProbeError']) as caught:
                    module['observe_quiet_runtime'](runner=time_out)
                self.assertEqual(caught.exception.stage, stage)
                self.assertEqual(caught.exception.reason, 'timeout')
                self.assertEqual(len(calls), 1 if stage == 'tasks' else 2)

    def test_malformed_or_failed_local_probe_blocks(self):
        module = self.module()
        for stdout, code in (('{', 0), ('[]', 1)):
            with self.subTest(stdout=stdout, code=code):
                def failed(command, **_kwargs):
                    return subprocess.CompletedProcess(command, code, stdout, '')
                with self.assertRaises(module['RuntimeProbeError']) as caught:
                    module['observe_quiet_runtime'](runner=failed)
                self.assertEqual(caught.exception.stage, 'tasks')

    def test_extra_fields_and_unknown_process_command_line_block(self):
        module = self.module()
        task_rows = self.disabled_tasks(module)
        task_rows[0]['unexpected'] = 'private-value'
        with self.assertRaises(module['RuntimeProbeError']) as caught:
            module['observe_quiet_runtime'](runner=self.runner(task_rows, []))
        self.assertEqual(caught.exception.stage, 'tasks')
        self.assertNotIn('private-value', str(caught.exception))
        for process in (
            {'pid': 123458, 'name': 'python.exe', 'commandLine': None},
            {'pid': 123458, 'name': 'python.exe', 'commandLine': 'python x.py',
             'unexpected': 'private-value'},
        ):
            with self.subTest(process=process):
                with self.assertRaises(module['RuntimeProbeError']) as caught:
                    module['observe_quiet_runtime'](
                        runner=self.runner(self.disabled_tasks(module), [process]))
                self.assertEqual(caught.exception.stage, 'processes')
                self.assertNotIn('private-value', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
