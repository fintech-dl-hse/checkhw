"""Defence grades page for assistants (Yandex Cloud Function, HTTP).

GET  /?token=...        sets the session cookie, redirects to /
GET  /                  redirect to the assistant's first homework
GET  /hw/<name>         page for one homework
GET  /api/hw/<name>     its table as JSON
POST /api/grade         {hw, nick, score, comment, rev}

The token in the link only says who the assistant is; any assistant may grade
any homework.
"""

import base64
import json
import os

import requests

from autograder import load_homeworks, load_runs
import gitlab_roster
from notify import defence_text, make_notifier
from page import error_page, page
from store import Conflict, ValidationError, final_grade, load_assistants, make_store, score_ceiling, validate_grade

COOKIE = 'defence_token'

_state = None


def load_roster(pool=None):
    """Ник -> имя из таблицы roster в YDB (снимок гостей dl-ftiad, см. gitlab_roster); локально — из ROSTER."""
    env = gitlab_roster.from_env()
    if env is not None:
        return env
    if pool is None:
        return {}
    try:
        return gitlab_roster.read_roster(pool)
    except Exception as e:  # ydb raises its own types; a missing roster must not kill the page
        print('roster unavailable:', type(e).__name__)
        return {}


def _init():
    global _state
    if _state is None:
        _state = {
            'assistants': load_assistants(),
            'homeworks': load_homeworks(),
            'store': make_store(),
            'runs': load_runs(),
            'roster': {},
            'notifier': None,  # set below, once the store exists
        }
        _state['roster'] = load_roster(getattr(_state['store'], 'pool', None))
        _state['notifier'] = make_notifier('DEFENCE_LOCAL', pool=getattr(_state['store'], 'pool', None))
    return _state


class Request:
    def __init__(self, event):
        headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
        self.method = event.get('httpMethod', 'GET')
        self.path = event.get('path') or (event.get('requestContext', {}).get('http', {}) or {}).get('path', '/')
        self.query = event.get('queryStringParameters') or {}
        self.headers = headers
        self.cookies = {}
        for part in headers.get('cookie', '').split(';'):
            if '=' in part:
                k, v = part.strip().split('=', 1)
                self.cookies[k] = v
        self.body = event.get('body') or ''
        if event.get('isBase64Encoded') and self.body:
            self.body = base64.b64decode(self.body).decode('utf-8')


def _response(status, body, content_type='text/html; charset=utf-8', extra=None):
    return {
        'statusCode': status,
        'headers': {'Content-Type': content_type, 'Cache-Control': 'no-store', **(extra or {})},
        'body': body,
    }


def _json(status, payload):
    return _response(status, json.dumps(payload, ensure_ascii=False), 'application/json; charset=utf-8')


def _redirect(location, extra=None):
    return _response(302, '', extra={'Location': location, **(extra or {})})


def _assistant_for(req, state):
    token = req.cookies.get(COOKIE)
    return token, state['assistants'].get(token)


def _table_rows(state, name):
    hw = state['homeworks'][name]
    auto = state['runs'].table(name, hw['deadline'], hw['max_points'])
    grades = state['store'].grades(name)
    rows = []
    for nick in sorted(set(auto) | set(grades) | set(state['roster'])):
        a = auto.get(nick) or {'admission': None, 'best': None, 'runs': 0}
        grade = grades.get(nick)
        rows.append({
            'nick': nick,
            'fio': state['roster'].get(nick),
            'admission': a['admission'],
            'best': a['best'],
            'runs': a['runs'],
            'admitted': a['admission'] is not None,
            'ceiling': score_ceiling(hw, a['admission'], a['best']),
            'auto_only': final_grade(hw, a['best'], None, a['admission'] is not None),
            'final': final_grade(hw, a['best'], grade['score'] if grade else None, a['admission'] is not None),
            'grade': grade,
        })
    return rows


class BadScore(Exception):
    pass


def _parse_score(value):
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        raise BadScore()


def handler(event, context=None):
    state = _init()
    req = Request(event)
    token, assistant = _assistant_for(req, state)
    path = req.path.rstrip('/') or '/'

    # The link an assistant opens once: exchange the token for a cookie.
    if req.method == 'GET' and path == '/' and req.query.get('token'):
        if req.query['token'] not in state['assistants']:
            return _response(403, error_page('Ссылка недействительна'))
        return _redirect('/', {
            'Set-Cookie': f'{COOKIE}={req.query["token"]}; HttpOnly; Secure; SameSite=Lax; Max-Age=15768000; Path=/',
        })

    if not assistant:
        return _response(401, error_page('Откройте страницу по личной ссылке из чата'))

    if req.method == 'GET':
        if path == '/':
            # Первая домашка с защитой (автогрейдерные страницы только для просмотра).
            first = next((n for n, hw in state['homeworks'].items() if hw.get('grading') != 'autograder'),
                         next(iter(state['homeworks']), None))
            return _redirect(f'/hw/{first}') if first else _response(403, error_page('Домашки ещё не объявлены'))
        if path.startswith('/hw/'):
            name, _, nick = path[4:].partition('/')
            if name not in state['homeworks']:
                return _response(404, error_page('Нет такой домашки'))
            if nick and state['homeworks'][name].get('grading') == 'autograder':
                return _response(404, error_page('У этой домашки нет защиты'))
            return _response(200, page(name, assistant, state['homeworks'], focus=nick or None))
        if path.startswith('/api/hw/'):
            name = path[8:]
            if name not in state['homeworks']:
                return _json(404, {'error': 'нет такой домашки'})
            return _json(200, {'hw': name, 'rows': _table_rows(state, name)})
        return _response(404, error_page('Нет такой страницы'))

    if req.method == 'POST' and path == '/api/grade':
        try:
            payload = json.loads(req.body)
        except ValueError:
            return _json(400, {'error': 'invalid json'})
        name = str(payload.get('hw', ''))
        nick = str(payload.get('nick', ''))
        if name not in state['homeworks']:
            return _json(404, {'error': 'нет такой домашки'})
        try:
            rev = int(payload.get('rev', 0))
        except (TypeError, ValueError):
            return _json(400, {'error': 'bad rev'})
        hw = state['homeworks'].get(name)
        row_auto = state['runs'].table(name, hw['deadline'], hw['max_points']).get(nick) if hw else None
        admission = row_auto['admission'] if row_auto else None
        if hw.get('grading') == 'autograder':
            return _json(403, {'error': 'эта домашка оценивается только автогрейдером'})
        best = row_auto['best'] if row_auto else None
        try:
            score, comment = validate_grade(_parse_score(payload.get('score')), payload.get('comment'),
                                            score_ceiling(hw, admission, best), admission is not None)
        except (ValidationError, BadScore) as e:
            return _json(422, {'error': str(e) if isinstance(e, ValidationError) else 'оценка должна быть числом'})
        try:
            record = state['store'].set_grade(name, nick, score, comment, assistant['name'], rev)
        except Conflict as e:
            return _json(409, {'error': 'оценку уже изменил кто-то другой', 'current': e.current})
        state['notifier'].enqueue(nick, defence_text(name, score, comment))
        row = next(r for r in _table_rows(state, name) if r['nick'] == nick)
        return _json(200, {'ok': True, 'row': row, 'grade': record})

    return _response(405, error_page('Метод не поддерживается'))
