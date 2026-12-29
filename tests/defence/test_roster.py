import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'terraform' / 'functions' / 'defence'))

import gitlab_roster  # noqa: E402


class FakePool:
    """YDB QuerySessionPool на память: таблица roster как словарь."""

    def __init__(self):
        self.rows = {}

    def execute_with_retries(self, sql, params=None):
        sql = ' '.join(sql.split())
        if sql.startswith('DELETE'):
            self.rows = {}
        elif 'UPSERT INTO roster' in sql:
            self.rows[params['$nick']] = params['$name']
        return [type('R', (), {'rows': [type('Row', (), {'nick': n, 'name': m}) for n, m in self.rows.items()]})()]


class RosterSnapshot(unittest.TestCase):
    def test_replace_then_read(self):
        pool = FakePool()
        self.assertEqual(gitlab_roster.replace_roster(pool, {'ivanov': 'Иванов', 'petrov': 'Петров'}), 2)
        self.assertEqual(gitlab_roster.read_roster(pool), {'ivanov': 'Иванов', 'petrov': 'Петров'})

    def test_replace_drops_who_left(self):
        pool = FakePool()
        gitlab_roster.replace_roster(pool, {'ivanov': 'Иванов', 'petrov': 'Петров'})
        gitlab_roster.replace_roster(pool, {'ivanov': 'Иванов'})
        self.assertEqual(gitlab_roster.read_roster(pool), {'ivanov': 'Иванов'})

    def test_env_overrides_everything(self):
        import os
        os.environ['ROSTER'] = '{"a": "A"}'
        try:
            self.assertEqual(gitlab_roster.from_env(), {'a': 'A'})
        finally:
            del os.environ['ROSTER']
        self.assertIsNone(gitlab_roster.from_env())


def _resp(payload, next_page=''):
    return type('R', (), {'json': staticmethod(lambda: payload), 'headers': {'X-Next-Page': next_page},
                          'raise_for_status': staticmethod(lambda: None)})()


class RosterFromGitLab(unittest.TestCase):
    MEMBERS = [
        {'username': 'ivanov', 'name': 'Ivan Ivanov', 'access_level': 10},
        {'username': 'dtarasov', 'name': 'Dmitrii Tarasov', 'access_level': 50},
        {'username': 'vadim', 'name': 'Vadim', 'access_level': 30},
        {'username': 'project_123_bot_a1b2c3', 'name': 'bot', 'access_level': 10, 'bot': True},
    ]

    def _load(self, extra):
        import os
        with patch.dict(os.environ, {'GITLAB_TOKEN': 't', 'ROSTER_EXTRA': extra}, clear=False), \
                patch.object(gitlab_roster.requests, 'get', side_effect=[
                    _resp({'id': 1}), _resp(self.MEMBERS), _resp(self.MEMBERS)]):
            return gitlab_roster.load_roster()

    def test_guests_only_by_default(self):
        self.assertEqual(self._load(''), {'ivanov': 'Ivan Ivanov'})

    def test_extra_nicks_are_added(self):
        self.assertEqual(self._load(' dtarasov ,nobody '), {'ivanov': 'Ivan Ivanov', 'dtarasov': 'Dmitrii Tarasov'})


if __name__ == '__main__':
    unittest.main()
