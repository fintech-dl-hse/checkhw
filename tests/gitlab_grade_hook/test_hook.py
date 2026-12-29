"""GitLab grade hook: parsing, the GitLab round-trip and what lands in the log.

    python3 -m unittest tests.gitlab_grade_hook.test_hook -v
"""

import json
import os
import sys
import unittest
from pathlib import Path

FUNC = Path(__file__).resolve().parents[2] / 'terraform' / 'functions'
sys.path.insert(0, str(FUNC / 'telegram_notify'))   # notify.py едет в этом zip
sys.path.insert(0, str(FUNC / 'gitlab_grade_hook'))
os.environ['GITLAB_HOOK_LOCAL'] = '1'

import index  # noqa: E402


class FakeGitLab:
    def __init__(self, job, trace):
        self.job_data, self.trace_text, self.calls = job, trace, []

    def job(self, project_path, job_id):
        self.calls.append(('job', project_path, job_id))
        return self.job_data

    def trace(self, project_path, job_id):
        self.calls.append(('trace', project_path, job_id))
        return self.trace_text


def call(payload):
    return index.handler({'httpMethod': 'POST', 'path': '/', 'headers': {}, 'isBase64Encoded': False,
                          'body': json.dumps(payload)})


class Parsing(unittest.TestCase):
    def test_project_path(self):
        self.assertEqual(index.parse_path('dl-ftiad/2027/ivanov/hw-mlp'), ('2027', 'ivanov', 'mlp'))
        with self.assertRaises(index.HookError):
            index.parse_path('dl-ftiad/hw/hw-mlp')
        with self.assertRaises(index.HookError):
            index.parse_path('')

    def test_grade_line(self):
        self.assertEqual(index.parse_grade('Итого: 3/4 тестов\nGRADE 85/100\n'), (85.0, 100.0))
        self.assertEqual(index.parse_grade('GRADE 85/100\nGRADE 90/100\n'), (90.0, 100.0))
        self.assertEqual(index.parse_grade('ничего нет'), (None, None))
        self.assertEqual(index.parse_grade('GRADE 85 / 100'), (85.0, 100.0))
        self.assertEqual(index.parse_grade('\x1b[32;1m01O GRADE 85/100\x1b[0;m\n01O done'), (85.0, 100.0))


