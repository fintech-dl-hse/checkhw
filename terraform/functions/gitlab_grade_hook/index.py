"""GitLab autograder hook receiver (Yandex Cloud Function, HTTP).

`gitlab_classroom/hook.py` runs in the student's pipeline `after_script` and
posts job identifiers here; the function asks GitLab for the job itself, finds
the `GRADE X/Y` line in its log and stores the run in YDB:

    gitlab_grade_events (hw, nick, job_id) — one row per grading job
        project_path, pipeline_id, commit_sha, job_status,
        score, max_score (NULL when the job produced no grade),
        completed_at (ISO, UTC), logged_at

The same URL is the job webhook of the group `dl-ftiad/2027` (object_kind = job): that
call arrives after the job is over and is what normally stores the grade.
The request proves nothing by itself, so no secret is needed on the way in;
the GitLab token (`GITLAB_TOKEN`) is only used to read the job back.
Locally (`GITLAB_HOOK_LOCAL=1`) the rows stay in memory and GitLab is whatever
`set_gitlab()` installed — tests use a fake.
"""

import json
import os
import re
import threading
from datetime import datetime, timezone

import requests

from notify import grade_text, make_notifier

STATE = {}

# Не привязано к началу строки: API trace ставит перед текстом секционный префикс вида «01O ».
GRADE_RE = re.compile(r'\bGRADE\s+(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)')
PATH_RE = re.compile(r'^(?:.*/)?(\d{4})/([^/]+)/hw-([^/]+)$')

SCHEMA = '''
CREATE TABLE IF NOT EXISTS gitlab_grade_events (
    hw Utf8,
    nick Utf8,
    job_id Utf8,
    project_path Utf8,
    pipeline_id Utf8,
    commit_sha Utf8,
    job_status Utf8,
    score Double,
    max_score Double,
    completed_at Utf8,
    logged_at Datetime,
    PRIMARY KEY (hw, nick, job_id)
);
'''


class HookError(Exception):
    """The request is malformed; reported as 400."""


def parse_path(project_path):
    """`dl-ftiad/2027/<nick>/hw-<name>` -> (year, nick, hw name)."""
    m = PATH_RE.match(project_path or '')
    if not m:
        raise HookError(f'не студенческий проект: {project_path!r}')
    return m.group(1), m.group(2), m.group(3)


def parse_grade(trace):
    """Last `GRADE X/Y` in the job log -> (score, max) or (None, None)."""
    found = GRADE_RE.findall(trace or '')
    if not found:
        return None, None
    return float(found[-1][0]), float(found[-1][1])


class GitLab:
    """The two calls the hook needs: job metadata and its log."""

    def __init__(self, base_url, token, timeout=30):
        self.api = base_url.rstrip('/') + '/api/v4'
        self.session = requests.Session()
        self.session.headers['PRIVATE-TOKEN'] = token

    def job(self, project_path, job_id):
        r = self.session.get(f'{self.api}/projects/{requests.utils.quote(project_path, safe="")}/jobs/{job_id}',
                             timeout=30)
        r.raise_for_status()
        return r.json()

    def trace(self, project_path, job_id):
        r = self.session.get(
            f'{self.api}/projects/{requests.utils.quote(project_path, safe="")}/jobs/{job_id}/trace',
            timeout=60)
        r.raise_for_status()
        return r.text


class MemoryLog:
    def __init__(self):
        self._lock = threading.Lock()
        self.rows = {}

    def write(self, row):
        with self._lock:
            self.rows[(row['hw'], row['nick'], row['job_id'])] = row

    def best(self, hw, nick):
        """Доля от максимума лучшего прогона студента (0..1) или None, если прогонов с оценкой нет."""
        scores = [r['score'] / r['max_score'] for r in self.rows.values()
                  if (r['hw'], r['nick']) == (hw, nick) and r['score'] is not None]
        return max(scores) if scores else None


class YdbLog:
    def __init__(self, pool):
        self.pool = pool

    def best(self, hw, nick):
        result = self.pool.execute_with_retries('''
            DECLARE $hw as UTF8;
            DECLARE $nick as UTF8;
            SELECT score, max_score FROM gitlab_grade_events WHERE hw = $hw AND nick = $nick;
        ''', {'$hw': hw, '$nick': nick})
        scores = [r.score / r.max_score for r in result[0].rows if r.score is not None]
        return max(scores) if scores else None

    def write(self, row):
        import ydb  # лениво: тесты идут без драйвера

        def opt_double(value):
            # Optional<Double> драйверу нужна явная пара (значение, тип): и для None, и для числа
            return (value, ydb.OptionalType(ydb.PrimitiveType.Double))

        self.pool.execute_with_retries('''
            DECLARE $hw as UTF8;
            DECLARE $nick as UTF8;
            DECLARE $job_id as UTF8;
            DECLARE $project_path as UTF8;
            DECLARE $pipeline_id as UTF8;
            DECLARE $commit_sha as UTF8;
            DECLARE $job_status as UTF8;
            DECLARE $score as Optional<Double>;
            DECLARE $max_score as Optional<Double>;
            DECLARE $completed_at as Utf8;

            UPSERT INTO gitlab_grade_events (hw, nick, job_id, project_path, pipeline_id, commit_sha, job_status,
                                             score, max_score, completed_at, logged_at)
            VALUES ($hw, $nick, $job_id, $project_path, $pipeline_id, $commit_sha, $job_status,
                    $score, $max_score, $completed_at, CurrentUtcDatetime());
        ''', {'$hw': row['hw'], '$nick': row['nick'], '$job_id': row['job_id'], '$project_path': row['project_path'],
              '$pipeline_id': row['pipeline_id'], '$commit_sha': row['commit_sha'], '$job_status': row['job_status'],
              '$score': opt_double(row['score']), '$max_score': opt_double(row['max_score']),
              '$completed_at': row['completed_at']})


