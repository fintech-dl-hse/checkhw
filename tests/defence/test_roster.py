import sys
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
