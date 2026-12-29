"""Defence grades page: rules, auth and the HTTP flow on the in-memory store.

    python3 -m unittest tests.defence.test_defence -v
"""

import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

FUNC = Path(__file__).resolve().parents[2] / 'terraform' / 'functions' / 'defence'
sys.path.insert(0, str(FUNC.parent / 'telegram_notify'))   # notify.py едет в этом zip
sys.path.insert(0, str(FUNC))

import autograder  # noqa: E402
import index  # noqa: E402
from store import Conflict, MemoryStore, ValidationError, final_grade, score_ceiling, validate_grade  # noqa: E402

NOW = datetime(2027, 1, 25, tzinfo=timezone.utc)
DEADLINE = NOW


def at(hours):
    return (DEADLINE + timedelta(hours=hours)).isoformat()


class Rules(unittest.TestCase):
    D = {'grading': 'defence'}
    A = {'grading': 'autograder'}

    def test_defence_mode(self):
        self.assertEqual(final_grade(self.D, 8, None, True), 0)     # no defence, nothing
        self.assertEqual(final_grade(self.D, 8, 6, True), 6)        # defence decides both ways
        self.assertEqual(final_grade(self.D, 8, 2, True), 2)
        self.assertEqual(final_grade(self.D, 8, None, False), 0)    # not admitted, late run only
        self.assertIsNone(final_grade(self.D, None, None, False))

    def test_autograder_mode_and_knobs(self):
        self.assertEqual(final_grade(self.A, 7, None, True), 7)
        self.assertEqual(final_grade(self.A, 7, 9, True), 7)        # a stored defence is ignored
        half = {'grading': 'defence', 'undefended': 0.5}
        self.assertEqual(final_grade(half, 8, None, True), 4)
        self.assertEqual(final_grade({'grading': 'defence', 'cap': 'best'}, 10, 9, True), 9)

    def test_ceiling(self):
        self.assertEqual(score_ceiling(self.D, 8, 10), 8)
        self.assertEqual(score_ceiling({'cap': 'best'}, 8, 10), 10)
        self.assertEqual(score_ceiling({'cap': 'max'}, 8, 10), 10.0)
        self.assertEqual(score_ceiling({}, None, None), None)

    def test_score_above_ceiling_is_refused(self):
        with self.assertRaisesRegex(ValidationError, 'не выше 8'):
            validate_grade(9, '', 8, True)

    def test_score_below_ten_needs_comment(self):
        with self.assertRaisesRegex(ValidationError, 'комментарий'):
            validate_grade(7, '   ', 8, True)
        self.assertEqual(validate_grade(7, ' не ответил на вопрос про градиенты ', 8, True), (7.0, 'не ответил на вопрос про градиенты'))
        self.assertEqual(validate_grade(10, '', 10, True), (10.0, ''))

    def test_not_admitted_and_odd_steps(self):
        with self.assertRaisesRegex(ValidationError, 'не допущен'):
            validate_grade(5, '', None, False)
        for bad in (-1, 11, 7.3, None, 'abc'):
            with self.assertRaises(ValidationError):
                validate_grade(bad, 'x', 10, True)

    def test_store_refuses_stale_revision(self):
        store = MemoryStore()
        first = store.set_grade('mlp', 'a', 7, 'ok', 'Вадим', 0)
        self.assertEqual(first['rev'], 1)
        second = store.set_grade('mlp', 'a', 8, '', 'Вадим', 1)
        self.assertEqual(second['rev'], 2)
        with self.assertRaises(Conflict):
            store.set_grade('mlp', 'a', 9, '', 'Семён', 1)
        self.assertEqual(store.grades('mlp')['a']['rev'], 2)


class Summaries(unittest.TestCase):
    def test_admission_and_best(self):
        s = autograder.summarise([{'at': at(-5), 'score': 80}, {'at': at(30), 'score': 100}], DEADLINE, 100)
        self.assertEqual((s['admission'], s['best']), (8.0, 10.0))
        # Failed pipeline before the deadline, late success: not admitted, but the late run counts.
        s = autograder.summarise([{'at': at(-5), 'score': None}, {'at': at(5), 'score': 100}], DEADLINE, 100)
        self.assertEqual((s['admission'], s['best']), (None, 10.0))
        # Zero before the deadline is not an admission.
        s = autograder.summarise([{'at': at(-5), 'score': 0}], DEADLINE, 100)
        self.assertEqual((s['admission'], s['best']), (None, 0.0))
        self.assertEqual(autograder.summarise([], DEADLINE, 100)['best'], None)


