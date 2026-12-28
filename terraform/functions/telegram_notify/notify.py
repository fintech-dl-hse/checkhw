"""Очередь уведомлений студенту (YDB), общая для приёмника хука и страницы защит.

Одна функция-помощник: положить строку в таблицу `notifications`; разбирает её
таймер функции telegram_notify (index.handler_drain), когда у студента есть
привязанный Telegram. Этот файл входит в три zip: telegram_notify, gitlab_grade_hook
и defence — поэтому без зависимостей кроме requests, которого тут тоже нет.
"""

import os
import time
import uuid

SCHEMA = '''
CREATE TABLE IF NOT EXISTS notifications (
    nick Utf8,
    id Utf8,
    text Utf8,
    created_at Datetime,
    sent_at Optional<Datetime>,
    attempts Uint64,
    last_error Optional<Utf8>,
    PRIMARY KEY (nick, id)
);
'''


class MemoryNotifier:
    """Локально и в тестах: список того, что должны были отправить."""

    def __init__(self):
        self.sent = []  # (nick, text)

    def enqueue(self, nick, text):
        self.sent.append((nick, text))


class YdbNotifier:
    def __init__(self, pool):
        self.pool = pool

    def enqueue(self, nick, text):
        self.pool.execute_with_retries('''
            DECLARE $nick as UTF8;
            DECLARE $id as UTF8;
            DECLARE $text as UTF8;

            UPSERT INTO notifications (nick, id, text, created_at, attempts)
            VALUES ($nick, $id, $text, CurrentUtcDatetime(), 0);
        ''', {'$nick': nick, '$id': uuid.uuid4().hex, '$text': text})


def make_notifier(local_flag='DEFENCE_LOCAL', pool=None):
    """`local_flag`=1 → в памяти; иначе пул YDB (данный или свой), схема применяется при старте."""
    if pool is None and os.getenv(local_flag) == '1':
        return MemoryNotifier()
    if pool is None:
        import ydb
        import ydb.iam

        driver = ydb.Driver(endpoint=os.getenv('YDB_ENDPOINT'), database=os.getenv('YDB_DATABASE'),
                            credentials=ydb.iam.MetadataUrlCredentials())
        driver.wait(fail_fast=True, timeout=5)
        pool = ydb.QuerySessionPool(driver)
    for statement in filter(None, SCHEMA.split(';')):
        pool.execute_with_retries(statement)
    return YdbNotifier(pool)


def grade_text(hw, score, maximum):
    """Что пишет студенту автогрейдер: оценка на исходной шкале домашки."""
    return f'Автогрейдер, домашка {hw}: {score:g}/{maximum:g} — это ваш лучший результат на сейчас.'


def defence_text(hw, score, comment):
    text = f'Оценка за защиту домашки {hw}: {score:g}/10.'
    if comment:
        text += f'\n\nКомментарий ассистента: {comment}'
    return text
