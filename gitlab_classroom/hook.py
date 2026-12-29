#!/usr/bin/env python3
"""Сообщает Яндекс Cloud Function, что джоб автопроверки завершён (after_script пайплайна студента).

В функцию уходят только идентификаторы: она сама ходит в GitLab и достаёт
оценку, время и статус джоба, поэтому запрос ничего не доказывает и секрета
не требует. Адрес функции — переменная GRADE_HOOK_URL (групповая CI-переменная).

Код возврата after_script не влияет на статус джоба: недоставленная оценка не
окрасит джоб в красный. Поэтому след доставки пишется в hook.json — артефакт
джоба, он собирается и после after_script. Джоб остаётся зелёным намеренно:
красный джоб функция оценок должна игнорировать, а оценка-то посчитана.
"""

import json
import os
import sys
import time
from pathlib import Path

import requests

ATTEMPTS = 3
RESULT_FILE = Path("hook.json")


def deliver(url, payload):
    """Возвращает (получилось, число попыток, текст последней ошибки)."""
    last = "функция не вызвана"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = requests.post(url, json=payload, timeout=30)
            response.raise_for_status()
            print(f"hook: результат доставлен, ответ функции: {response.text[:200]}")
            if '"deferred": true' in response.text.replace("'", '"').replace(" ", ""):
                print("hook: джоб ещё идёт, GitLab отдаёт лог без последней секции — оценка придёт "
                      "из webhook джоба, когда он завершится")
            return True, attempt, None
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
            print(f"hook: попытка {attempt} из {ATTEMPTS} не удалась: {last}")
            time.sleep(5 * attempt)
    return False, ATTEMPTS, last


def main():
    url = os.environ.get("GRADE_HOOK_URL", "").strip()
    payload = {key: os.environ.get(key, "") for key in
               ("CI_PROJECT_PATH", "CI_JOB_ID", "CI_PIPELINE_ID", "CI_COMMIT_SHA", "CI_JOB_STATUS")}
    result = {"payload": payload, "delivered": False, "attempts": 0, "error": None}
    if not payload["CI_JOB_ID"]:
        result["error"] = "вне пайплайна GitLab"
        print(f"hook: {result['error']} — ничего не отправляю")
    elif not url:
        result["error"] = "GRADE_HOOK_URL не задан"
        print(f"hook: {result['error']} — результат никуда не отправлен")
    else:
        result["delivered"], result["attempts"], result["error"] = deliver(url, payload)
        if not result["delivered"]:
            print("hook: результат НЕ доставлен — функция недоступна. "
                  "Перезапустите джоб (Retry), иначе оценка не попадёт в таблицу.")
    RESULT_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["delivered"] else 1


if __name__ == "__main__":
    sys.exit(main())
