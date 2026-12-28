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


def validate_grade(score, comment, admission_score):
    """Check a defence score against the course rules.

    `admission_score` is the autograder result at the deadline on the 0-10
    scale; it is the ceiling for the defence score. `None` means the student
    is not admitted to the defence at all.
    """
    if admission_score is None:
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
    if score > admission_score + 1e-9:
        raise ValidationError(
            f'оценка не выше результата автогрейдера на дедлайне ({admission_score:g})')
    comment = (comment or '').strip()
    if score < SCORE_MAX and not comment:
        raise ValidationError('оценка ниже 10 — нужен комментарий')
    return score, comment


def final_grade(best_auto_score, defence_score):
    """Homework score: the better of half the best autograder run and the defence."""
    half = None if best_auto_score is None else best_auto_score / 2
    candidates = [x for x in (half, defence_score) if x is not None]
    return max(candidates) if candidates else None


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

    {"<token>": {"name": "Вадим", "homeworks": ["mlp", "weight-init"]}}
    The token says who the person is; which homeworks they take is declared
    here in code/config, next to the name, not chosen on the page.
    """
    raw = os.getenv('ASSISTANT_TOKENS', '').strip()
    if not raw:
        raise RuntimeError('ASSISTANT_TOKENS is not set')
    out = {}
    for token, info in json.loads(raw).items():
        if not token.strip():
            raise RuntimeError('empty assistant token in ASSISTANT_TOKENS')
        out[token] = {'name': info['name'], 'homeworks': list(info.get('homeworks', []))}
    return out


def make_store():
    if os.getenv('DEFENCE_LOCAL') == '1':
        return MemoryStore()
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
