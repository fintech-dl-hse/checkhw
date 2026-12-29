"""Defence grades: where they live and how a grade is validated.

Two backends behind one interface. In Yandex Cloud the records go to YDB;
locally (`DEFENCE_LOCAL=1`) everything sits in memory so the page can be
opened and exercised without cloud access.
"""

import json
import os
import threading
import time

# A defence score is on a 0-10 scale with this granularity.
SCORE_STEP = 0.5
SCORE_MAX = 10.0


class ValidationError(Exception):
    """The submitted grade breaks a rule from the README."""


class Conflict(Exception):
    """Someone else changed this grade since the page was loaded."""

    def __init__(self, current):
        super().__init__('grade changed by another editor')
        self.current = current


def _round_step(value):
    return round(value / SCORE_STEP) * SCORE_STEP


def score_ceiling(hw, admission, best):
    """The top defence score for a homework, per its config `cap`.

    deadline — best autograder run at the deadline (default)
    best      — best autograder run ever, late ones included
    max       — SCORE_MAX, the autograder does not limit the defence
    """
    cap = hw.get('cap', 'deadline')
    if cap == 'max':
        return SCORE_MAX
    if cap == 'best':
        return best if best is not None else 0.0
    return admission


def validate_grade(score, comment, ceiling, admitted):
    """Check a defence score against the homework's rules.

    `ceiling` is the top score the defence may get (see score_ceiling);
    `admitted` says whether the student may defend at all.
    """
    if not admitted:
        raise ValidationError('студент не допущен к защите')
    if score is None:
        raise ValidationError('укажите оценку')
    try:
        score = float(score)
    except (TypeError, ValueError):
        raise ValidationError('оценка должна быть числом')
    if not 0 <= score <= SCORE_MAX:
        raise ValidationError('оценка от 0 до 10')
    if abs(score - _round_step(score)) > 1e-9:
        raise ValidationError(f'оценка кратна {SCORE_STEP:g}')
    score = _round_step(score)
    if ceiling is not None and score > ceiling + 1e-9:
        raise ValidationError(f'оценка не выше {ceiling:g}')
    comment = (comment or '').strip()
    if score < SCORE_MAX and not comment:
        raise ValidationError('оценка ниже 10 — нужен комментарий')
    return score, comment


def final_grade(hw, best, defence_score, admitted):
    """Homework score under the homework's `grading` mode.

    autograder — no defence: the best autograder run counts as is.
    defence    — the defence score if defended, otherwise `undefended`
                 fraction of the best run (0 by default: nothing without
                 a defence). A failed defence lowers the grade.
    """
    if hw.get('grading') == 'autograder':
        return best
    if defence_score is not None:
        return defence_score
    if best is None:
        return None
    return best * float(hw.get('undefended', 0))


def new_record(score, comment, assistant):
    return {
        'score': score,
        'comment': comment,
        'assistant': assistant,
        'rev': 1,
        'updated_at': int(time.time()),
    }


class MemoryStore:
    """In-process store for local runs and tests."""

    def __init__(self):
        self._lock = threading.Lock()
        self._grades = {}  # (hw, nick) -> record
        self._history = []

    def grades(self, hw):
        with self._lock:
            return {nick: dict(rec) for (h, nick), rec in self._grades.items() if h == hw}

    def set_grade(self, hw, nick, score, comment, assistant, rev):
        with self._lock:
            current = self._grades.get((hw, nick))
            current_rev = current['rev'] if current else 0
            if rev != current_rev:
                raise Conflict(current)
            rec = new_record(score, comment, assistant)
            rec['rev'] = current_rev + 1
            self._grades[(hw, nick)] = rec
            self._history.append({'hw': hw, 'nick': nick, 'previous': current, 'next': dict(rec)})
            return dict(rec)


