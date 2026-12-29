"""Ростер потока — гости корневой группы GitLab: {<ник>: <имя>}.

Единственный источник правды о студентах — членство в GitLab-классе: кто стал
гостем `dl-ftiad`, тот и в таблице, отдельный список студентов хранить негде.
Попадает в zip функций results2027, telegram_notify и defence.

Переменные окружения:
    ROSTER        JSON {"<ник>": "ФИО"} — локальный запуск и тесты, тогда GitLab не нужен
    GITLAB_TOKEN  токен с правом читать участников группы
    GITLAB_URL    https://git.cs.hse.ru
    GITLAB_GROUP  dl-ftiad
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
    headers = {'PRIVATE-TOKEN': token}
    group_id = requests.get(f'{base}/api/v4/groups/{group}', headers=headers, timeout=timeout).json()['id']
    roster = {}
    page = 1
    while page:
        r = requests.get(f'{base}/api/v4/groups/{group_id}/members/all', headers=headers,
                         params={'per_page': 100, 'page': page}, timeout=timeout)
        r.raise_for_status()
        for m in r.json():
            if m['access_level'] == GUEST and not m.get('bot') and 'bot' not in m['username']:
                roster[m['username']] = (m.get('name') or '').strip() or m['username']
        page = int(r.headers.get('X-Next-Page') or 0)
    return roster
