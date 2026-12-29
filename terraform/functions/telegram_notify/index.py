"""Telegram уведомления студенту (Yandex Cloud Function).

handler_bind    POST/GET {hash, chat_id} — бот зовёт её, когда студент открыл
                t.me/<бот>?start=<hash>; hash = HMAC(ник) от общего ключа, студент
                ищется по ростеру (гости группы в GitLab), привязка пишется в `telegram_links`
handler_queue  GET — неотправленные строки `notifications` студентам с привязкой,
                [{nick, id, chat_id, text}]; их разбирает бот курса и шлёт сам:
                из Yandex Cloud в Telegram хода нет, токен бота облаку не нужен
handler_ack    POST {sent: [{nick, id}], failed: [{nick, id}]} — что бот доставил;
                неудача — попытка +1, после MAX_ATTEMPTS строка не выдаётся
handler_grades GET/POST {chat_id} — оценки и накоп студента, привязанного к этому
               чату (то, что показывает results2027, одним JSON)

Хеш в ссылке — сам по себе пропуск: кто его открыл своим аккаунтом, тому и
приходят уведомления; отдельного секрета на входе не нужно.
"""

import base64
import hashlib
import hmac
import json
import os
import threading

import requests

from gitlab_roster import load_roster
from notify import SCHEMA as NOTIFY_SCHEMA

STATE = {}
MAX_ATTEMPTS = 20

SCHEMA = '''
CREATE TABLE IF NOT EXISTS telegram_links (
    nick Utf8,
    chat_id Utf8,
    linked_at Datetime,
    PRIMARY KEY (nick)
);
'''


