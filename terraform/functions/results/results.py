"""Results table for the 2027 flow (Yandex Cloud Function, HTTP).

GET  /?token=...   with RESULTS_TOKEN set: remembers the token in a cookie, redirects to /
GET  /             one row per student: final score per homework and the total;
                    a homework still before its deadline shows nothing and is not summed
GET  /?d=1         detailed: per homework the autograder and the defence score
GET  /api          the same rows as JSON

The final score of a homework is store.final_grade — the rule the defence
page grades under, so the two pages cannot disagree. Bonus homeworks are
shown apart and do not enter the total.

Named results.py, not index.py: locally it shares a process with the defence
page's index.py (scripts/defence_local.py serves both).

Sources: `gitlab_grade_events` (autograder runs, filled by the grade hook)
and `defence_grades` (defence scores). Names come from GitLab (guests of the
course group), see gitlab_roster.py.
"""

import html
import json
import os

import requests
from datetime import datetime, timezone

from autograder import load_homeworks, load_runs
from store import final_grade, make_store
import gitlab_roster

COOKIE = 'results_token'
_state = None


def load_roster(pool=None):
    """Ник -> имя из таблицы roster в YDB (снимок гостей dl-ftiad, см. gitlab_roster); локально — из ROSTER."""
    env = gitlab_roster.from_env()
    if env is not None:
        return env
    if pool is None:
        return {}
    try:
        return gitlab_roster.read_roster(pool)
    except Exception as e:  # ydb raises its own types; a missing roster must not kill the page
        print('roster unavailable:', type(e).__name__)
        return {}


def _init():
    global _state
    if _state is None:
        _state = {'homeworks': load_homeworks(), 'store': make_store(), 'runs': load_runs(),
                  'roster': {}, 'token': (os.environ.get('RESULTS_TOKEN') or '').strip()}
        _state['roster'] = load_roster(getattr(_state['store'], 'pool', None))
    return _state


def set_state(homeworks, store, runs, roster=None, token=''):
    """Tests and local runs: in-memory pieces instead of YDB."""
    global _state
    _state = {'homeworks': homeworks, 'store': store, 'runs': runs, 'roster': roster or {}, 'token': token}
    return _state


def build(state):
    """Rows for the table and the homework columns, in the order they are shown."""
    homeworks = state['homeworks']
    regular = [n for n in homeworks if not homeworks[n].get('bonus')]
    bonus = [n for n in homeworks if homeworks[n].get('bonus')]
    cells = {}  # nick -> hw name -> cell
    now = datetime.now(timezone.utc)
    for name in regular + bonus:
        hw = homeworks[name]
        auto = state['runs'].table(name, hw['deadline'], hw['max_points'])
        open_ = now < hw['deadline']
        grades = state['store'].grades(name)
        for nick in set(auto) | set(grades) | set(state['roster']):
            a = auto.get(nick) or {'admission': None, 'best': None, 'runs': 0}
            admitted = a['admission'] is not None
            grade = grades.get(nick)
            cells.setdefault(nick, {})[name] = {
                'admission': a['admission'],
                'best': a['best'],
                'runs': a['runs'],
                'defence': grade['score'] if grade else None,
                'comment': grade['comment'] if grade else '',
                'final': final_grade(hw, a['best'], grade['score'] if grade else None, admitted),
                'open': open_,
            }
    rows = []
    for nick, by_hw in cells.items():
        total = sum(c['final'] for n in regular for c in [by_hw.get(n, {})]
                    if c.get('final') is not None and not c['open'])
        rows.append({'nick': nick, 'fio': state['roster'].get(nick, ''), 'total': total, 'hw': by_hw})
    rows.sort(key=lambda r: (r['fio'] or r['nick']).lower())
    return rows, regular, bonus


def _fmt(v):
    if v is None:
        return '—'
    return f'{v:.1f}'.rstrip('0').rstrip('.') if v != int(v) else str(int(v))


def _esc(s):
    return html.escape(str(s or ''))


