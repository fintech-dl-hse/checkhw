#!/usr/bin/env python3
"""Run the defence grades page locally, without Yandex Cloud.

Serves `terraform/functions/defence` on http://localhost:8765 with in-memory
grades and made-up autograder runs, and the results page under /results. Opening links:

    http://localhost:8765/?token=vadim-demo   (mlp, weight-init)
    http://localhost:8765/?token=semyon-demo  (optimization)
    http://localhost:8765/results             (public results table; /results?d=1 — detailed)

The deadlines are shifted so that one homework is already in its defence week.
"""

import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUNC = ROOT / 'terraform' / 'functions' / 'defence'
sys.path.insert(0, str(FUNC))
# notify.py rides in every zip; locally it is a sibling directory, whose index.py must not shadow ours
sys.path.insert(0, str(FUNC.parent / 'telegram_notify'))
import notify  # noqa: E402,F401
sys.path.pop(0)

ASSISTANTS = {
    'vadim-demo': {'name': 'Вадим', 'homeworks': ['mlp', 'weight-init']},
    'semyon-demo': {'name': 'Семён', 'homeworks': ['optimization']},
}

NAMES = [
    ('Александров Артём', 'asandrov'), ('Белова Полина', 'pbelova'), ('Власов Глеб', 'gvlasov'),
    ('Громова Дарья', 'dgromova'), ('Дмитриев Илья', 'idmitriev'), ('Ершова Анна', 'aershova'),
    ('Жуков Кирилл', 'kzhukov'), ('Захарова Мария', 'mzakharova'), ('Иванов Никита', 'nivanov'),
    ('Киселёва Софья', 'skiseleva'), ('Лебедев Олег', 'olebedev'), ('Морозова Вера', 'vmorozova'),
    ('Новиков Павел', 'pnovikov'), ('Орлова Ева', 'eorlova'), ('Петров Тимур', 'tpetrov'),
    ('Романова Алиса', 'aromanova'), ('Соколов Даниил', 'dsokolov'), ('Фёдорова Юля', 'yfedorova'),
]


def homeworks():
    meta = json.loads((ROOT / 'terraform' / 'functions' / 'grades' / 'hw-meta.json').read_text(encoding='utf-8'))
    now = datetime.now(timezone.utc)
    shifts = {'hw-mlp': timedelta(days=-3), 'hw-weight-init': timedelta(days=10), 'hw-optimization': timedelta(days=17)}
    out = []
    for item in meta:
        if item['id'] not in shifts:
            continue
        deadline = (now + shifts[item['id']]).replace(hour=23, minute=59, second=59, microsecond=0)
        extra = {'grading': 'autograder'} if item['id'] == 'hw-weight-init' else {}   # one homework without a defence, for demo
        out.append({'id': item['id'], 'deadline': deadline.isoformat(), 'max_points': item['max_points'], **extra})
    return out


def runs():
    """Made-up runs for each homework: a spread of on-time, late, failed and missing."""
    rng = random.Random(7)
    now = datetime.now(timezone.utc)
    out = {}
    for hw, days in [('mlp', -3), ('weight-init', 10), ('optimization', 17)]:
        deadline = (now + timedelta(days=days)).replace(hour=23, minute=59, second=59, microsecond=0)
        for i, (_, nick) in enumerate(NAMES):
            hist = []
            if i % 11 == 10:
                pass  # never submitted
            elif i % 9 == 8:
                hist.append({'at': (deadline - timedelta(days=2)).isoformat(), 'score': None})  # failed pipeline
            elif i % 7 == 6:
                hist.append({'at': (deadline - timedelta(days=1)).isoformat(), 'score': 0})  # zero before the deadline
                hist.append({'at': (deadline + timedelta(hours=5)).isoformat(), 'score': 100})  # late full score
            else:
                first = rng.choice([30, 50, 60, 70, 80, 90, 100])
                hist.append({'at': (deadline - timedelta(days=rng.randint(1, 9))).isoformat(), 'score': first})
                if rng.random() < 0.35:
                    hist.append({'at': (deadline - timedelta(hours=rng.randint(2, 40))).isoformat(),
                                 'score': min(100, first + rng.choice([10, 20]))})
                if rng.random() < 0.15:
                    hist.append({'at': (deadline + timedelta(days=1)).isoformat(), 'score': 100})
            if hist:
                out[(hw, nick)] = hist
    return out


def configure():
    os.environ['DEFENCE_LOCAL'] = '1'
    os.environ['ASSISTANT_TOKENS'] = json.dumps(ASSISTANTS, ensure_ascii=False)
    os.environ['HOMEWORKS'] = json.dumps(homeworks())
    os.environ['ROSTER'] = json.dumps(dict(zip([n for _, n in NAMES], [f for f, _ in NAMES])), ensure_ascii=False)
    import autograder
    autograder._LOCAL_RUNS = autograder.MemoryRuns(runs())


def _unquote(s):
    """`+` as space and %XX as bytes, UTF-8 — enough for the token links."""
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == '+':
            out.append(0x20)
        elif c == '%' and i + 2 < len(s):
            out.append(int(s[i + 1:i + 3], 16))
            i += 2
        else:
            out.extend(c.encode('utf-8'))
        i += 1
    return out.decode('utf-8')


def seed(store):
    """A few grades already in, so the page has graded rows to show."""
    store.set_grade('mlp', 'dsokolov', 9.5, 'Мелкая неточность в ответе про нормализацию', 'Вадим', 0)
    store.set_grade('mlp', 'pbelova', 7.5, 'Путался в производных сложной функции', 'Вадим', 0)
    store.set_grade('mlp', 'gvlasov', 4, 'Не объяснил, зачем нужен bias', 'Вадим', 0)


class Handler(BaseHTTPRequestHandler):
    def _handle(self):
        length = int(self.headers.get('Content-Length') or 0)
        path, _, query = self.path.partition('?')
        params = {}
        for pair in query.split('&'):
            if '=' in pair:
                k, v = pair.split('=', 1)
                params[_unquote(k)] = _unquote(v)
        event = {
            'httpMethod': self.command,
            'path': path,
            'queryStringParameters': params,
            'headers': dict(self.headers.items()),
            'body': self.rfile.read(length).decode('utf-8') if length else '',
            'isBase64Encoded': False,
        }
        if path.startswith('/results'):
            event['path'] = path[len('/results'):] or '/'
            result = results.handler(event)
        else:
            result = index.handler(event)
        body = result['body'].encode('utf-8')
        self.send_response(result['statusCode'])
        for key, value in result['headers'].items():
            self.send_header(key, value)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _handle

    def log_message(self, fmt, *args):
        sys.stderr.write('%s %s\n' % (self.address_string(), fmt % args))


if __name__ == '__main__':
    configure()
    import index  # the handler resolves it as a module global
    sys.path.insert(0, str(ROOT / 'terraform' / 'functions' / 'results2027'))
    import results
    seed(index._init()['store'])
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'http://localhost:{port}/?token=vadim-demo', flush=True)
    server.serve_forever()