class Flow(unittest.TestCase):
    def setUp(self):
        index.STATE.clear()
        index._init()   # memory log + memory notifier
        self.poll = (index.JOB_POLLS, index.JOB_POLL_SECONDS)
        index.JOB_POLL_SECONDS = 0   # ожидание финального статуса джоба в тестах не ждём
        self.job = {'status': 'success', 'finished_at': '2027-01-20T10:00:00.000Z', 'pipeline': {'id': 7},
                    'commit': {'id': 'abc'}}

    def tearDown(self):
        index.JOB_POLLS, index.JOB_POLL_SECONDS = self.poll

    def test_success_is_stored(self):
        index.set_gitlab(FakeGitLab(self.job, 'GRADE 80/100\n'))
        res = call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': 42,
                    'CI_PIPELINE_ID': 7, 'CI_COMMIT_SHA': 'abc', 'CI_JOB_STATUS': 'success'})
        self.assertEqual(res['statusCode'], 200)
        row = index.STATE['log'].rows[('mlp', 'ivanov', '42')]
        self.assertEqual((row['score'], row['max_score'], row['job_status']), (80.0, 100.0, 'success'))
        self.assertEqual(row['completed_at'], '2027-01-20T10:00:00.000Z')
        self.assertEqual(index.STATE['notifier'].sent, [('ivanov', 'Автогрейдер, домашка mlp: 80/100 — это ваш лучший результат на сейчас.')])

    def test_failed_job_without_grade(self):
        self.job['status'] = 'failed'
        index.set_gitlab(FakeGitLab(self.job, 'Traceback ...\n'))
        res = call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '43'})
        self.assertEqual(res['statusCode'], 200)
        row = index.STATE['log'].rows[('mlp', 'ivanov', '43')]
        self.assertIsNone(row['score'])
        self.assertEqual(row['job_status'], 'failed')

    def test_only_new_best_is_notified(self):
        index.set_gitlab(FakeGitLab(self.job, 'GRADE 60/100\n'))
        call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '50'})
        self.assertEqual(len(index.STATE['notifier'].sent), 1)   # first graded run is the best one
        index.set_gitlab(FakeGitLab(self.job, 'GRADE 50/100\n'))
        call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '51'})
        self.assertEqual(len(index.STATE['notifier'].sent), 1)   # worse: silent
        index.set_gitlab(FakeGitLab(self.job, 'GRADE 90/100\n'))
        call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '52'})
        self.assertEqual(len(index.STATE['notifier'].sent), 2)
        self.assertEqual(index.STATE['log'].best('mlp', 'ivanov'), 0.9)

    def test_hook_called_from_own_after_script(self):
        # Хук зовёт after_script самого джоба: джоб ещё running, статус фазы script — в CI_JOB_STATUS.
        self.job['status'] = 'running'
        self.job.pop('finished_at')
        index.set_gitlab(FakeGitLab(self.job, '01O GRADE 70/100\n'))
        res = call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '44', 'CI_JOB_STATUS': 'success'})
        self.assertEqual(res['statusCode'], 200)
        row = index.STATE['log'].rows[('mlp', 'ivanov', '44')]
        self.assertEqual((row['score'], row['job_status']), (70.0, 'success'))
        self.assertTrue(row['completed_at'])

    def test_running_job_grade_arrives_after_job_ends(self):
        # Хук из after_script: джоб ещё running, GitLab отдаёт лог без последней секции.
        # Функция ждёт финального статуса и только тогда читает GRADE.
        index.STATE.clear()
        index._init()
        self.job['status'] = 'running'
        self.job.pop('finished_at')

        class Late(FakeGitLab):
            def job(self, project_path, job_id):
                self.calls.append(('job', project_path, job_id))
                if len([c for c in self.calls if c[0] == 'job']) < 3:
                    return {'status': 'running'}
                return {'status': 'success', 'finished_at': '2027-01-20T10:00:30.000Z'}

            def trace(self, project_path, job_id):
                self.calls.append(('trace', project_path, job_id))
                return '01O GRADE 70/100\n'

        index.set_gitlab(Late(self.job, ''))
        res = call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '47', 'CI_JOB_STATUS': 'success'})
        self.assertEqual(res['statusCode'], 200)
        row = index.STATE['log'].rows[('mlp', 'ivanov', '47')]
        self.assertEqual((row['score'], row['job_status'], row['completed_at']), (70.0, 'success', '2027-01-20T10:00:30.000Z'))

    def test_job_never_ends_falls_back_to_script_status(self):
        index.STATE.clear()
        index._init()
        self.job['status'] = 'running'
        self.job.pop('finished_at')

        class Never(FakeGitLab):
            def job(self, project_path, job_id):
                return {'status': 'running'}

        index.set_gitlab(Never(self.job, 'GRADE 70/100\n'))
        index.JOB_POLLS = 2
        res = call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '48', 'CI_JOB_STATUS': 'failed'})
        self.assertEqual(res['statusCode'], 200)
        row = index.STATE['log'].rows[('mlp', 'ivanov', '48')]
        self.assertEqual((row['score'], row['job_status']), (70.0, 'failed'))

    def test_running_job_without_script_status_is_refused(self):
        self.job['status'] = 'running'
        self.job.pop('finished_at')
        index.set_gitlab(FakeGitLab(self.job, ''))
        self.assertEqual(call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '45'})['statusCode'], 400)
        self.assertEqual(index.STATE['log'].rows, {})

    def test_canceled_job_is_refused(self):
        self.job['status'] = 'canceled'
        index.set_gitlab(FakeGitLab(self.job, ''))
        self.assertEqual(call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp', 'CI_JOB_ID': '46'})['statusCode'], 400)

    def test_bad_requests(self):
        index.set_gitlab(FakeGitLab(self.job, ''))
        self.assertEqual(call({'CI_PROJECT_PATH': 'dl-ftiad/2027/ivanov/hw-mlp'})['statusCode'], 400)
        self.assertEqual(call({'CI_JOB_ID': '1'})['statusCode'], 400)
        self.assertEqual(call({'CI_PROJECT_PATH': 'dl-ftiad/hw/hw-mlp', 'CI_JOB_ID': '1'})['statusCode'], 400)
        self.assertEqual(index.handler({'body': 'not json'})['statusCode'], 400)


class RunsFromTable(unittest.TestCase):
    """defence.autograder.YdbRuns on a fake query pool."""

    def test_rows_become_runs(self):
        sys.path.insert(0, str(FUNC / 'defence'))
        import autograder
        from datetime import datetime, timezone

        class Col:
            def __init__(self, **kw):
                self.__dict__.update(kw)

        class Pool:
            def execute_with_retries(self, sql, params):
                self.sql, self.params = sql, params
                rows = [Col(nick='a', score=80.0, max_score=100.0, completed_at='2027-01-20T10:00:00Z', job_status='success'),
                        Col(nick='a', score=None, max_score=None, completed_at='2027-01-21T10:00:00Z', job_status='failed'),
                        Col(nick='b', score=90.0, max_score=100.0, completed_at='2027-01-26T10:00:00Z', job_status='success')]
                return [Col(rows=rows)]

        pool = Pool()
        table = autograder.YdbRuns(pool).table('mlp', datetime(2027, 1, 25, tzinfo=timezone.utc), 100)
        self.assertEqual(pool.params, {'$hw': 'mlp'})
        self.assertEqual(table['a'], {'admission': 8.0, 'best': 8.0, 'runs': 2})   # failed job counts as a run
        self.assertEqual(table['b'], {'admission': None, 'best': 9.0, 'runs': 1})  # late only


if __name__ == '__main__':
    unittest.main()
