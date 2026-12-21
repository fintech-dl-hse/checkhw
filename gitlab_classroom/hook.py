#!/usr/bin/env python3
"""Сообщает Яндекс Cloud Function, что джоб автопроверки завершён (after_script пайплайна студента).

В функцию уходят только идентификаторы: она сама ходит в GitLab и достаёт
оценку, времени и статус джоба, поэтому запрос ничего не доказывает и секрета
не требует. Функция не ответила — джоб просит студента перезапустить себя,
иначе оценка не попадёт в таблицу.

Адрес функции — переменная GRADE_HOOK_URL (групповая CI-переменная GitLab).
"""

import os
import sys
import time

import requests

ATTEMPTS = 3


def main():
    url = os.environ.get("GRADE_HOOK_URL", "").strip()
    payload = {key: os.environ.get(key, "") for key in
               ("CI_PROJECT_PATH", "CI_JOB_ID", "CI_PIPELINE_ID", "CI_COMMIT_SHA", "CI_JOB_STATUS")}
    if not payload["CI_JOB_ID"]:
        print("hook: вне пайплайна GitLab — ничего не отправляю")
        return 0
    if not url:
        print("hook: GRADE_HOOK_URL не задан — результат никуда не отправлен")
        return 0

    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = requests.post(url, json=payload, timeout=30)
            response.raise_for_status()
            print(f"hook: результат доставлен, ответ функции: {response.text[:200]}")
            return 0
        except requests.RequestException as e:
            print(f"hook: попытка {attempt} из {ATTEMPTS} не удалась: {e}")
            time.sleep(5 * attempt)

    print("hook: результат НЕ доставлен — функция недоступна. Перезапустите джоб (Retry), иначе оценка не попадёт в таблицу.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