STYLE = '''
:root { --bg:#f6f7f9; --card:#fff; --line:#e3e6ea; --text:#1d2430; --dim:#6b7686; --accent:#3b6cf0; }
* { box-sizing: border-box; }
body { margin:0; font:15px/1.45 -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; color:var(--text); background:var(--bg); }
.container { max-width: 1800px; margin: 0 auto; padding: 1.5rem 1.2rem 3rem; }
header { display:flex; justify-content:space-between; align-items:flex-end; gap:1rem; margin-bottom:1rem; }
h1 { margin:0; font-size:1.5rem; }
p.sub { margin:.2rem 0 0; color:var(--dim); }
a { color:var(--accent); text-decoration:none; }
nav a { margin-right:1rem; }
nav a.on { font-weight:600; border-bottom:2px solid var(--accent); }
.card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:.6rem; overflow:auto; }
table { border-collapse:collapse; width:100%; }
th, td { padding:.45rem .6rem; border-bottom:1px solid var(--line); white-space:nowrap; }
th { font-size:.8rem; color:var(--dim); font-weight:600; text-align:center; vertical-align:bottom; }
th.hw { border-left:1px solid var(--line); }
td.num, th.num { text-align:right; font-variant-numeric: tabular-nums; }
td.stu { position:sticky; left:0; background:var(--card); }
td.stu span { display:block; font-size:.78rem; color:var(--dim); }
td { border-left:1px solid var(--line); }
td.total { font-weight:600; background:#f3f6ff; }
td.zero { color:#c0c6cf; }
td.off { color:#c0c6cf; }
th small { display:block; font-weight:400; }
tr.b th { border-top:1px solid var(--line); font-size:.72rem; }
.bonus-h { font-size:1.1rem; margin:1.6rem 0 .6rem; }
.bonus-h span { color:var(--dim); font-weight:400; font-size:.85rem; }
p.help { color:var(--dim); font-size:.85rem; }
th.hw { min-width: 4.5rem; }
table { table-layout: fixed; }
td.stu { width: 18rem; }
td.off[title] { border-bottom: 1px dotted #c0c6cf; }
'''


def _cell(c, key):
    if not c or c.get(key) is None or c.get('open'):
        title = ' title="Ещё сдаётся"' if c and c.get('open') and key == 'final' else ''
        return f'<td class="num off"{title}>—</td>'
    v = c[key]
    cls = 'num zero' if v == 0 and key == 'final' else 'num'
    return f'<td class="{cls}">{_fmt(v)}</td>'


