"""Offline behavior checks for the Windows MCA runtime watcher."""

import base64
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import inspect
import io
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / 'scripts' / 'check-mca-windows-runtime.py'
NOW = datetime(2026, 11, 19, 8, 40, tzinfo=timezone.utc)


class WindowsRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.exists(), 'read-only Windows runtime checker is missing')
        self.module = runpy.run_path(str(SCRIPT))
        self.tasks = {
            'stage': {'state': 'Running', 'execute': 'C:/Python/python.exe',
                      'arguments': 'scripts/run-mca-stage-handoff.py',
                      'workingDirectory': str(PROJECT), 'lastTaskResult': 267009},
            'observed': {'state': 'Ready', 'execute': 'C:/Python/python.exe',
                         'arguments': 'scripts/run-mca-observed-stage-handoff.py',
                         'workingDirectory': str(PROJECT), 'lastTaskResult': 0},
        }
        self.processes = [
            {'pid': 100, 'ppid': 1, 'name': 'python.exe',
             'commandLine': 'C:/Python/python.exe scripts/run-mca-stage-handoff.py'},
            {'pid': 101, 'ppid': 100, 'name': 'python.exe',
             'commandLine': f'C:/Python/python.exe {PROJECT}/scripts/run-mca-area-first-pages-auto.py'},
            {'pid': 102, 'ppid': 101, 'name': 'python.exe',
             'commandLine': f'C:/Python/python.exe {PROJECT}/scripts/collect-mca-area-first-pages.py --run-id test'},
        ]
        self.health = {
            'currentStage': 'firstPages', 'nationalComplete': False,
            'stages': {
                'firstPages': {'state': 'waiting', 'code': 'waiting',
                               'lastSuccessfulResponseAtUtc': '2026-11-19T08:38:00+00:00',
                               'reportedCounts': {'seedCount': 3289,
                                                  'completedAreaCount': 58,
                                                  'pendingAreaCount': 3231}},
            },
            'cooldown': {'state': 'unknown', 'remainingSeconds': None},
            'hourlyBudget': {'state': 'available', 'remaining': 4,
                             'resumeAtUtc': None},
            'lastSuccessfulResponseAtUtc': '2026-11-19T08:38:00+00:00',
            'noProgressSeconds': 120,
        }
        self.stage_status = {'phase': 'running', 'stage': 'first-page-controller',
                             'startedAtUtc': '2026-11-19T07:59:00+00:00'}
        self.first_page_status = {'phase': 'running', 'runId': 'firstpage-20261119-auto-0004',
                                  'startedAtUtc': '2026-11-19T08:21:00+00:00'}

    def check(self, **overrides):
        inputs = dict(health=self.health, tasks=self.tasks, processes=self.processes,
                      stage_status=self.stage_status,
                      first_page_status=self.first_page_status,
                      observed_status={'phase': 'waiting', 'stage': 'first-pages'},
                      project=PROJECT, now=NOW)
        inputs.update(overrides)
        return self.module['assess_runtime'](**inputs)

    def detail_case(self):
        health = deepcopy(self.health)
        health['lastSuccessfulResponseAtUtc'] = '2026-11-19T08:10:00+00:00'
        health['noProgressSeconds'] = 1800
        health['incrementalDetail'] = {
            'status': {'runId': 'inc-20261119-0002', 'phase': 'running',
                       'startedAtUtc': '2026-11-19T08:20:00+00:00',
                       'newlySavedDetails': 8, 'error': None, 'rateLimited': False},
            'lastVerifiedResponseAtUtc': '2026-11-19T08:38:00+00:00',
        }
        stage_status = deepcopy(self.stage_status)
        stage_status.update(stage='incremental-detail-controller',
                            activeDetailRunId='inc-20261119-0002')
        processes = [self.processes[0],
                     {'pid': 103, 'ppid': 100, 'name': 'python.exe',
                      'commandLine': ('C:/Python/python.exe '
                                      'scripts/collect-mca-incremental-details.py '
                                      '--run-id inc-20261119-0002')}]
        return dict(health=health, stage_status=stage_status,
                    first_page_status={'phase': 'finished'}, processes=processes)

    def test_running_scheduler_result_and_waiting_handoff_do_not_hide_live_chain(self):
        report = self.check()
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'first_pages_collecting', 0))
        self.assertTrue(report['processLivenessVerified'])
        self.assertEqual(report['counts']['completedAreaCount'], 58)
        self.assertNotIn('commandLine', str(report))

    def test_hourly_budget_wait_is_not_stalled_collection(self):
        health = deepcopy(self.health)
        health['hourlyBudget'].update(state='exhausted', remaining=0,
                                      resumeAtUtc='2026-11-19T09:05:00+00:00')
        health['noProgressSeconds'] = 2400
        report = self.check(health=health)
        self.assertEqual((report['code'], report['exitCode']), ('hourly_budget_wait', 0))

    def test_rate_limit_cooldown_requires_attention_without_retrying(self):
        health = deepcopy(self.health)
        health['cooldown'].update(state='active', remainingSeconds=900)
        report = self.check(health=health)
        self.assertEqual((report['code'], report['exitCode']), ('rate_limit_cooldown', 1))

    def test_running_status_without_stage_process_is_a_failure(self):
        report = self.check(processes=[])
        self.assertEqual((report['code'], report['exitCode']), ('stage_process_missing', 1))
        self.assertFalse(report['processLivenessVerified'])

    def test_old_running_child_without_collector_is_a_failure(self):
        report = self.check(processes=self.processes[:2])
        self.assertEqual((report['code'], report['exitCode']), ('collector_process_missing', 1))

    def test_processes_must_form_the_real_parent_child_chain(self):
        processes = deepcopy(self.processes)
        processes[2]['ppid'] = 999
        report = self.check(processes=processes)
        self.assertEqual((report['code'], report['exitCode']), ('collector_process_missing', 1))

    def test_wrong_task_action_is_reported_without_repeating_command(self):
        tasks = deepcopy(self.tasks)
        tasks['stage']['arguments'] = 'scripts/unknown.py --secret private-value'
        report = self.check(tasks=tasks)
        self.assertEqual((report['code'], report['exitCode']), ('stage_task_action_mismatch', 1))
        self.assertNotIn('private-value', str(report))

    def test_stage_interleave_action_is_accepted(self):
        tasks = deepcopy(self.tasks)
        tasks['stage']['arguments'] = 'scripts/run-mca-stage-handoff.py --interleave-details'
        report = self.check(tasks=tasks)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'first_pages_collecting', 0))

    def test_stage_interleave_action_rejects_extra_or_unknown_parameters(self):
        for arguments in (
                'scripts/run-mca-stage-handoff.py --interleave-details --extra',
                'scripts/run-mca-stage-handoff.py --unknown',
                'scripts/run-mca-stage-handoff.py --interleave-details=1'):
            with self.subTest(arguments=arguments):
                tasks = deepcopy(self.tasks)
                tasks['stage']['arguments'] = arguments
                report = self.check(tasks=tasks)
                self.assertEqual((report['code'], report['exitCode']),
                                 ('stage_task_action_mismatch', 1))

    def test_observed_action_does_not_accept_stage_interleave_parameter(self):
        tasks = deepcopy(self.tasks)
        tasks['observed']['arguments'] += ' --interleave-details'
        report = self.check(tasks=tasks)
        self.assertEqual((report['code'], report['exitCode']),
                         ('observed_task_action_mismatch', 1))

    def test_incremental_detail_uses_its_verified_response_not_old_first_page(self):
        report = self.check(**self.detail_case())
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'incremental_details_collecting', 0))
        self.assertEqual(report['noProgressSeconds'], 120)
        self.assertTrue(report['processLivenessVerified'])

    def test_incremental_detail_stale_response_still_raises_alarm(self):
        case = self.detail_case()
        case['health']['noProgressSeconds'] = 120
        case['health']['incrementalDetail']['status']['startedAtUtc'] = (
            '2026-11-19T08:00:00+00:00')
        case['health']['incrementalDetail']['lastVerifiedResponseAtUtc'] = (
            '2026-11-19T08:20:00+00:00')
        report = self.check(**case)
        self.assertEqual((report['code'], report['exitCode']), ('collection_stalled', 1))

    def test_incremental_detail_without_response_stalls_from_run_start(self):
        case = self.detail_case()
        case['health']['noProgressSeconds'] = 120
        case['health']['incrementalDetail']['lastVerifiedResponseAtUtc'] = None
        report = self.check(**case)
        self.assertEqual((report['code'], report['exitCode']), ('collection_stalled', 1))

    def test_incremental_detail_requires_direct_stage_child(self):
        case = self.detail_case()
        case['processes'][1]['ppid'] = 999
        report = self.check(**case)
        self.assertEqual((report['code'], report['exitCode']),
                         ('incremental_detail_collector_missing', 1))

    def test_incremental_detail_status_must_match_active_run(self):
        case = self.detail_case()
        case['health']['incrementalDetail']['status']['runId'] = 'inc-20261119-0003'
        report = self.check(**case)
        self.assertEqual((report['code'], report['exitCode']),
                         ('incremental_detail_status_mismatch', 1))

    def test_missing_detail_status_waits_for_verified_recent_child_only(self):
        case = self.detail_case()
        case['stage_status']['activeDetailRunId'] = 'inc-20261119-0003'
        case['health']['incrementalDetail'] = {
            'status': None, 'lastVerifiedResponseAtUtc': None}
        case['processes'][1]['commandLine'] = (
            'C:/Python/python.exe scripts/collect-mca-incremental-details.py '
            '--run-id inc-20261119-0003')
        case['processes'][1]['createdAtUtc'] = '2026-11-19T08:39:20+00:00'
        report = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('waiting', 'incremental_detail_status_starting', 0))
        self.assertEqual(report['noProgressSeconds'], 40)
        self.assertIsNone(report['lastSuccessfulResponseAtUtc'])

    def test_missing_detail_status_stale_or_wrong_run_child_alerts(self):
        case = self.detail_case()
        case['stage_status']['activeDetailRunId'] = 'inc-20261119-0003'
        case['health']['incrementalDetail'] = {
            'status': None, 'lastVerifiedResponseAtUtc': None}
        for created, command in (
                ('2026-11-19T08:37:00+00:00',
                 'python.exe scripts/collect-mca-incremental-details.py --run-id inc-20261119-0003'),
                ('2026-11-19T08:39:20+00:00',
                 'python.exe scripts/collect-mca-incremental-details.py --run-id inc-20261119-0002')):
            with self.subTest(created=created, command=command):
                processes = deepcopy(case['processes'])
                processes[1].update(createdAtUtc=created, commandLine=command)
                report = self.check(processes=processes, **{
                    key: value for key, value in case.items() if key != 'processes'})
                self.assertEqual((report['code'], report['exitCode']),
                                 ('incremental_detail_status_mismatch', 1))

    def test_disabled_observed_task_still_requires_attention_during_details(self):
        case = self.detail_case()
        tasks = deepcopy(self.tasks)
        tasks['observed']['state'] = 'Disabled'
        report = self.check(tasks=tasks, **case)
        self.assertEqual((report['code'], report['exitCode']),
                         ('observed_task_not_enabled', 1))
        self.assertEqual(report['lastSuccessfulResponseAtUtc'],
                         '2026-11-19T08:38:00+00:00')
        self.assertEqual(report['noProgressSeconds'], 120)

    def test_disabled_stage_task_still_requires_attention_during_details(self):
        case = self.detail_case()
        tasks = deepcopy(self.tasks)
        tasks['stage']['state'] = 'Disabled'
        report = self.check(tasks=tasks, **case)
        self.assertEqual((report['code'], report['exitCode']),
                         ('stage_task_not_enabled', 1))

    def test_local_detail_progress_requires_valid_raw_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'batch-runs').mkdir()
            (root / 'batch-runs/stage-handoff.status.json').write_text(json.dumps({
                'phase': 'running', 'stage': 'incremental-detail-controller',
                'activeDetailRunId': 'inc-20261119-0002'}), encoding='utf-8')
            detail_dir = root / 'national-incremental-details-20261119'
            (detail_dir / 'batch-runs').mkdir(parents=True)
            (detail_dir / 'batch-runs/inc-20261119-0002.status.json').write_text(
                json.dumps({'runId': 'inc-20261119-0002', 'phase': 'running',
                            'startedAtUtc': '2026-11-19T08:20:00+00:00'}),
                encoding='utf-8')
            endpoint = 'orgBaseDetail'
            identifier = 'ID000001'
            body = {'code': 0, 'data': {'axbe0001': identifier}}
            raw = json.dumps(body).encode()
            fetcher = runpy.run_path(str(PROJECT / 'scripts/fetch-mca-institutions.py'))
            wrapper = {
                'schemaVersion': 1, 'requestedAtUtc': '2026-11-19T08:37:00+00:00',
                'fetchedAtUtc': '2026-11-19T08:38:00+00:00',
                'request': {'url': fetcher['API_BASE'] + endpoint, 'method': 'POST',
                            'params': {'axbe0001': identifier}},
                'httpStatus': 200, 'responseSha256': hashlib.sha256(raw).hexdigest(),
                'rawBodyBase64': base64.b64encode(raw).decode('ascii'),
                'response': body,
            }
            checkpoint = detail_dir / 'detail-checkpoints' / identifier / f'{endpoint}.json'
            checkpoint.parent.mkdir(parents=True)
            checkpoint.write_text(json.dumps(wrapper), encoding='utf-8')
            os.utime(checkpoint, (NOW.timestamp(), NOW.timestamp()))
            with patch.dict(self.module['HEALTH'],
                            {'snapshot': lambda _root, now: deepcopy(self.health)}):
                observed = self.module['_local_observation'](root, NOW)
                self.assertEqual(observed['health']['incrementalDetail']
                                 ['lastVerifiedResponseAtUtc'],
                                 '2026-11-19T08:38:00+00:00')
                wrapper['responseSha256'] = '0' * 64
                checkpoint.write_text(json.dumps(wrapper), encoding='utf-8')
                with self.assertRaises(ValueError):
                    self.module['_local_observation'](root, NOW)

    def test_runtime_process_filter_keeps_incremental_detail_child(self):
        case = self.detail_case()
        selected = self.module['runtime_processes'](case['processes'])
        self.assertEqual([item['pid'] for item in selected], [100, 103])

    def test_available_budget_and_stale_progress_raise_alarm(self):
        health = deepcopy(self.health)
        health['noProgressSeconds'] = 2400
        health['stages']['firstPages']['lastSuccessfulResponseAtUtc'] = (
            '2026-11-19T08:00:00+00:00')
        report = self.check(health=health)
        self.assertEqual((report['code'], report['exitCode']), ('collection_stalled', 1))

    def test_new_first_page_run_is_not_stalled_by_previous_run_response(self):
        health = deepcopy(self.health)
        health['noProgressSeconds'] = 1800
        health['stages']['firstPages']['lastSuccessfulResponseAtUtc'] = (
            '2026-11-19T08:10:00+00:00')
        stage_status = deepcopy(self.stage_status)
        stage_status['activeFirstPageRunId'] = 'firstpage-20261119-auto-0004'
        first_page_status = deepcopy(self.first_page_status)
        first_page_status['startedAtUtc'] = '2026-11-19T08:38:00+00:00'
        report = self.check(health=health, stage_status=stage_status,
                            first_page_status=first_page_status)
        self.assertEqual((report['code'], report['exitCode']),
                         ('first_pages_collecting', 0))
        self.assertIsNone(report['lastSuccessfulResponseAtUtc'])
        self.assertEqual(report['noProgressSeconds'], 120)

    def test_first_page_run_without_own_response_eventually_stalls(self):
        health = deepcopy(self.health)
        health['noProgressSeconds'] = 120
        health['stages']['firstPages']['lastSuccessfulResponseAtUtc'] = (
            '2026-11-19T07:59:00+00:00')
        stage_status = deepcopy(self.stage_status)
        stage_status['activeFirstPageRunId'] = 'firstpage-20261119-auto-0004'
        first_page_status = deepcopy(self.first_page_status)
        first_page_status['startedAtUtc'] = '2026-11-19T08:00:00+00:00'
        report = self.check(health=health, stage_status=stage_status,
                            first_page_status=first_page_status)
        self.assertEqual((report['code'], report['exitCode']), ('collection_stalled', 1))
        self.assertEqual(report['noProgressSeconds'], 2400)

    def test_first_page_uses_verified_response_from_current_run(self):
        health = deepcopy(self.health)
        health['noProgressSeconds'] = 1800
        health['stages']['firstPages']['lastSuccessfulResponseAtUtc'] = (
            '2026-11-19T08:39:00+00:00')
        stage_status = deepcopy(self.stage_status)
        stage_status['activeFirstPageRunId'] = 'firstpage-20261119-auto-0004'
        first_page_status = deepcopy(self.first_page_status)
        first_page_status['startedAtUtc'] = '2026-11-19T08:20:00+00:00'
        report = self.check(health=health, stage_status=stage_status,
                            first_page_status=first_page_status)
        self.assertEqual((report['code'], report['exitCode']),
                         ('first_pages_collecting', 0))
        self.assertEqual(report['noProgressSeconds'], 60)

    def test_first_page_status_must_match_active_run(self):
        stage_status = deepcopy(self.stage_status)
        stage_status['activeFirstPageRunId'] = 'firstpage-20261119-auto-0004'
        first_page_status = deepcopy(self.first_page_status)
        first_page_status['runId'] = 'firstpage-20261119-auto-0003'
        report = self.check(stage_status=stage_status,
                            first_page_status=first_page_status)
        self.assertEqual((report['code'], report['exitCode']),
                         ('first_page_status_mismatch', 1))

    def test_local_first_page_status_reads_active_run_not_latest_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'batch-runs').mkdir()
            child_dir = root / 'national-area-first-pages-20261119/batch-runs'
            child_dir.mkdir(parents=True)
            stage = deepcopy(self.stage_status)
            stage['activeFirstPageRunId'] = 'firstpage-20261119-auto-0004'
            (root / 'batch-runs/stage-handoff.status.json').write_text(
                json.dumps(stage), encoding='utf-8')
            for suffix in ('0004', '0005'):
                (child_dir / f'firstpage-20261119-auto-{suffix}.status.json').write_text(
                    json.dumps({'phase': 'running',
                                'runId': f'firstpage-20261119-auto-{suffix}',
                                'startedAtUtc': '2026-11-19T08:39:00+00:00'}),
                    encoding='utf-8')
            with patch.dict(self.module['HEALTH'],
                            {'snapshot': lambda _root, now: deepcopy(self.health)}):
                observed = self.module['_local_observation'](root, NOW)
                self.assertEqual(observed['child']['runId'],
                                 'firstpage-20261119-auto-0004')
                stage['activeFirstPageRunId'] = 'firstpage-20261119-auto-0006'
                (root / 'batch-runs/stage-handoff.status.json').write_text(
                    json.dumps(stage), encoding='utf-8')
                self.assertIsNone(self.module['_local_observation'](root, NOW)['child'])

    def test_missing_first_page_status_waits_for_verified_recent_child_only(self):
        stage = deepcopy(self.stage_status)
        stage['activeFirstPageRunId'] = 'firstpage-20261119-auto-0005'
        processes = deepcopy(self.processes[:2])
        processes[1]['commandLine'] += ' --batch-prefix firstpage-20261119-auto'
        processes[1]['createdAtUtc'] = '2026-11-19T08:39:30+00:00'
        report = self.check(stage_status=stage, first_page_status=None,
                            processes=processes)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('waiting', 'first_page_status_starting', 0))
        self.assertEqual(report['noProgressSeconds'], 30)
        self.assertIsNone(report['lastSuccessfulResponseAtUtc'])

    def test_missing_first_page_status_stale_or_unverified_child_alerts(self):
        stage = deepcopy(self.stage_status)
        stage['activeFirstPageRunId'] = 'firstpage-20261119-auto-0005'
        for created, suffix in (
                ('2026-11-19T08:37:00+00:00', ' --batch-prefix firstpage-20261119-auto'),
                ('2026-11-19T08:39:30+00:00', ''),
                (None, ' --batch-prefix firstpage-20261119-auto')):
            with self.subTest(created=created, suffix=suffix):
                processes = deepcopy(self.processes[:2])
                processes[1]['commandLine'] += suffix
                if created is not None:
                    processes[1]['createdAtUtc'] = created
                report = self.check(stage_status=stage, first_page_status=None,
                                    processes=processes)
                self.assertEqual((report['code'], report['exitCode']),
                                 ('first_page_status_mismatch', 1))

    def test_probe_assesses_new_child_after_snapshot_time(self):
        stage = deepcopy(self.stage_status)
        stage['activeFirstPageRunId'] = 'firstpage-20261119-auto-0005'
        processes = deepcopy(self.processes[:2])
        processes[1]['commandLine'] += ' --batch-prefix firstpage-20261119-auto'
        processes[1]['createdAtUtc'] = '2026-11-19T08:40:01+00:00'
        observation = {'health': self.health, 'stage': stage, 'child': None,
                       'observed': {'phase': 'waiting'}}
        windows = {'tasks': self.tasks, 'processes': processes}
        times = [NOW, NOW + timedelta(seconds=2)]

        class Clock:
            fromisoformat = staticmethod(datetime.fromisoformat)

            @staticmethod
            def now(_timezone):
                return times.pop(0)

        output = io.StringIO()
        with patch.dict(self.module['main'].__globals__, {
                'datetime': Clock,
                '_local_observation': lambda _root, _now: deepcopy(observation),
                '_windows_observation': lambda: deepcopy(windows)}):
            with redirect_stdout(output):
                exit_code = self.module['main']([])
        self.assertEqual(exit_code, 0)
        self.assertEqual(json.loads(output.getvalue())['code'],
                         'first_page_status_starting')

    def test_observed_handoff_waits_without_its_own_process(self):
        health = deepcopy(self.health)
        health['stages']['firstPages']['state'] = 'reported_complete'
        health['stages']['probe'] = {'state': 'waiting', 'code': 'waiting', 'reportedCounts': {}}
        health['currentStage'] = 'probe'
        tasks = deepcopy(self.tasks)
        tasks['stage']['state'] = 'Ready'
        tasks['stage']['lastTaskResult'] = 0
        report = self.check(health=health, tasks=tasks, processes=[],
                            stage_status={'phase': 'finished', 'firstPageExitCode': 0},
                            first_page_status={'phase': 'finished'},
                            observed_status={'phase': 'waiting', 'stage': 'level3-probe'})
        self.assertEqual((report['state'], report['exitCode']), ('waiting', 0))

    def test_changed_progress_between_reads_is_not_certified(self):
        later = deepcopy(self.health)
        later['stages']['firstPages']['reportedCounts']['completedAreaCount'] += 1
        self.assertFalse(self.module['stable_observation'](
            self.health, later, self.stage_status, self.stage_status,
            self.first_page_status, self.first_page_status))

    def test_unrelated_python_process_does_not_destabilize_runtime_probe(self):
        extra = {'pid': 999, 'ppid': 1, 'name': 'python.exe',
                 'commandLine': 'python.exe unrelated.py --secret private-value'}
        selected = self.module['runtime_processes']([extra] + self.processes)
        self.assertEqual([item['pid'] for item in selected], [100, 101, 102])
        self.assertNotIn('private-value', str(selected))

    def v2_case(self):
        health = deepcopy(self.health)
        health['stages']['firstPages']['state'] = 'blocked'  # Old V1 evidence remains frozen.
        tasks = deepcopy(self.tasks)
        tasks['stage']['state'] = 'Disabled'
        tasks['observed']['state'] = 'Disabled'
        tasks['v2'] = {'state': 'Ready', 'execute': 'C:/Python/python.exe',
                       'arguments': f'"{PROJECT}/scripts/run-mca-interleave-v2.py" --once',
                       'workingDirectory': str(PROJECT), 'lastTaskResult': 0}
        status = {'kind': 'mca-reviewed-interleave-v2', 'phase': 'waiting',
                  'stage': 'first-page-controller', 'completedCycles': 1,
                  'checkpointName': 'cycle-0001.json', 'checkpointSha256': 'a' * 64,
                  'publishable': False}
        return dict(health=health, tasks=tasks, processes=[],
                    stage_status={'phase': 'blocked'}, first_page_status={'phase': 'finished'},
                    observed_status={'phase': 'waiting'}, v2_status=status,
                    v2_child_status=None, root=PROJECT)

    def test_v2_waiting_is_not_old_stage_blocked(self):
        case = self.v2_case()
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: True}):
            report = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('waiting', 'v2_scheduler_waiting', 0))
        self.assertEqual(report['counts']['completedAreaCount'], 58)

    def test_v2_running_first_page_requires_parent_child_chain(self):
        case = self.v2_case()
        case['tasks']['v2']['state'] = 'Running'
        case['v2_status'].update(phase='running', activeFirstPageRunId='firstpage-20261119-auto-0011',
                                 startedAtUtc='2026-11-19T08:38:00+00:00')
        case['v2_child_status'] = {'phase': 'running', 'runId': 'firstpage-20261119-auto-0011',
                                   'startedAtUtc': '2026-11-19T08:38:00+00:00'}
        case['processes'] = [
            {'pid': 201, 'ppid': 1, 'name': 'python.exe',
             'commandLine': f'python.exe {PROJECT}/scripts/run-mca-interleave-v2.py --once'},
            {'pid': 202, 'ppid': 201, 'name': 'python.exe',
             'commandLine': f'python.exe {PROJECT}/scripts/collect-mca-area-first-pages.py --run-id firstpage-20261119-auto-0011'},
        ]
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: True}):
            report = self.check(**case)
            case['processes'][1]['ppid'] = 999
            broken = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'v2_first_pages_collecting', 0))
        self.assertEqual((broken['code'], broken['exitCode']), ('v2_child_process_missing', 1))

    def test_v2_quoted_absolute_command_is_recognized(self):
        command = f'python.exe "{PROJECT}/scripts/run-mca-interleave-v2.py" --once'
        processes = [{'pid': 201, 'ppid': 1, 'name': 'python.exe',
                      'commandLine': command}]
        self.assertEqual([item['pid'] for item in self.module['runtime_processes'](processes)],
                         [201])

    def test_v2_running_detail_uses_current_detail_response(self):
        case = self.v2_case()
        case['tasks']['v2']['state'] = 'Running'
        case['v2_status'].update(phase='running', stage='incremental-detail-controller',
                                 activeDetailRunId='inc-20261119-0005',
                                 startedAtUtc='2026-11-19T08:20:00+00:00')
        case['v2_child_status'] = {'phase': 'running', 'runId': 'inc-20261119-0005',
                                   'startedAtUtc': '2026-11-19T08:20:00+00:00'}
        case['health']['incrementalDetail'] = {
            'status': case['v2_child_status'],
            'lastVerifiedResponseAtUtc': '2026-11-19T08:38:00+00:00',
        }
        case['processes'] = [
            {'pid': 201, 'ppid': 1, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/run-mca-interleave-v2.py" --once'},
            {'pid': 203, 'ppid': 201, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/collect-mca-incremental-details.py" --run-id inc-20261119-0005'},
        ]
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: True}):
            report = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'v2_incremental_details_collecting', 0))
        self.assertEqual(report['noProgressSeconds'], 120)
        self.assertEqual(report['currentStage'], 'incrementalDetails')

    def test_v2_rechecks_budget_after_snapshot_scan_with_fresh_clock(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'batch-runs').mkdir()
            (root / 'batch-runs/interleave-v2.status.json').write_text(
                json.dumps({'kind': 'mca-reviewed-interleave-v2', 'phase': 'waiting'}),
                encoding='utf-8')
            health = deepcopy(self.health)
            health['hourlyBudget']['state'] = 'invalid'
            fresh_budget = {'state': 'available', 'used': 22, 'remaining': 38}
            with patch.dict(self.module['HEALTH'], {
                    'snapshot': lambda _root, now: health,
                    'shared_limits': lambda _root, _now: (
                        {'state': 'expired'}, fresh_budget)}):
                observed = self.module['_local_observation'](root, NOW)
            self.assertEqual(observed['health']['hourlyBudget'], fresh_budget)
            self.assertEqual(observed['health']['cooldown']['state'], 'expired')

    def test_v2_recheck_does_not_hide_persistently_invalid_budget(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'batch-runs').mkdir()
            (root / 'batch-runs/interleave-v2.status.json').write_text(
                json.dumps({'kind': 'mca-reviewed-interleave-v2', 'phase': 'waiting'}),
                encoding='utf-8')
            health = deepcopy(self.health)
            health['hourlyBudget']['state'] = 'invalid'
            with patch.dict(self.module['HEALTH'], {
                    'snapshot': lambda _root, now: health,
                    'shared_limits': lambda _root, _now: (
                        {'state': 'expired'}, {'state': 'invalid'})}):
                observed = self.module['_local_observation'](root, NOW)
            self.assertEqual(observed['health']['hourlyBudget']['state'], 'invalid')

    def test_v2_blocked_and_bad_proof_are_visible(self):
        case = self.v2_case()
        case['v2_status'].update(phase='blocked', stage='incremental-detail-controller',
                                 error='RemoteDisconnected')
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: True}):
            blocked = self.check(**case)
        case['v2_status']['phase'] = 'waiting'
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: False}):
            invalid = self.check(**case)
        self.assertEqual((blocked['code'], blocked['exitCode']), ('v2_stage_blocked', 1))
        self.assertEqual(blocked['currentStage'], 'incrementalDetails')
        self.assertEqual((invalid['code'], invalid['exitCode']), ('v2_provenance_invalid', 1))

    def test_v2_task_must_match_exact_action_and_old_stage_disabled(self):
        case = self.v2_case()
        with patch.dict(self.module['assess_runtime'].__globals__,
                        {'_verify_v2_provenance': lambda *_args: True}):
            case['tasks']['v2']['arguments'] += ' --extra'
            bad_action = self.check(**case)
            case['tasks']['v2']['arguments'] = (
                f'"{PROJECT}/scripts/run-mca-interleave-v2.py" --once')
            case['tasks']['stage']['state'] = 'Ready'
            old_enabled = self.check(**case)
        self.assertEqual(bad_action['code'], 'v2_task_action_mismatch')
        self.assertEqual(old_enabled['code'], 'v2_old_task_enabled')

    def v3_case(self):
        case = self.v2_case()
        case['tasks']['v2']['state'] = 'Disabled'
        case['tasks']['v3'] = {
            'state': 'Ready', 'execute': 'C:/Python/python.exe',
            'arguments': f'"{PROJECT}/scripts/run-mca-interleave-v3.py" --once',
            'workingDirectory': str(PROJECT), 'lastTaskResult': 0,
        }
        case['v2_status']['phase'] = 'blocked'
        case['v3_status'] = {
            'kind': 'mca-reviewed-interleave-v3', 'phase': 'waiting',
            'stage': 'incremental-detail-controller', 'completedCycles': 0,
            'checkpointName': None, 'checkpointSha256': None,
            'publishable': False,
        }
        case['v3_child_status'] = None
        return case

    def test_v3_waiting_takes_precedence_over_blocked_v2(self):
        case = self.v3_case()
        assess = self.module['assess_runtime']
        self.assertIn('v3_status', inspect.signature(assess).parameters)
        with patch.dict(assess.__globals__,
                        {'_verify_v3_provenance': lambda *_args: True}):
            report = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('waiting', 'v3_scheduler_waiting', 0))
        self.assertEqual(report['currentStage'], 'incrementalDetails')

    def test_v3_blocked_and_disabled_task_are_visible(self):
        case = self.v3_case()
        assess = self.module['assess_runtime']
        self.assertIn('v3_status', inspect.signature(assess).parameters)
        with patch.dict(assess.__globals__,
                        {'_verify_v3_provenance': lambda *_args: True}):
            case['v3_status']['phase'] = 'blocked'
            blocked = self.check(**case)
            case['v3_status']['phase'] = 'waiting'
            case['tasks']['v3']['state'] = 'Disabled'
            disabled = self.check(**case)
        self.assertEqual(blocked['code'], 'v3_stage_blocked')
        self.assertEqual(disabled['code'], 'v3_task_not_enabled')

    def test_v3_running_detail_requires_new_child_and_parent(self):
        case = self.v3_case()
        case['tasks']['v3']['state'] = 'Running'
        case['v3_status'].update(
            phase='running', activeDetailRunId='inc-20261119-0006',
            startedAtUtc='2026-11-19T08:20:00+00:00')
        case['v3_child_status'] = {
            'phase': 'running', 'runId': 'inc-20261119-0006',
            'startedAtUtc': '2026-11-19T08:20:00+00:00',
        }
        case['health']['incrementalDetail'] = {
            'status': case['v3_child_status'],
            'lastVerifiedResponseAtUtc': '2026-11-19T08:38:00+00:00',
        }
        case['processes'] = [
            {'pid': 301, 'ppid': 1, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/run-mca-interleave-v3.py" --once'},
            {'pid': 302, 'ppid': 301, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/collect-mca-incremental-details-v3.py" --run-id inc-20261119-0006'},
        ]
        assess = self.module['assess_runtime']
        self.assertIn('v3_status', inspect.signature(assess).parameters)
        with patch.dict(assess.__globals__,
                        {'_verify_v3_provenance': lambda *_args: True}):
            good = self.check(**case)
            case['processes'][1]['ppid'] = 999
            broken = self.check(**case)
        self.assertEqual((good['state'], good['code'], good['exitCode']),
                         ('healthy', 'v3_incremental_details_collecting', 0))
        self.assertEqual(broken['code'], 'v3_child_process_missing')

    def test_v3_local_observation_reads_its_active_detail_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            stage_dir = root / 'batch-runs'
            stage_dir.mkdir()
            (stage_dir / 'interleave-v2.status.json').write_text(
                json.dumps({'phase': 'blocked'}), encoding='utf-8')
            (stage_dir / 'interleave-v3.status.json').write_text(
                json.dumps({'phase': 'running',
                            'stage': 'incremental-detail-controller',
                            'activeDetailRunId': 'inc-20261119-0006'}),
                encoding='utf-8')
            detail_dir = (root / 'national-incremental-details-20261119'
                          / 'batch-runs')
            detail_dir.mkdir(parents=True)
            detail_dir.joinpath('inc-20261119-0006.status.json').write_text(
                json.dumps({'phase': 'running', 'runId': 'inc-20261119-0006',
                            'startedAtUtc': '2026-11-19T08:20:00+00:00'}),
                encoding='utf-8')
            with patch.dict(self.module['HEALTH'],
                            {'snapshot': lambda _root, now: deepcopy(self.health)}):
                observed = self.module['_local_observation'](root, NOW)
            self.assertEqual(observed['v3Child']['runId'], 'inc-20261119-0006')
            self.assertEqual(observed['v2']['phase'], 'blocked')

    def test_v3_process_filter_includes_new_controller_and_child(self):
        case = self.v3_case()
        case['processes'] = [
            {'pid': 301, 'ppid': 1, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/run-mca-interleave-v3.py" --once'},
            {'pid': 302, 'ppid': 301, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/collect-mca-incremental-details-v3.py" --run-id inc-20261119-0006'},
        ]
        self.assertEqual([row['pid'] for row in self.module['runtime_processes'](
            case['processes'])], [301, 302])

    def test_v3_running_first_page_uses_guarded_child(self):
        case = self.v3_case()
        case['tasks']['v3']['state'] = 'Running'
        case['v3_status'].update(
            phase='running', stage='first-page-controller',
            activeFirstPageRunId='firstpage-20261119-auto-0012',
            startedAtUtc='2026-11-19T08:20:00+00:00')
        case['v3_child_status'] = {
            'phase': 'running', 'runId': 'firstpage-20261119-auto-0012',
            'startedAtUtc': '2026-11-19T08:20:00+00:00',
        }
        case['processes'] = [
            {'pid': 301, 'ppid': 1, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/run-mca-interleave-v3.py" --once'},
            {'pid': 302, 'ppid': 301, 'name': 'python.exe',
             'commandLine': f'python.exe "{PROJECT}/scripts/collect-mca-area-first-pages-v3.py" --run-id firstpage-20261119-auto-0012'},
        ]
        assess = self.module['assess_runtime']
        with patch.dict(assess.__globals__,
                        {'_verify_v3_provenance': lambda *_args: True}):
            report = self.check(**case)
        self.assertEqual((report['state'], report['code'], report['exitCode']),
                         ('healthy', 'v3_first_pages_collecting', 0))


if __name__ == '__main__':
    unittest.main()
