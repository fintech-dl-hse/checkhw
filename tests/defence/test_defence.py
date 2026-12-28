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
sys.path.insert(0, str(FUNC))

import autograder  # noqa: E402
import index  # noqa: E402
from store import Conflict, MemoryStore, ValidationError, final_grade, validate_grade  # noqa: E402

NOW = datetime(2027, 1, 25, tzinfo=timezone.utc)
DEADLINE = NOW


def at(hours):
    return (DEADLINE + timedelta(hours=hours)).isoformat()


class Rules(unittest.TestCase):
    def test_final_is_best_of_half_and_defence(self):
        self.assertEqual(final_grade(8, None), 4)
        self.assertEqual(final_grade(8, 6), 6)
        self.assertEqual(final_grade(8, 2), 4)   # failed defence keeps the half
        self.assertEqual(final_grade(None, None), None)

    def test_score_above_admission_is_refused(self):
        with self.assertRaisesRegex(ValidationError, 'не выше'):
            validate_grade(9, '', 8)

    def test_score_below_ten_needs_comment(self):
        with self.assertRaisesRegex(ValidationError, 'комментарий'):
            validate_grade(7, '   ', 8)
        self.assertEqual(validate_grade(7, ' не ответил на вопрос про градиенты ', 8), (7.0, 'не ответил на вопрос про градиенты'))
        self.assertEqual(validate_grade(10, '', 10), (10.0, ''))

    def test_not_admitted_and_odd_steps(self):
        with self.assertRaisesRegex(ValidationError, 'не допущен'):
            validate_grade(5, '', None)
        for bad in (-1, 11, 7.3, None, 'abc'):
            with self.assertRaises(ValidationError):
                validate_grade(bad, 'x', 10)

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
            'tok-v': {'name': 'Вадим', 'homeworks': ['mlp', 'weight-init']},
            'tok-s': {'name': 'Семён', 'homeworks': ['optimization']},
        })
        os.environ['ROSTER'] = json.dumps({'good': 'Хороший Студент', 'missing': 'Пропавший Студент'})
        os.environ['HOMEWORKS'] = json.dumps([
            {'id': 'hw-mlp', 'deadline': DEADLINE.isoformat(), 'max_points': 100},
            {'id': 'hw-weight-init', 'deadline': at(24 * 14), 'max_points': 100},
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
        self.assertEqual(self.get('/hw/mlp', 'tok-s')['statusCode'], 403)
        self.assertEqual(self.get('/api/hw/mlp', 'tok-s')['statusCode'], 403)
        self.assertEqual(self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 5}, 'tok-s')['statusCode'], 403)

    def test_page_and_table(self):
        page = self.get('/hw/mlp', 'tok-v')
        self.assertEqual(page['statusCode'], 200)
        self.assertIn('Вадим', page['body'])
        rows = {r['nick']: r for r in json.loads(self.get('/api/hw/mlp', 'tok-v')['body'])['rows']}
        self.assertEqual(rows['good']['admission'], 8.0)
        self.assertEqual((rows['good']['best'], rows['good']['final']), (10.0, 5.0))
        self.assertIsNone(rows['late']['admission'])
        self.assertEqual(rows['late']['final'], 5.0)
        self.assertEqual(rows['perfect']['final'], 5.0)
        self.assertEqual(rows['good']['fio'], 'Хороший Студент')
        self.assertEqual((rows['missing']['runs'], rows['missing']['final']), (0, None))   # on the roster, never ran

    def test_save_grade_and_rules(self):
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 9, 'comment': ''}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # above the admission score
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 7, 'comment': '  '}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # below 10 without a comment
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'late', 'score': 7, 'comment': 'x'}, 'tok-v')
        self.assertEqual(res['statusCode'], 422)   # not admitted
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 7, 'comment': 'путался в backward', 'rev': 0}, 'tok-v')
        self.assertEqual(res['statusCode'], 200)
        self.assertEqual(json.loads(res['body'])['row']['final'], 7.0)   # best of 10/2 and 7
        self.assertEqual(self.state['store'].grades('mlp')['good']['assistant'], 'Вадим')
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 8, 'comment': 'лучше', 'rev': 0}, 'tok-v')
        self.assertEqual(res['statusCode'], 409)   # stale revision
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'good', 'score': 8, 'comment': 'лучше', 'rev': 1}, 'tok-v')
        self.assertEqual(json.loads(res['body'])['row']['final'], 8.0)
        res = self.post('/api/grade', {'hw': 'mlp', 'nick': 'perfect', 'score': 10, 'comment': ''}, 'tok-v')
        self.assertEqual(json.loads(res['body'])['row']['final'], 10.0)


if __name__ == '__main__':
    unittest.main()
