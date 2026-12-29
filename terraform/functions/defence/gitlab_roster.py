"""Ростер потока — гости корневой группы GitLab: {<ник>: <имя>}.

Единственный источник правды о студентах — членство в GitLab-классе: кто стал
гостем `dl-ftiad`, тот и в таблице, отдельный список студентов хранить негде.
Функции не ходят в GitLab на каждый холодный старт: список один раз снимается
в таблицу `roster` в YDB (`replace_roster`, функция roster-sync-tf, вызывается
руками перед стартом курса и когда появляются поздние студенты), а читают
`read_roster`. Попадает в zip функций results2027, telegram_notify, defence и
roster_sync.

Переменные окружения:
    ROSTER        JSON {"<ник>": "ФИО"} — локальный запуск и тесты, тогда GitLab и YDB не нужны
    GITLAB_TOKEN  токен с правом читать участников группы (только для синхронизации)
    GITLAB_URL    https://git.cs.hse.ru
    GITLAB_GROUP  dl-ftiad
    ROSTER_EXTRA  ники через запятую, кто не гость, но должен получить ссылки и уведомления
                  (Дмитрий — Owner группы, домашки делает как тестовый студент)
"""

import json
import os

import requests

GUEST = 10


def from_env():
    raw = (os.environ.get('ROSTER') or '').strip()
    return {str(k): str(v) for k, v in json.loads(raw).items()} if raw else None


def load_roster(timeout=15):
    """{ник: имя}; если ROSTER задан — из него, иначе из GitLab. Пусто без токена."""
    env = from_env()
    if env is not None:
        return env
    token = (os.environ.get('GITLAB_TOKEN') or '').strip()
    if not token:
        return {}
    base = (os.environ.get('GITLAB_URL') or 'https://git.cs.hse.ru').rstrip('/')
    group = os.environ.get('GITLAB_GROUP') or 'dl-ftiad'
    extra = {u.strip() for u in os.environ.get('ROSTER_EXTRA', '').split(',') if u.strip()}
    headers = {'PRIVATE-TOKEN': token}
    group_id = requests.get(f'{base}/api/v4/groups/{group}', headers=headers, timeout=timeout).json()['id']
    roster = {}
    page = 1
    while page:
        r = requests.get(f'{base}/api/v4/groups/{group_id}/members/all', headers=headers,
                         params={'per_page': 100, 'page': page}, timeout=timeout)
        r.raise_for_status()
        for m in r.json():
            if (m['access_level'] == GUEST or m['username'] in extra) and not m.get('bot') and 'bot' not in m['username']:
                roster[m['username']] = (m.get('name') or '').strip() or m['username']
        page = int(r.headers.get('X-Next-Page') or 0)
    return roster


ROSTER_SCHEMA = 'CREATE TABLE IF NOT EXISTS roster (nick Utf8, name Utf8, PRIMARY KEY (nick));'


def read_roster(pool):
    """{ник: имя} из таблицы roster в YDB — снимок гостей группы на момент синхронизации."""
    pool.execute_with_retries(ROSTER_SCHEMA)
    result = pool.execute_with_retries('SELECT nick, name FROM roster')
    return {r.nick: r.name for r in result[0].rows}


def replace_roster(pool, roster):
    """Синхронизация: таблица становится ровно тем, что сейчас в GitLab. Возвращает размер."""
    pool.execute_with_retries(ROSTER_SCHEMA)
    pool.execute_with_retries('DELETE FROM roster')
    for nick, name in roster.items():
        pool.execute_with_retries('''
            DECLARE $nick as UTF8;
            DECLARE $name as UTF8;
            UPSERT INTO roster (nick, name) VALUES ($nick, $name);
        ''', {'$nick': nick, '$name': name})
    return len(roster)
