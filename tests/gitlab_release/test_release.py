"""Выдача домашки по квизу: ключ, привязка чата, поиск пользователя, ответ.

    python3 -m unittest tests.gitlab_release.test_release -v
"""

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))                                 # gitlab_classroom — пакетом, как в zip
sys.path.insert(0, str(REPO / 'terraform' / 'functions' / 'gitlab_release'))

import index  # noqa: E402
from gitlab_classroom.settings import Settings  # noqa: E402

SETTINGS = Settings(gitlab_url='https://gitlab.test', token='t', group='dl-ftiad', year='2027', github_token='')


class FakeGitLab:
    def __init__(self, users):
        self.users, self.queries = users, []

    def get_all(self, path, **params):
        self.queries.append((path, params))
        return [u for u in self.users if u['username'] == params.get('username')]


class Release(unittest.TestCase):
    def setUp(self):
        self.gl = FakeGitLab([{'username': 'ivanov', 'id': 7, 'name': 'Иван Иванов'}])
        self.released = []

        def fake_project(state, hw_name, user):
            self.released.append((hw_name, user['username']))
            return {'web_url': f'https://gitlab.test/dl-ftiad/2027/{user["username"]}/hw-{hw_name}'}, True

        self._project = index._release_project
        index._release_project = fake_project
        self.addCleanup(setattr, index, '_release_project', self._project)

    def configure(self, nick='ivanov'):
        index.configure(self.gl, SETTINGS, key='secret', hook_url='https://hook',
                        nick_of=lambda chat_id: nick if chat_id == '42' else None)

    def call(self, payload, key='secret'):
        headers = {'X-Release-Key': key} if key is not None else {}
        return index.handler({'httpMethod': 'POST', 'path': '/', 'headers': headers,
                              'body': json.dumps(payload)})

    def test_key_is_required(self):
        self.configure()
        self.assertEqual(self.call({'chat_id': '42', 'hw': 'mlp'}, key=None)['statusCode'], 401)
        self.assertEqual(self.call({'chat_id': '42', 'hw': 'mlp'}, key='wrong')['statusCode'], 401)
        self.assertEqual(self.released, [])

    def test_bad_requests(self):
        self.configure()
        self.assertEqual(self.call({'hw': 'mlp'})['statusCode'], 400)
        self.assertEqual(self.call({'chat_id': '42', 'hw': 'nope'})['statusCode'], 404)
        self.assertEqual(self.released, [])

    def test_unbound_chat_and_unknown_user(self):
        self.configure(nick=None)
        self.assertEqual(self.call({'chat_id': '42', 'hw': 'mlp'})['statusCode'], 404)
        self.configure(nick='ghost')
        res = self.call({'chat_id': '42', 'hw': 'mlp'})
        self.assertEqual(res['statusCode'], 404)
        self.assertIn('ghost', res['body'])
        self.assertEqual(self.released, [])

    def test_release_by_quiz(self):
        self.configure()
        res = self.call({'chat_id': '42', 'hw': 'hw-mlp'})
        self.assertEqual(res['statusCode'], 200)
        body = json.loads(res['body'])
        self.assertEqual(body, {'url': 'https://gitlab.test/dl-ftiad/2027/ivanov/hw-mlp', 'created': True, 'nick': 'ivanov'})
        self.assertEqual(self.released, [('mlp', 'ivanov')])
        self.assertEqual(self.gl.queries, [('/users', {'username': 'ivanov'})])


if __name__ == '__main__':
    unittest.main()