def link_hash(nick, key):
    """Ровно то же, что gitlab_classroom.links.link_hash."""
    digest = hmac.new(key.encode('utf-8'), nick.encode('utf-8'), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode('ascii').replace('=', '')[:16]


def find_nick(hash_, roster, key):
    for nick in roster:
        if hmac.compare_digest(link_hash(nick, key), hash_):
            return nick
    return None


class MemoryDb:
    def __init__(self):
        self._lock = threading.Lock()
        self.links = {}     # nick -> chat_id
        self.pending = []   # dicts: nick, id, text, attempts, last_error, sent_at

    def link(self, nick, chat_id):
        with self._lock:
            self.links[nick] = chat_id

    def unsent(self):
        with self._lock:
            return [dict(p) for p in self.pending if p.get('sent_at') is None]

    def chat_id(self, nick):
        return self.links.get(nick)

    def nick_of(self, chat_id):
        return next((n for n, c in self.links.items() if c == chat_id), None)

    def mark(self, item, sent=False, error=None):
        with self._lock:
            for p in self.pending:
                if p['id'] == item['id'] and p['nick'] == item['nick']:
                    if sent:
                        p['sent_at'] = 'now'
                    else:
                        p['attempts'] += 1
                        p['last_error'] = error


class YdbDb:
    def __init__(self, pool):
        self.pool = pool

    def link(self, nick, chat_id):
        self.pool.execute_with_retries('''
            DECLARE $nick as UTF8;
            DECLARE $chat_id as UTF8;
            UPSERT INTO telegram_links (nick, chat_id, linked_at) VALUES ($nick, $chat_id, CurrentUtcDatetime());
        ''', {'$nick': nick, '$chat_id': chat_id})

    def unsent(self):
        result = self.pool.execute_with_retries('SELECT nick, id, text, attempts FROM notifications WHERE sent_at IS NULL')
        return [{'nick': r.nick, 'id': r.id, 'text': r.text, 'attempts': int(r.attempts)} for r in result[0].rows]

    def _update(self, item, sets, params):
        self.pool.execute_with_retries(f'''
            DECLARE $nick as UTF8;
            DECLARE $id as UTF8;
            UPDATE notifications SET {sets} WHERE nick = $nick AND id = $id;
        ''', {'$nick': item['nick'], '$id': item['id'], **params})

    def mark(self, item, sent=False, error=None):
        if sent:
            self._update(item, 'sent_at = CurrentUtcDatetime()', {})
        else:
            self._update(item, 'attempts = attempts + 1, last_error = $err', {'$err': error})

    def chat_id(self, nick):
        result = self.pool.execute_with_retries('''
            DECLARE $nick as UTF8;
            SELECT chat_id FROM telegram_links WHERE nick = $nick;
        ''', {'$nick': nick})
        rows = result[0].rows
        return rows[0].chat_id if rows else None

    def nick_of(self, chat_id):
        result = self.pool.execute_with_retries('''
            DECLARE $chat_id as UTF8;
            SELECT nick FROM telegram_links WHERE chat_id = $chat_id;
        ''', {'$chat_id': chat_id})
        rows = result[0].rows
        return rows[0].nick if rows else None


def _roster():
    """Ростер из GitLab; недоступен — ошибка 503, ссылку всё равно некуда искать."""
    try:
        return load_roster()
    except requests.RequestException as e:
        print('roster unavailable:', type(e).__name__)
        return None


def _init():
    """Локально/в тестах всё уже подменено через configure(); в облаке — свой пул YDB."""
    if 'db' not in STATE:
        import ydb
        import ydb.iam

        driver = ydb.Driver(endpoint=os.environ['YDB_ENDPOINT'], database=os.environ['YDB_DATABASE'],
                            credentials=ydb.iam.MetadataUrlCredentials())
        driver.wait(fail_fast=True, timeout=5)
        pool = ydb.QuerySessionPool(driver)
        for statement in filter(None, (SCHEMA + NOTIFY_SCHEMA).split(';')):
            pool.execute_with_retries(statement)
        configure(YdbDb(pool), None, os.environ.get('TELEGRAM_LINK_KEY') or '')
    return STATE


def configure(db, roster, key):
    """Тесты и локальный запуск: подменить хранилище, ростер и ключ (roster=None → GitLab)."""
    STATE.clear()
    STATE.update(db=db, roster=roster, key=key)


def bind(payload):
    hash_ = str(payload.get('hash') or '').strip()
    chat_id = str(payload.get('chat_id') or '').strip()
    if not hash_ or not chat_id:
        return 400, {'error': 'нужны hash и chat_id'}
    state = _init()
    if not state['key']:
        return 500, {'error': 'TELEGRAM_LINK_KEY не задан'}
    roster = state['roster'] if state['roster'] is not None else _roster()
    if roster is None:
        return 503, {'error': 'GitLab недоступен, попробуйте позже'}
    nick = find_nick(hash_, roster, state['key'])
    if nick is None:
        return 404, {'error': 'ссылка не опознана'}
    state['db'].link(nick, chat_id)
    return 200, {'nick': nick, 'fio': roster.get(nick, '')}


def queue():
    """Для бота: что можно доставить — неотправленные строки студентов с привязкой."""
    state = _init()
    items = []
    for item in state['db'].unsent():
        if item['attempts'] >= MAX_ATTEMPTS:
            continue
        chat_id = state['db'].chat_id(item['nick'])
        if chat_id:
            items.append({'nick': item['nick'], 'id': item['id'], 'chat_id': chat_id, 'text': item['text']})
    return 200, {'items': items}


def ack(payload):
    """Бот отчитался: sent — доставлено, failed — Telegram отказался (попытка +1)."""
    state = _init()
    keys = lambda group: {(str(x.get('nick')), str(x.get('id'))) for x in (payload.get(group) or []) if isinstance(x, dict)}
    sent, failed = keys('sent'), keys('failed')
    marked = 0
    for item in state['db'].unsent():
        if item['attempts'] >= MAX_ATTEMPTS:
            continue
        if (item['nick'], item['id']) in sent:
            state['db'].mark(item, sent=True)
            marked += 1
        elif (item['nick'], item['id']) in failed:
            state['db'].mark(item, error='Telegram отказался')
            marked += 1
    return 200, {'marked': marked}


def _json(status, body):
    return {'statusCode': status, 'headers': {'Content-Type': 'application/json; charset=utf-8'},
            'body': json.dumps(body, ensure_ascii=False)}


def handler_bind(event, context=None):
    """HTTP-вызов бота: {hash, chat_id} → ник студента и привязка чата."""
    try:
        payload = json.loads(event.get('body') or '{}')
    except ValueError:
        payload = {}
    if isinstance(payload, dict):
        payload.update({k: v for k, v in (event.get('queryStringParameters') or {}).items() if v is not None})
    return _json(*bind(payload))


def handler_queue(event=None, context=None):
    return _json(*queue())


def handler_ack(event, context=None):
    try:
        payload = json.loads(event.get('body') or '{}')
    except ValueError:
        payload = {}
    return _json(*ack(payload))


def grades_for(state, chat_id, sources=None):
    """Оценки студента, привязанного к чату: тот же расчёт, что на странице результатов.

    `sources` — готовые {homeworks, store, runs} для тестов; иначе всё читается из YDB.
    """
    nick = state['db'].nick_of(chat_id)
    if nick is None:
        return 404, {'error': 'чат не привязан'}
    from results import build

    if state['roster'] is None:
        roster = _roster()
        if roster is None:
            return 503, {'error': 'GitLab недоступен, попробуйте позже'}
        state['roster'] = roster

    if sources is None:
        from autograder import load_homeworks, load_runs
        from store import make_store
        sources = {'homeworks': load_homeworks(), 'store': make_store(), 'runs': load_runs()}
    sub = {**sources, 'roster': state['roster']}
    rows, regular, bonus = build(sub)
    row = next((r for r in rows if r['nick'] == nick), None)
    return 200, {'nick': nick, 'fio': state['roster'].get(nick, ''), 'total': row['total'] if row else 0,
                 'regular': [{'name': n, **(row['hw'].get(n) or {'final': None, 'open': False})} for n in regular],
                 'bonus': [{'name': n, **(row['hw'].get(n) or {'final': None, 'open': False})} for n in bonus]}


def handler_grades(event, context=None):
    try:
        payload = json.loads(event.get('body') or '{}')
    except ValueError:
        payload = {}
    payload.update({k: v for k, v in (event.get('queryStringParameters') or {}).items()})
    chat_id = str(payload.get('chat_id') or '').strip()
    if not chat_id:
        status, body = 400, {'error': 'нужен chat_id'}
    else:
        status, body = grades_for(_init(), chat_id, STATE.get('sources'))
    return _json(status, body)