def make_log():
    if os.getenv('GITLAB_HOOK_LOCAL') == '1':
        return MemoryLog()
    import ydb
    import ydb.iam

    driver = ydb.Driver(endpoint=os.getenv('YDB_ENDPOINT'), database=os.getenv('YDB_DATABASE'),
                        credentials=ydb.iam.MetadataUrlCredentials())
    driver.wait(fail_fast=True, timeout=5)
    pool = ydb.QuerySessionPool(driver)
    for statement in filter(None, SCHEMA.split(';')):
        pool.execute_with_retries(statement)
    return YdbLog(pool)


def _init():
    if 'log' not in STATE:
        STATE['log'] = make_log()
        STATE['notifier'] = make_notifier('GITLAB_HOOK_LOCAL', pool=getattr(STATE['log'], 'pool', None))
        STATE['gitlab'] = STATE.get('gitlab') or GitLab(os.getenv('GITLAB_URL', 'https://git.cs.hse.ru'),
                                                        os.getenv('GITLAB_TOKEN', ''))
    return STATE


def set_gitlab(gitlab):
    """Tests and local runs: a stand-in for GitLab."""
    STATE['gitlab'] = gitlab


class Deferred(Exception):
    """The job is still alive and its log has no GRADE line yet: the job webhook will finish it."""


def collect(payload, gitlab):
    """The hook's payload -> the row to store.

    Two callers. `hook.py` from the job's own after_script (CI_PROJECT_PATH, CI_JOB_ID, …): the
    job is still running and GitLab serves the log of a running job without its last section, so
    GRADE is usually not there yet — then Deferred. The group job webhook (object_kind = job)
    arrives when the job is over: final status, complete log. The hook can not wait for the job:
    the job is waiting for the hook.
    """
    webhook = payload.get('object_kind') == 'job'
    project_path = (payload.get('project') or {}).get('path_with_namespace') if webhook else payload.get('CI_PROJECT_PATH')
    job_id = payload.get('id') if webhook else payload.get('CI_JOB_ID')
    for key, value in (('project', project_path), ('job id', job_id)):
        if not value:
            raise HookError(f'нет {key}')
    _, nick, hw = parse_path(project_path)
    job_id = str(job_id)
    job = gitlab.job(project_path, job_id)
    status, finished = job.get('status') or '', job.get('finished_at')
    if status == 'running':
        status, finished = (payload.get('CI_JOB_STATUS') or '').strip(), None
    score, maximum = parse_grade(gitlab.trace(project_path, job_id))
    if status not in ('success', 'failed'):
        raise HookError(f'джоб в статусе {status!r}, оценки нет')
    if score is None and not webhook and not job.get('finished_at'):
        raise Deferred
    pipeline_id = payload.get('CI_PIPELINE_ID') or payload.get('pipeline_id') or job.get('pipeline', {}).get('id') or ''
    commit_sha = payload.get('CI_COMMIT_SHA') or payload.get('sha') or job.get('commit', {}).get('id') or ''
    return {
        'hw': hw, 'nick': nick, 'job_id': job_id,
        'project_path': project_path,
        'pipeline_id': str(pipeline_id), 'commit_sha': commit_sha,
        'job_status': status,
        'score': score, 'max_score': maximum,
        'completed_at': finished or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }


def handler(event, context=None):
    state = _init()
    try:
        payload = json.loads(event.get('body') or '{}')
    except ValueError:
        payload = {}
    try:
        row = collect(payload, state['gitlab'])
    except Deferred:
        return {'statusCode': 200, 'headers': {'Content-Type': 'application/json; charset=utf-8'},
                'body': json.dumps({'deferred': True})}
    except HookError as e:
        return {'statusCode': 400, 'headers': {'Content-Type': 'text/plain; charset=utf-8'}, 'body': str(e)}
    except requests.RequestException as e:
        # GitLab is down: 5xx tells hook.py to retry on its side.
        return {'statusCode': 502, 'headers': {'Content-Type': 'text/plain; charset=utf-8'},
                'body': f'GitLab: {e.__class__.__name__}'}
    # Студенту — только когда результат стал лучшим: не слушать каждый прогон.
    if row['score'] is not None:
        share = row['score'] / row['max_score']
        before = state['log'].best(row['hw'], row['nick'])
        state['log'].write(row)
        if before is None or share > before:
            state['notifier'].enqueue(row['nick'], grade_text(row['hw'], row['score'], row['max_score']))
    else:
        state['log'].write(row)
    return {'statusCode': 200, 'headers': {'Content-Type': 'application/json; charset=utf-8'},
            'body': json.dumps({'hw': row['hw'], 'nick': row['nick'], 'score': row['score'],
                                'max_score': row['max_score'], 'job_status': row['job_status']},
                               ensure_ascii=False)}