class HttpFlow(unittest.TestCase):
    def setUp(self):
        os.environ['DEFENCE_LOCAL'] = '1'
        os.environ['ASSISTANT_TOKENS'] = json.dumps({
            'tok-v': {'name': 'Вадим', 'telegram': '@afterkernel'},
            'tok-s': {'name': 'Семён', 'telegram': '@optimist1938'},
        })
        os.environ['ROSTER'] = json.dumps({'good': 'Хороший Студент', 'missing': 'Пропавший Студент'})
        os.environ['HOMEWORKS'] = json.dumps([
            {'id': 'hw-mlp', 'deadline': DEADLINE.isoformat(), 'max_points': 100},
            {'id': 'hw-weight-init', 'deadline': at(24 * 14), 'max_points': 100, 'grading': 'autograder'},
            {'id': 'hw-optimization', 'deadline': at(24 * 21), 'max_points': 100},
        ])
        index._state = None
        autograder._LOCAL_RUNS = autograder.MemoryRuns({
            ('mlp', 'good'): [{'at': at(-48), 'score': 80}, {'at': at(20), 'score': 100}],
            ('mlp', 'late'): [{'at': at(-48), 'score': None}, {'at': at(20), 'score': 100}],
            ('mlp', 'perfect'): [{'at': at(-48), 'score': 100}],
        })
        self.state = index._init()

    def get(self, path, token=None):
        headers = {'Cookie': f'defence_token={token}'} if token else {}
        path, _, query = path.partition('?')
        params = dict(pair.split('=', 1) for pair in query.split('&') if pair)
        return index.handler({'httpMethod': 'GET', 'path': path, 'queryStringParameters': params, 'headers': headers})

    def post(self, path, payload, token):
        body = json.dumps(payload)
        return index.handler({'httpMethod': 'POST', 'path': path, 'headers': {'Cookie': f'defence_token={token}'},
                              'body': body, 'isBase64Encoded': False})

    def test_token_link_sets_cookie(self):
        res = self.get('/?token=tok-v')
        self.assertEqual(res['statusCode'], 302)
        self.assertIn('defence_token=tok-v', res['headers']['Set-Cookie'])
        self.assertIn('HttpOnly', res['headers']['Set-Cookie'])
        self.assertEqual(self.get('/?token=nope')['statusCode'], 403)

    def test_anonymous_and_foreign_homework(self):
        self.assertEqual(self.get('/hw/mlp')['statusCode'], 401)
        self.assertEqual(self.get('/hw/mlp', 'tok-s')['statusCode'], 200)          # любой ассистент — любая домашка
        self.assertEqual(self.get('/api/hw/mlp', 'tok-s')['statusCode'], 200)
        self.assertEqual(self.get('/hw/nope', 'tok-s')['statusCode'], 404)
        self.assertEqual(self.post('/api/grade', {'hw': 'nope', 'nick': 'good', 'score': 5}, 'tok-s')['statusCode'], 404)

    def test_gateway_v01_event_uses_url_not_spec_route(self):
        # API Gateway (payload v0.1): path — маршрут из спеки, реальный путь — в url.
        res = index.handler({'httpMethod': 'GET', 'path': '/{s0}/{s1}', 'url': '/hw/mlp?x=1',
                             'queryStringParameters': {'x': '1'}, 'headers': {'Cookie': 'defence_token=tok-v'}})
        self.assertEqual(res['statusCode'], 200)
        self.assertIn('Вадим', res['body'])

    def test_page_and_table(self):
        page = self.get('/hw/mlp', 'tok-v')
        self.assertEqual(page['statusCode'], 200)
        self.assertIn('Вадим', page['body'])
        rows = {r['nick']: r for r in json.loads(self.get('/api/hw/mlp', 'tok-v')['body'])['rows']}
        self.assertEqual(rows['good']['admission'], 8.0)
        self.assertEqual((rows['good']['best'], rows['good']['final'], rows['good']['ceiling']), (10.0, 0, 8.0))
        self.assertIsNone(rows['late']['admission'])
        self.assertEqual(rows['late']['final'], 0)                   # late run, no defence
        self.assertEqual(rows['perfect']['final'], 0)
        self.assertEqual(rows['good']['fio'], 'Хороший Студент')
        self.assertEqual((rows['missing']['runs'], rows['missing']['final']), (0, None))   # on the roster, never ran

    def test_focus_page_with_timer(self):
        page = self.get('/hw/mlp/good', 'tok-v')
        self.assertEqual(page['statusCode'], 200)
        self.assertIn('id="timer"', page['body'])
        self.assertIn('focusUrl', self.get('/hw/mlp', 'tok-v')['body'])             # rows link to the focus page
        self.assertEqual(self.get('/hw/weight-init/good', 'tok-v')['statusCode'], 404)   # no defence there
        self.assertEqual(self.get('/hw/mlp/nobody', 'tok-v')['statusCode'], 200)         # the page redirects by itself

    def test_save_grade_and_rules(self):
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 9, 'comment': ''}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # above the autograder score at the deadline
        self.assertEqual(self.post('/api/grade', {'hw': 'weight-init', 'nick': 'good', 'score': 9, 'comment': ''}, 'tok-v')['statusCode'], 403)
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 7, 'comment': '  '}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # below 10 without a comment
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'late', 'score': 7, 'comment': 'x'}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # not admitted
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 7, 'comment': 'путался в backward', 'rev': 0}, 'tok-v')
        self.assertEqual(res['statusCode'], 200)
        self.assertEqual(json.loads(res['body'])['row']['final'], 7.0)   # the defence is the grade
        self.assertEqual(self.state['store'].grades('mlp')['good']['assistant'], 'Вадим')
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 8, 'comment': 'лучше', 'rev': 0}, 'tok-v')
        self.assertEqual(res['statusCode'], 409)   # stale revision
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 8, 'comment': 'лучше', 'rev': 1}, 'tok-v')
        self.assertEqual(json.loads(res['body'])['row']['final'], 8.0)
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'perfect', 'score': 10, 'comment': ''}, 'tok-v')
        self.assertEqual(json.loads(res['body'])['row']['final'], 10.0)


if __name__ == '__main__':
    unittest.main()
