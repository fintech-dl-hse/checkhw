"""Telegram notifications: binding by link hash and draining the queue.

    python3 -m unittest tests.telegram_notify.test_notify -v
"""

import sys
import unittest
from pathlib import Path

FUNC = Path(__file__).resolve().parents[2] / 'terraform' / 'functions'
sys.path.insert(0, str(FUNC / 'telegram_notify'))

import index  # noqa: E402
from notify import MemoryNotifier  # noqa: E402

KEY = 'test-key'
ROSTER = {'ivanov': 'Иванов Иван', 'petrov': 'Петров Пётр'}


def setup_db():
    db = index.MemoryDb()
    index.STATE.clear()
    index.configure(db, ROSTER, KEY, token='', sender=lambda cid, text: db.sent.append((cid, text)) or True)
    db.sent = []
    return db


def bind(hash_, chat_id):
    return index.bind({'hash': hash_, 'chat_id': chat_id})


def enqueue(db, nick, text):
    import uuid
    db.pending.append({'nick': nick, 'id': uuid.uuid4().hex, 'text': text, 'attempts': 0})


class Bind(unittest.TestCase):
    def setUp(self):
        self.db = setup_db()

    def test_hash_matches_classroom_tool(self):
        sys.path.insert(0, str(FUNC.parents[1]))
        from gitlab_classroom import links
        self.assertEqual(index.link_hash('ivanov', KEY), links.link_hash('ivanov', KEY))
        self.assertEqual(bind(index.link_hash('ivanov', KEY), '42'), (200, {'nick': 'ivanov', 'fio': 'Иванов Иван'}))
        self.assertEqual(self.db.links, {'ivanov': '42'})

    def test_unknown_and_bad(self):
        self.assertEqual(bind('nope', '42')[0], 404)
        self.assertEqual(bind('', '42')[0], 400)
        self.assertEqual(bind(index.link_hash('ivanov', KEY), '')[0], 400)

    def test_handler_reads_body_and_query(self):
        h = index.link_hash('petrov', KEY)
        res = index.handler_bind({'httpMethod': 'POST', 'body': '{"hash": "%s", "chat_id": 7}' % h})
        self.assertEqual(res['statusCode'], 200)
        self.assertEqual(self.db.links, {'petrov': '7'})
        res = index.handler_bind({'httpMethod': 'GET', 'queryStringParameters': {'hash': h, 'chat_id': '8'}})
        self.assertEqual(self.db.links, {'petrov': '8'})


class Drain(unittest.TestCase):
    def setUp(self):
        self.db = setup_db()

    def test_waits_for_binding_then_sends(self):
        enqueue(self.db, 'ivanov', 'привет')
        self.assertEqual(index.drain(), (0, 0, 1))
        bind(index.link_hash('ivanov', KEY), '42')
        self.assertEqual(index.drain(), (1, 0, 0))
        self.assertEqual(self.db.sent, [('42', 'привет')])
        self.assertEqual(index.drain(), (0, 0, 0))   # already sent

    def test_telegram_failure_retries_until_cap(self):
        bind(index.link_hash('ivanov', KEY), '42')
        enqueue(self.db, 'ivanov', 'привет')
        index.STATE['sender'] = lambda cid, text: False
        for _ in range(index.MAX_ATTEMPTS + 2):
            index.drain()
        self.assertEqual(self.db.pending[0]['attempts'], index.MAX_ATTEMPTS)
        self.assertEqual(self.db.pending[0]['last_error'], 'Telegram отказался')
        self.assertEqual(self.db.sent, [])

    def test_network_error_counts_as_failure(self):
        import requests
        bind(index.link_hash('ivanov', KEY), '42')

        def boom(cid, text):
            raise requests.ConnectionError('down')
        index.STATE['sender'] = boom
        enqueue(self.db, 'ivanov', 'привет')
        self.assertEqual(index.drain(), (0, 1, 0))
        self.assertEqual(self.db.pending[0]['last_error'], 'ConnectionError')


class Grades(unittest.TestCase):
    """/grades: тот же расчёт, что results2027, для чата студента."""

    def setUp(self):
        self.db = setup_db()
        sys.path.insert(0, str(FUNC / 'defence'))
        sys.path.insert(0, str(FUNC / 'results2027'))
        from datetime import datetime, timezone
        from autograder import MemoryRuns
        from store import MemoryStore
        dl = datetime(2026, 12, 1, tzinfo=timezone.utc)
        homeworks = {'mlp': {'id': 'hw-mlp', 'deadline': dl, 'max_points': 100},
                     'weight-init': {'id': 'hw-weight-init', 'deadline': dl, 'max_points': 100, 'grading': 'autograder'},
                     'contest': {'id': 'hw-contest', 'deadline': dl, 'max_points': 100, 'bonus': True}}
        runs = MemoryRuns({('mlp', 'ivanov'): [{'at': dl.isoformat(), 'score': 80}],
                           ('weight-init', 'ivanov'): [{'at': dl.isoformat(), 'score': 90}],
                           ('contest', 'ivanov'): [{'at': dl.isoformat(), 'score': 100}]})
        store = MemoryStore()
        store.set_grade('mlp', 'ivanov', 7.5, 'ok', 'Вадим', 0)
        self.sub = {'homeworks': homeworks, 'store': store, 'runs': runs, 'roster': ROSTER}

    def test_unbound_chat(self):
        self.assertEqual(index.grades_for(index.STATE, '99')[0], 404)

    def test_grades_and_total(self):
        bind(index.link_hash('ivanov', KEY), '42')
        status, body = index.grades_for(index.STATE, '42', self.sub)
        self.assertEqual(status, 200)
        self.assertEqual((body['nick'], body['fio'], body['total']), ('ivanov', 'Иванов Иван', 16.5))
        mlp = next(h for h in body['regular'] if h['name'] == 'mlp')
        self.assertEqual((mlp['defence'], mlp['admission'], mlp['final']), (7.5, 8.0, 7.5))
        self.assertEqual([b['name'] for b in body['bonus']], ['contest'])
        index.STATE['sources'] = self.sub
        self.assertEqual(index.handler_grades({'httpMethod': 'POST', 'body': '{"chat_id": 42}'})['statusCode'], 200)
        self.assertEqual(index.handler_grades({'httpMethod': 'POST', 'body': '{}'})['statusCode'], 400)


if __name__ == '__main__':
    unittest.main()