class YdbStore:
    """YDB tables `defence_grades` and `defence_grades_history`.

    Optimistic locking: the write carries the revision the editor saw and
    is refused if the row moved on since. The read, the write and the check
    are three queries rather than one transaction, so two editors saving the
    same student within the same instant can both succeed; one homework has
    one assistant, so this is accepted. Not exercised against a live YDB yet
    (no cloud access when this was written).
    """

    def __init__(self, pool):
        self.pool = pool

    def _query(self, sql, params=None):
        return self.pool.execute_with_retries(sql, params or {})

    def grades(self, hw):
        result = self._query('''
            DECLARE $hw as UTF8;
            SELECT nick, score, comment, assistant, rev, updated_at
            FROM defence_grades WHERE hw = $hw;
        ''', {'$hw': hw})
        out = {}
        for row in result[0].rows:
            rec = {'score': float(row.score), 'comment': row.comment, 'assistant': row.assistant,
                   'rev': int(row.rev), 'updated_at': int(row.updated_at)}
            out[row.nick] = rec
        return out

    def set_grade(self, hw, nick, score, comment, assistant, rev):
        current = self.grades(hw).get(nick)
        if (current['rev'] if current else 0) != rev:
            raise Conflict(current)
        now = int(time.time())
        new_rev = int(rev) + 1
        for sql in (
            '''
                DECLARE $hw as UTF8;
                DECLARE $nick as UTF8;
                DECLARE $score as Double;
                DECLARE $comment as UTF8;
                DECLARE $assistant as UTF8;
                DECLARE $rev as Uint64;
                DECLARE $now as Uint64;

                UPSERT INTO defence_grades (hw, nick, score, comment, assistant, rev, updated_at)
                VALUES ($hw, $nick, $score, $comment, $assistant, $rev, $now);
            ''',
            '''
                DECLARE $hw as UTF8;
                DECLARE $nick as UTF8;
                DECLARE $score as Double;
                DECLARE $comment as UTF8;
                DECLARE $assistant as UTF8;
                DECLARE $rev as Uint64;
                DECLARE $now as Uint64;

                INSERT INTO defence_grades_history (hw, nick, rev, score, comment, assistant, updated_at)
                VALUES ($hw, $nick, $rev, $score, $comment, $assistant, $now);
            ''',
        ):
            self._query(sql, {'$hw': hw, '$nick': nick, '$score': score, '$comment': comment,
                              '$assistant': assistant, '$rev': new_rev, '$now': now})
        current = self.grades(hw).get(nick)
        if not current or current['rev'] != new_rev:
            raise Conflict(current)
        return current


SCHEMA = '''
CREATE TABLE IF NOT EXISTS defence_grades (
    hw Utf8,
    nick Utf8,
    score Double,
    comment Utf8,
    assistant Utf8,
    rev Uint64,
    updated_at Uint64,
    PRIMARY KEY (hw, nick)
);

CREATE TABLE IF NOT EXISTS defence_grades_history (
    hw Utf8,
    nick Utf8,
    rev Uint64,
    score Double,
    comment Utf8,
    assistant Utf8,
    updated_at Uint64,
    PRIMARY KEY (hw, nick, rev)
);
'''


def load_assistants():
    """Token -> assistant from the `ASSISTANT_TOKENS` env var.

    {"<token>": {"name": "Вадим", "telegram": "@afterkernel"}}
    The token says who the person is; every assistant may grade every homework.
    """
    raw = os.getenv('ASSISTANT_TOKENS', '').strip()
    if not raw:
        raise RuntimeError('ASSISTANT_TOKENS is not set')
    out = {}
    for token, info in json.loads(raw).items():
        if not token.strip():
            raise RuntimeError('empty assistant token in ASSISTANT_TOKENS')
        out[token] = {'name': info['name'], 'telegram': str(info.get('telegram', '') or '')}
    return out


def request_path(event):
    """Фактический путь запроса без query string и без хвостового слэша.

    За API Gateway в формате v0.1 (по умолчанию) `path` — это маршрут из спецификации
    (`/{s0}/{s1}`), а реальный путь лежит в `url`. Прямой вызов функции даёт только `path`.
    """
    path = event.get('url') or event.get('path') or '/'
    return path.split('?', 1)[0].rstrip('/') or '/'


_LOCAL_STORE = None


def make_store():
    if os.getenv('DEFENCE_LOCAL') == '1':
        # One store for every caller in the process: the defence page and the
        # results page must see the same grades locally.
        global _LOCAL_STORE
        if _LOCAL_STORE is None:
            _LOCAL_STORE = MemoryStore()
        return _LOCAL_STORE
    import ydb
    import ydb.iam

    driver = ydb.Driver(
        endpoint=os.getenv('YDB_ENDPOINT'),
        database=os.getenv('YDB_DATABASE'),
        credentials=ydb.iam.MetadataUrlCredentials(),
    )
    driver.wait(fail_fast=True, timeout=5)
    pool = ydb.QuerySessionPool(driver)
    for statement in filter(None, SCHEMA.split(';')):
        pool.execute_with_retries(statement)
    return YdbStore(pool)