def render(rows, regular, bonus, homeworks, detailed):
    """The page: regular homeworks (+ the total), then bonus ones apart."""
    def head(names):
        out = ''
        for n in names:
            hw = homeworks[n]
            auto = hw.get('grading') == 'autograder'
            label = _esc(n) + (' ⚙' if auto else '')
            title = f'до {hw["deadline"].strftime("%d.%m")}' + (' — только автогрейдер' if auto else '')
            if datetime.now(timezone.utc) < hw['deadline']:
                title += ' — ещё сдаётся'
            sub = '<small>' + _esc(title.split(' — ')[0]) + '</small>'
            if detailed:
                parts = 1 if auto else 2
                out += f'<th class="hw" colspan="{parts}" title="{_esc(title)}">{label}{sub}</th>'
            else:
                out += f'<th class="hw" title="{_esc(title)}">{label}{sub}</th>'
        return out

    def subhead(names):
        if not detailed:
            return ''
        # No «Итог» here: it is the defence score (0 without a defence), the summary view has it.
        cells = ''.join('<th>АГ</th>' if homeworks[n].get('grading') == 'autograder'
                        else '<th>АГ</th><th>Защита</th>' for n in names)
        return f'<tr class="b">{cells}</tr>'

    def body(names, with_total):
        out = ''
        for r in rows:
            out += f'<tr><td class="stu"><b>{_esc(r["fio"] or r["nick"])}</b>'
            if r['fio']:
                out += f'<span>{_esc(r["nick"])}</span>'
            out += '</td>'
            for n in names:
                c = r['hw'].get(n)
                if homeworks[n].get('grading') == 'autograder':
                    out += _cell(c, 'best') if detailed else _cell(c, 'final')
                elif detailed:
                    out += _cell(c, 'admission') + _cell(c, 'defence')
                else:
                    out += _cell(c, 'final')
            if with_total:
                out += f'<td class="num total">{_fmt(r["total"])}</td>'
            out += '</tr>'
        return out or '<tr><td class="off">Пока нет ни одного результата</td></tr>'

    def table(names, with_total):
        first = '<th rowspan="2">Студент</th>' + head(names) if detailed else '<th>Студент</th>' + head(names)
        if with_total:
            first += '<th class="hw" rowspan="2">Сумма</th>' if detailed else '<th class="hw">Сумма</th>'
        head_html = f'<tr>{first}</tr>' + subhead(names)
        return f'<div class="card"><table><thead>{head_html}</thead><tbody>{body(names, with_total)}</tbody></table></div>'

    on, off = ' class="on"', ''
    links = (f'<a{off if detailed else on} href="/">Итоги</a><a{on if detailed else off} href="/?d=1">Подробно</a>')
    page = f'''<!DOCTYPE html>
<html lang="ru"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Результаты · Глубинное обучение</title><style>{STYLE}</style></head><body><div class="container">
<header><div><h1>Результаты</h1><p class="sub">Глубинное обучение · Финтех ВШЭ · 2027 · обновлено {datetime.now(timezone.utc).strftime("%d.%m.%Y %H:%M")} UTC</p></div>
<nav>{links}</nav></header>
{table(regular, True)}
<p class="help">Итог за домашку — оценка защиты (не выше автогрейдера на дедлайне); без защиты — 0. ⚙ — домашка оценивается только автогрейдером: итог — лучший прогон. АГ — автогрейдер на дедлайне. Без защиты домашка даёт 0. Домашка до дедлайна показывает «—» и в сумму не входит.</p>'''
    if bonus:
        page += f'''<h2 class="bonus-h">Бонусные домашки <span>в сумму не входят</span></h2>
{table(bonus, False)}'''
    return page + '</div></body></html>'


def _parse(event):
    headers = {k.lower(): v for k, v in (event.get('headers') or {}).items()}
    cookies = {}
    for part in headers.get('cookie', '').split(';'):
        if '=' in part:
            k, v = part.strip().split('=', 1)
            cookies[k] = v
    query = event.get('queryStringParameters') or {}
    path = (event.get('path') or '/').rstrip('/') or '/'
    return path, query, cookies


def _response(status, body, content_type='text/html; charset=utf-8', extra=None):
    return {'statusCode': status, 'headers': {'Content-Type': content_type, 'Cache-Control': 'no-store', **(extra or {})}, 'body': body}


def handler(event, context=None):
    state = _init()
    path, query, cookies = _parse(event)
    if state['token']:
        token = query.get('token') or cookies.get(COOKIE)
        if token != state['token']:
            return _response(403, '<html><body style="font-family:sans-serif;padding:3rem;color:#6b7686">Нужна ссылка с токеном</body></html>')
        if query.get('token'):
            rest = {k: v for k, v in query.items() if k != 'token'}
            return _response(302, '', extra={'Location': '/' + ('?' + '&'.join(f'{k}={v}' for k, v in rest.items()) if rest else ''),
                                             'Set-Cookie': f'{COOKIE}={token}; Path=/; Max-Age=86400; HttpOnly'})
    rows, regular, bonus = build(state)
    detailed = query.get('d') == '1'
    if path == '/api':
        return _response(200, json.dumps({'rows': rows, 'regular': regular, 'bonus': bonus}, ensure_ascii=False),
                         'application/json; charset=utf-8')
    if path != '/':
        return _response(404, 'not found', 'text/plain; charset=utf-8')
    return _response(200, render(rows, regular, bonus, state['homeworks'], detailed))

