"""Results page for the 2027 flow: what counts as the final score and the total.

    python3 -m unittest tests.results.test_results -v
"""

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

FUNC = Path(__file__).resolve().parents[2] / 'terraform' / 'functions'
sys.path.insert(0, str(FUNC / 'telegram_notify'))   # notify.py едет в этом zip
sys.path.insert(0, str(FUNC / 'defence'))
sys.path.insert(0, str(FUNC / 'results'))

import results as index  # noqa: E402
from autograder import MemoryRuns  # noqa: E402
from store import MemoryStore  # noqa: E402

DL = datetime(2026, 12, 1, 23, 59, 59, tzinfo=timezone.utc)   # past: the homework is closed
FUTURE = datetime(2027, 1, 25, 23, 59, 59, tzinfo=timezone.utc).replace(year=2099)   # future: still open


def hw(**extra):
    return {'id': 'x', 'deadline': DL, 'max_points': 100, **extra}


def make():
    homeworks = {'mlp': hw(), 'weight-init': hw(grading='autograder'), 'contest': hw(bonus=True)}
    runs = MemoryRuns({
        ('mlp', 'a'): [{'at': DL.isoformat(), 'score': 80}, {'at': (DL + timedelta(days=1)).isoformat(), 'score': 100}],
        ('mlp', 'b'): [{'at': (DL + timedelta(hours=1)).isoformat(), 'score': 100}],   # late only
        ('weight-init', 'a'): [{'at': DL.isoformat(), 'score': 90}],
        ('weight-init', 'b'): [{'at': DL.isoformat(), 'score': 50}],
        ('contest', 'a'): [{'at': DL.isoformat(), 'score': 100}],
    })
    store = MemoryStore()
    store.set_grade('mlp', 'a', 7.5, 'ok', 'Вадим', 0)
    return homeworks, store, runs


def rows_of(state):
    return {r['nick']: r for r in index.build(state)[0]}


class Build(unittest.TestCase):
    def setUp(self):
        homeworks, store, runs = make()
        self.state = index.set_state(homeworks, store, runs, roster={'a': 'Иванов <И>'})

    def test_final_follows_the_defence_rule(self):
        rows = rows_of(self.state)
        self.assertEqual(rows['a']['hw']['mlp']['final'], 7.5)        # defence score, late 100 changes nothing
        self.assertEqual(rows['b']['hw']['mlp']['final'], 0)          # not admitted, no defence
        self.assertEqual(rows['a']['hw']['weight-init']['final'], 9)  # autograder mode: the best run
        self.assertEqual(rows['b']['hw']['weight-init']['final'], 5)

    def test_total_skips_bonus_and_empty(self):
        rows = rows_of(self.state)
        self.assertEqual(rows['a']['total'], 16.5)   # 7.5 + 9, the bonus contest is apart
        self.assertEqual(rows['b']['total'], 5)
        _, regular, bonus = index.build(self.state)
        self.assertEqual((regular, bonus), (['mlp', 'weight-init'], ['contest']))

    def test_roster_students_are_listed(self):
        self.assertIn('a', rows_of(self.state))

    def test_open_homework_is_blank_and_not_summed(self):
        homeworks, store, runs = make()
        homeworks['mlp']['deadline'] = FUTURE
        rows = rows_of(index.set_state(homeworks, store, runs))
        self.assertTrue(rows['a']['hw']['mlp']['open'])
        self.assertEqual(rows['a']['total'], 9)   # only the closed weight-init
        page = index.handler({'httpMethod': 'GET', 'path': '/', 'queryStringParameters': {}, 'headers': {}})['body']
        self.assertIn('title="Ещё сдаётся"', page)


class Page(unittest.TestCase):
    def setUp(self):
        homeworks, store, runs = make()
        self.state = index.set_state(homeworks, store, runs, roster={'a': 'Иванов <И>'})

    def call(self, path='/', query=None, headers=None):
        return index.handler({'httpMethod': 'GET', 'path': path, 'queryStringParameters': query or {},
                              'headers': headers or {}})

    def test_html_and_detailed(self):
        res = self.call()
        self.assertEqual(res['statusCode'], 200)
        self.assertIn('Иванов &lt;И&gt;', res['body'])   # names are escaped
        self.assertIn('Бонусные домашки', res['body'])
        detailed = self.call(query={'d': '1'})['body']
        self.assertIn('<th>Защита</th>', detailed)
        self.assertNotIn('<th>Защита</th>', res['body'])
        api = self.call(path='/api')
        self.assertEqual(api['statusCode'], 200)

    def test_gateway_v01_event_uses_url_not_spec_route(self):
        # API Gateway (payload v0.1): path — маршрут из спеки, реальный путь — в url.
        res = index.handler({'httpMethod': 'GET', 'path': '/{s0}', 'url': '/api?x=1',
                             'queryStringParameters': {'x': '1'}, 'headers': {}})
        self.assertEqual(res['statusCode'], 200)

    def test_token_gate(self):
        homeworks, store, runs = make()
        index.set_state(homeworks, store, runs, token='secret')
        self.assertEqual(self.call()['statusCode'], 403)
        res = self.call(query={'token': 'secret', 'd': '1'})
        self.assertEqual(res['statusCode'], 302)
        self.assertIn('Location', res['headers'])
        self.assertEqual(self.call(headers={'cookie': 'results_token=secret'})['statusCode'], 200)
        self.assertEqual(self.call(path='/nope', headers={'cookie': 'results_token=secret'})['statusCode'], 404)


if __name__ == '__main__':
    unittest.main()
