"""Разовая синхронизация ростера: гости dl-ftiad в GitLab → таблица roster в YDB.

Вызывается руками, без таймера — перед стартом курса и когда появились поздние
студенты (после `gitlab-classroom welcome --all --apply`):

    curl -X POST -H "X-Gitlab-Token: $FINTECH_DL_COURSE_GITLAB_OWNER_TOKEN" \
        https://functions.yandexcloud.net/<id roster-sync-tf>
    → {"synced": 63}

Функции results2027, defence и telegram_notify читают таблицу и в GitLab не ходят.
"""

import json
import os

import gitlab_roster


def handler(event, context=None):
    headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
    if headers.get('x-gitlab-token') != (os.environ.get('GITLAB_TOKEN') or ''):
        return {'statusCode': 403, 'headers': {'Content-Type': 'application/json'}, 'body': '{"error": "forbidden"}'}
    import ydb
    import ydb.iam

    driver = ydb.Driver(endpoint=os.environ['YDB_ENDPOINT'], database=os.environ['YDB_DATABASE'],
                        credentials=ydb.iam.MetadataUrlCredentials())
    driver.wait(fail_fast=True, timeout=5)
    pool = ydb.QuerySessionPool(driver)
    synced = gitlab_roster.replace_roster(pool, gitlab_roster.load_roster())
    return {'statusCode': 200, 'headers': {'Content-Type': 'application/json; charset=utf-8'},
            'body': json.dumps({'synced': synced}, ensure_ascii=False)}
