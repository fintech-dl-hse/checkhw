"""Персональная ссылка бота для уведомлений: t.me/<бот>?start=<hash>.

Hash — усечение HMAC-SHA256 от ника студента с общим ключом: тот же ник при том же
ключе всегда даёт ту же ссылку, поэтому `welcome` можно перезапускать, а облачная
функция, зная ключ и ростер, находит студента по hash без своей таблицы.
"""

import base64
import hashlib
import hmac
import os

HASH_LEN = 16


def link_key():
    key = os.environ.get("FINTECH_DL_COURSE_TELEGRAM_LINK_KEY", "").strip()
    if not key:
        raise SystemExit(
            "Нет ключа ссылок: задайте FINTECH_DL_COURSE_TELEGRAM_LINK_KEY "
            "(openssl rand -base64 32; тот же ключ — в секрете функции уведомлений)"
        )
    return key.encode("utf-8")


def link_hash(nick, key):
    """Короткая неперегадываемая строка для ника: одинаковая для одинаковых входов."""
    digest = hmac.new(key if isinstance(key, bytes) else key.encode("utf-8"), nick.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").replace("=", "")[:HASH_LEN]


def bot_username():
    return os.environ.get("TELEGRAM_BOT_USERNAME", "fintech_dl_hse_bot").strip().lstrip("@")


def bot_link(nick, key):
    return f"https://t.me/{bot_username()}?start={link_hash(nick, key)}"


def welcome_readme(nick, key):
    link = bot_link(nick, key)
    return f"""# Привет!

Этот репозиторий — личный: кроме вас, его видят только организаторы курса.
Здесь нет задания, он нужен ради одной ссылки.

## Уведомления об оценках

Чтобы получать в Telegram результат автогрейдера и оценку за защиту, откройте
ссылку в своём аккаунте Telegram и нажмите «Начать»:

{link}

Ссылка личная: кто открыл её своим аккаунтом, тому и приходят уведомления.
Если открыли не с того аккаунта — просто откройте ссылкой с нужного, привязка заменится.

Домашки появляются рядом, в `hw-<имя>` этого же пространства имён.
"""
