"""Выдача домашки студенту, решившему квиз темы (GitLab-класс).

Бот курса присылает POST {chat_id, hw} с общим ключом в заголовке X-Release-Key;
функция по привязке Telegram (таблица telegram_links) находит ник, поднимает
подгруппу потока и создаёт `dl-ftiad/<год>/<ник>/hw-<имя>` из эталона — та же
логика, что `gitlab-classroom release --student`, без обновления уже выданных.
Ответ: {url, created, nick}.

Ключ обязателен: функция публичная (боту нечем подписать запрос к Облаку), а без
ключа кто угодно мог бы выдавать репозитории за кого угодно. Ключ и токен GitLab
приходят из секрета Lockbox course-gitlab-2027 (RELEASE_KEY, GITLAB_TOKEN).
"""

import json
import os

from gitlab_classroom.gitlab_api import GitLab, GitLabError
from gitlab_classroom.settings import all_homeworks, load_homework, load_settings

STATE = {}


def _init():
    """В облаке — клиент GitLab из окружения; в тестах всё подменено через configure()."""
    if 'gl' not in STATE:
        settings = load_settings()
        STATE.update(settings=settings, gl=GitLab(settings.gitlab_url, settings.token),
                     key=os.environ.get('RELEASE_KEY', ''), hook_url=os.environ.get('GRADE_HOOK_URL', ''))
    return STATE


def configure(gl, settings, key='', hook_url='', nick_of=None):
    """Тесты: подменить клиент GitLab, ключ и поиск ника по чату."""
    STATE.clear()
    STATE.update(gl=gl, settings=settings, key=key, hook_url=hook_url,
                 nick_of=nick_of or (lambda chat_id: None))


def _nick_of(chat_id):
    """Ник GitLab, привязанный к чату Telegram (бот зовёт bind по личной ссылке студента)."""
    import ydb
    import ydb.iam

    driver = ydb.Driver(endpoint=os.environ['YDB_ENDPOINT'], database=os.environ['YDB_DATABASE'],
                        credentials=ydb.iam.MetadataUrlCredentials())
    driver.wait(fail_fast=True, timeout=5)
    result = ydb.QuerySessionPool(driver).execute_with_retries('''
        DECLARE $chat_id as UTF8;
        SELECT nick FROM telegram_links WHERE chat_id = $chat_id;
    ''', {'$chat_id': chat_id})
    rows = result[0].rows
    return rows[0].nick if rows else None


def release(payload, headers):
    state = _init()
    key = str(headers.get('x-release-key') or '')
    if not state['key'] or key != state['key']:
        return 401, {'error': 'нужен ключ выдачи'}
    chat_id = str(payload.get('chat_id') or '').strip()
    hw_name = str(payload.get('hw') or '').strip().removeprefix('hw-')
    if not chat_id or not hw_name:
        return 400, {'error': 'нужны chat_id и hw'}
    if hw_name not in all_homeworks():
        return 404, {'error': f'домашка {hw_name} не описана'}
    nick = state.get('nick_of', _nick_of)(chat_id)
    if nick is None:
        return 404, {'error': 'чат не привязан к GitLab: откройте личную ссылку бота из welcome-репозитория'}
    users = state['gl'].get_all('/users', username=nick)
    if not users:
        return 404, {'error': f'пользователь {nick} не найден в GitLab'}
    try:
        project, created = _release_project(state, hw_name, users[0])
    except GitLabError as e:
        print('gitlab:', e)
        return 502, {'error': 'GitLab не ответил, попробуйте позже'}
    return 200, {'url': project['web_url'], 'created': created, 'nick': nick}


def _release_project(state, hw_name, user):
    """Подгруппы потока + проект студента; отдельная функция, чтобы тесты подменяли её целиком."""
    from gitlab_classroom.cli import release_context, release_student

    gl, settings = state['gl'], state['settings']
    hw = load_homework(hw_name)
    source, actions, infra, root, hw_group = release_context(gl, settings, hw)
    year_group, _ = gl.ensure_subgroup(root['id'], settings.year, settings.year)
    return release_student(gl, settings, hw, year_group, hw_group, user, source, actions, infra, state['hook_url'])


def _response(status, payload):
    return {'statusCode': status,
            'headers': {'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store'},
            'body': json.dumps(payload, ensure_ascii=False)}


def handler(event, context=None):
    try:
        payload = json.loads(event.get('body') or '{}')
    except ValueError:
        return _response(400, {'error': 'invalid json'})
    headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
    status, body = release(payload, headers)
    return _response(status, body)
