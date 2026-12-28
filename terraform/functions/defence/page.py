"""HTML for the defence grades pages, in the style of the course site.

Two pages: the list of students (pick one) and the focus page of one student
(with the only grade form on it and a defence timer).
"""

import html
import json
from datetime import datetime, timezone

STYLE = """
:root {
    --bg: #f5f6f8; --surface: #ffffff; --surface2: #eef0f4; --border: #dde0e6;
    --text: #1a1d27; --text-dim: #5c6178; --accent: #4f6af5; --accent-glow: rgba(79, 106, 245, 0.12);
    --purple: #7c5dd6; --radius: 12px; --ok: #12805c; --ok-bg: #e6f6ef;
    --bad: #b42318; --bad-bg: #fef3f2; --warn: #b54708; --warn-bg: #fffaeb;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: var(--bg);
       color: var(--text); line-height: 1.5; }
.container { max-width: 1800px; margin: 0 auto; padding: 2rem 1.5rem 4rem; }
header { display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem; margin-bottom: 1.5rem; flex-wrap: wrap; }
h1 { font-size: 1.75rem; font-weight: 700; letter-spacing: -0.02em;
     background: linear-gradient(135deg, var(--accent), var(--purple)); -webkit-background-clip: text;
     -webkit-text-fill-color: transparent; background-clip: text; }
header p, .sub { color: var(--text-dim); font-size: 0.92rem; }
.who { text-align: right; font-size: 0.92rem; color: var(--text-dim); }
.who b { color: var(--text); }
.tabs { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1rem; }
.tab { padding: 0.5rem 1rem; border-radius: 999px; border: 1px solid var(--border); background: var(--surface);
       color: var(--text); text-decoration: none; font-size: 0.92rem; font-weight: 600; }
.tab.active { background: linear-gradient(135deg, var(--accent), var(--purple)); color: #fff; border-color: transparent; }
.tab span { font-weight: 500; opacity: 0.75; margin-left: 0.5rem; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.tile { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.9rem 1.1rem; }
.tile .n { font-size: 1.6rem; font-weight: 700; }
.tile .l { font-size: 0.82rem; color: var(--text-dim); }
.tile.accent .n { color: var(--accent); }
.tile.ok .n { color: var(--ok); }
.toolbar { display: flex; gap: 0.6rem; align-items: center; flex-wrap: wrap; margin-bottom: 0.9rem; }
input[type=search], select, .btn { font: inherit; font-size: 0.92rem; border: 1px solid var(--border); border-radius: 8px;
       padding: 0.5rem 0.8rem; background: var(--surface); color: var(--text); }
input[type=search] { min-width: 240px; }
.btn { cursor: pointer; font-weight: 600; transition: opacity .15s, border-color .15s; }
.btn:hover { border-color: var(--accent); }
.btn.primary { background: var(--accent); color: #fff; border-color: transparent; }
.btn.primary:hover { opacity: .9; }
.btn:disabled { opacity: .45; cursor: default; }
.next { font-size: 0.95rem; font-weight: 600; color: var(--purple); }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: auto; }
table { border-collapse: collapse; width: 100%; font-size: 0.92rem; white-space: nowrap; }
th, td { padding: 0.6rem 0.8rem; border-bottom: 1px solid var(--border); text-align: left; vertical-align: middle; }
th { font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-dim); background: var(--surface2); position: sticky; top: 0; }
tr:last-child td { border-bottom: none; }
tr.graded td:first-child { box-shadow: inset 4px 0 0 var(--accent); }
tr.off { color: var(--text-dim); background: #fafbfc; }
.stu b { display: block; }
.stu span { color: var(--text-dim); font-size: 0.82rem; }
.num { font-variant-numeric: tabular-nums; font-weight: 600; }
.num.small { font-weight: 500; color: var(--text-dim); }
.final { font-weight: 700; color: var(--accent); }
.badge { display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }
.badge.ok { background: var(--ok-bg); color: var(--ok); }
.badge.warn { background: var(--warn-bg); color: var(--warn); }
.badge.off { background: var(--surface2); color: var(--text-dim); }
.badge.ready { background: var(--accent-glow); color: var(--accent); }
tr.pick { cursor: pointer; }
tr.pick:hover td { background: var(--accent-glow); }
tr.sel td { background: var(--accent-glow); }
tr.sel td:first-child { box-shadow: inset 4px 0 0 var(--accent); }
.cmt { max-width: 22rem; overflow: hidden; text-overflow: ellipsis; color: var(--text-dim); font-size: 0.84rem; font-weight: 500; }
.panel .card { padding: 1.5rem 1.7rem; overflow: visible; }
.panel h2 { font-size: 1.9rem; margin-bottom: 0.15rem; }
.panel .nick { color: var(--text-dim); font-size: 0.85rem; margin-bottom: 0.8rem; }
.facts { display: grid; grid-template-columns: 1fr 1fr; gap: 0.5rem; margin-bottom: 0.6rem; }
.fact { background: var(--surface2); border-radius: 8px; padding: 0.5rem 0.7rem; }
.fact .l { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-dim); }
.fact .v { font-size: 1.15rem; font-weight: 700; }
.score-row { display: flex; align-items: baseline; gap: 0.9rem; }
.panel .hint { color: var(--text-dim); font-size: 0.9rem; }
.mark { color: var(--warn); cursor: help; }
.fact .fnote { font-size: 0.82rem; color: var(--warn); margin-top: 0.2rem; }
.panel label { display: block; font-size: 0.82rem; color: var(--text-dim); margin: 0.7rem 0 0.25rem; }
.panel input[type=number] { font: inherit; font-size: 1.8rem; font-weight: 700; width: 11rem; border: 1px solid var(--border);
       border-radius: 8px; padding: 0.45rem 0.7rem; }
.panel textarea { font: inherit; font-size: 1.02rem; width: 100%; min-height: 16rem; resize: vertical; border: 1px solid var(--border);
       border-radius: 8px; padding: 0.6rem 0.7rem; }
.panel .actions { display: flex; gap: 0.6rem; align-items: center; flex-wrap: wrap; margin-top: 1rem; }
.panel .btn.primary { padding: 0.6rem 1.4rem; }
.panel .prev { font-size: 0.84rem; color: var(--text-dim); margin-top: 0.9rem; line-height: 1.45; }
.panel .empty { color: var(--text-dim); padding: 1.5rem 0; text-align: center; }
.note { font-size: 0.85rem; }
.note.ok { color: var(--ok); }
.note.err { color: var(--bad); }
.help { margin-top: 0.8rem; font-size: 0.86rem; color: var(--text-dim); }
.center { min-height: 70vh; display: flex; align-items: center; justify-content: center; }
.alert { background: var(--bad-bg); border: 2px solid var(--bad); border-radius: var(--radius); color: var(--bad);
         padding: 1.2rem 1.6rem; font-weight: 600; max-width: 30rem; text-align: center; }
.back { font-size: 0.9rem; color: var(--accent); text-decoration: none; font-weight: 600; }
.focus .top { margin-bottom: 0.6rem; }
.timer { position: absolute; top: 1.3rem; right: 1.6rem; text-align: center; font-variant-numeric: tabular-nums; font-size: 1.9rem; font-weight: 700;
         line-height: 1.1; color: var(--ok); background: var(--surface2); border-radius: 10px; padding: 0.5rem 1rem; white-space: nowrap; }
.timer.warn { color: var(--warn); }
.timer.over { color: var(--bad); background: var(--bad-bg); border-color: var(--bad); }
.timer small { display: block; font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-dim); text-align: center; }
.focus .panel { max-width: 860px; margin: 3vh auto 0; }
.focus .panel .card { padding: 1.6rem 1.8rem; position: relative; }
.focus .panel h2 { padding-right: 9rem; }
.panel .back { display: inline-block; margin-bottom: 0.8rem; }
.panel .done { font-size: 1.05rem; color: var(--ok); font-weight: 600; margin-left: 0.4rem; }
"""
COMMON = r"""
const HW = __HW__;
const MODE = __MODE__;   // "defence" — assistants grade the defence; "autograder" — no defence
const OPEN = __OPEN__;   // deadline not reached yet: defence comes later
const AUTO = MODE === 'autograder';
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = v => v === null || v === undefined ? '—' : (Math.round(v * 100) / 100).toLocaleString('ru-RU');
const who = r => r.fio || r.nick;
const when = t => new Date(t * 1000).toLocaleString('ru-RU');

function statusOf(r) {
    if (AUTO) return r.best > 0 ? ['ok', 'автогрейдер'] : r.runs ? ['warn', 'нет результата'] : ['off', 'нет прогонов'];
    if (!r.admitted) return r.runs ? ['warn', 'не допущен'] : ['off', 'нет прогонов'];
    if (r.grade) return ['ok', 'оценён'];
    if (OPEN) return ['off', 'ещё сдаётся'];
    return ['ready', 'готов к защите'];
}

async function save(form, hw, nick) {
    const fd = new FormData(form);
    const res = await fetch('/api/grade', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({hw: HW, nick, score: fd.get('score'), comment: fd.get('comment'), rev: +form.dataset.rev})});
    const data = await res.json();
    return {ok: res.ok, error: data.error, row: data.row};
}

// One number for the autograder; a mark when the deadline result is lower than the best run.
function autoCell(r) {
    const best = fmt(r.best);
    const differs = !AUTO && r.admission !== null && r.best !== null && r.admission !== r.best;
    return differs ? `${best} <span class="mark" title="На дедлайне: ${fmt(r.admission)} — выше не поставить">⌛</span>` : best;
}

function commentLabel(r) {
    return r.ceiling < 10 ? 'Комментарий (обязателен: потолок ниже 10)' : 'Комментарий — обязателен, если оценка ниже 10';
}
function formHtml(r) {
    const g = r.grade || {};
    return `
          <label for="score">Оценка защиты</label>
          <div class="score-row"><input id="score" type="number" name="score" min="0" max="${r.ceiling}" step="0.5" value="${g.score ?? ''}" placeholder="${fmt(r.ceiling)}" required>
            <span class="hint">от 0 до ${fmt(r.ceiling)}, шаг 0.5</span></div>
          <label for="comment">${commentLabel(r)}</label>
          <textarea id="comment" name="comment" maxlength="4000" placeholder="Почему такая оценка: что спросили, что ответил, где ошибся">${esc(g.comment || '')}</textarea>`;
}
"""

LIST_SCRIPT = r"""
const state = {rows: [], filter: AUTO ? 'all' : (new URLSearchParams(location.search).get('f') || 'todo'), q: ''};
const byNick = n => state.rows.find(r => r.nick === n);

function visible(r) {
    if (!AUTO) {
        if (state.filter === 'todo' && !(r.admitted && !r.grade)) return false;
        if (state.filter === 'admitted' && !r.admitted) return false;
        if (state.filter === 'graded' && !r.grade) return false;
    }
    if (state.filter === 'off' && r.admitted) return false;
    const q = state.q.toLowerCase();
    return !q || r.nick.toLowerCase().includes(q) || (r.fio || '').toLowerCase().includes(q);
}

// The focus page starts its timer from the `t` in the link.
function focusUrl(nick) {
    return `/hw/${HW}/${encodeURIComponent(nick)}?t=${Math.floor(Date.now() / 1000)}`;
}

function rowHtml(r) {
    const [cls, label] = statusOf(r);
    const g = r.grade || {};
    const cells = `
      <td class="stu"><b>${esc(who(r))}</b><span>${esc(r.nick)}</span></td>
      <td class="num">${autoCell(r)}</td>
      ${AUTO ? `<td class="num small">${r.runs}</td>` : ''}
      <td><span class="badge ${cls}">${label}</span></td>${AUTO ? '' : `
      <td class="num">${g.score === undefined ? '—' : fmt(g.score)}</td>
      <td class="cmt" title="${esc(g.comment || '')}">${esc(g.comment || '')}</td>`}
      <td class="final" title="${AUTO || g.score !== undefined ? '' : 'Без защиты: ' + fmt(r.auto_only)}">${fmt(r.final)}</td>`;
    // Rows are links in everything but name: a real <a> inside the table splits it in browsers.
    if (AUTO || !r.admitted) return `<tr class="${g.score !== undefined ? 'graded' : ''} off">${cells}</tr>`;
    return `<tr class="pick ${g.score !== undefined ? 'graded' : ''}" tabindex="0" data-href="${focusUrl(r.nick)}">${cells}</tr>`;
}

function render() {
    const rows = state.rows.filter(visible);
    $('#tbody').innerHTML = rows.map(rowHtml).join('') ||
        `<tr><td colspan="${AUTO ? 4 : 6}" class="num small" style="text-align:center;padding:2rem">Никого не найдено</td></tr>`;
    document.querySelectorAll('tr.pick').forEach(tr => {
        const go = () => { location.href = tr.dataset.href; };
        tr.addEventListener('click', go);
        tr.addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
    });
    const admitted = state.rows.filter(r => r.admitted);
    const graded = state.rows.filter(r => r.grade);
    $('#t-all').textContent = state.rows.length;
    $('#t-adm').textContent = admitted.length;
    $('#t-graded').textContent = AUTO ? '—' : graded.length;
    $('#t-left').textContent = AUTO ? '—' : admitted.length - admitted.filter(r => r.grade).length;
}

async function load() {
    const data = await (await fetch('/api/hw/' + HW)).json();
    state.rows = data.rows;
    render();
}
$('#filter').value = state.filter;
$('#filter').addEventListener('change', e => {
    state.filter = e.target.value;
    const p = new URLSearchParams(location.search);
    if (state.filter !== 'todo') p.set('f', state.filter); else p.delete('f');
    history.replaceState(null, '', location.pathname + (p.toString() ? '?' + p : ''));
    render();
});
$('#q').addEventListener('input', e => { state.q = e.target.value; render(); });
if ($('#next')) $('#next').addEventListener('click', () => {
    const pool = state.rows.filter(r => r.admitted && !r.grade);
    if (!pool.length) { $('#next-out').textContent = 'Все допущенные оценены'; return; }
    location.href = focusUrl(pool[Math.floor(Math.random() * pool.length)].nick);
});
load();
"""

FOCUS_SCRIPT = r"""
const NICK = __NICK__;
const MINUTES = __MINUTES__;

// The timer counts from the `t` in the URL, so a reload does not reset it.
const start = (+new URLSearchParams(location.search).get('t') || Math.floor(Date.now() / 1000)) * 1000;
const total = MINUTES * 60;
function tick() {
    const left = total - Math.floor((Date.now() - start) / 1000);
    const el = $('#timer');
    const mmss = s => `${Math.floor(Math.abs(s) / 60)}:${String(Math.abs(s) % 60).padStart(2, '0')}`;
    if (left >= 0) {
        el.className = 'timer' + (left <= 60 ? ' warn' : '');
        el.innerHTML = `${mmss(left)}<small>осталось</small>`;
    } else {
        el.className = 'timer over';
        el.innerHTML = `+${mmss(left)}<small>время вышло</small>`;
    }
}
setInterval(tick, 1000); tick();

async function load() {
    const data = await (await fetch('/api/hw/' + HW)).json();
    const row = data.rows.find(r => r.nick === NICK);
    if (!row) { location.href = '/hw/' + HW; return; }
    const g = row.grade || {};
    $('#name').textContent = who(row);
    $('#nick').textContent = row.nick + ' · прогонов: ' + row.runs;
    $('#auto').textContent = fmt(row.best);
    if (row.admission !== null && row.best !== null && row.admission !== row.best)
        $('#auto-note').textContent = `На дедлайне было ${fmt(row.admission)} — выше не поставить.`;
    if (!row.admitted) {
        $('#form').innerHTML = `<div class="empty">${row.runs ? 'Не допущен: нет успешного прогона до дедлайна' : 'Нет прогонов'}</div>`;
        $('.actions').style.display = 'none';
        return;
    }
    $('#form').insertAdjacentHTML('beforeend', formHtml(row));
    $('#form').dataset.rev = g.rev || 0;
    if (g.assistant) $('#prev').innerHTML = `Было: <b>${fmt(g.score)}</b> · ${esc(g.assistant)}, ${when(g.updated_at)}<br>${esc(g.comment || '')}`;
    $('#score').focus();
}

async function submit() {
    const form = $('#form');
    const note = $('#note');
    note.className = 'note'; note.textContent = 'Сохраняю…';
    const res = await save(form, HW, NICK);
    if (!res.ok) { note.className = 'note err'; note.textContent = res.error; return; }
    form.dataset.rev = res.row.grade.rev;
    form.querySelector('[type=submit]').disabled = true;
    note.className = 'note done'; note.textContent = 'Сохранено';
}
$('#form').addEventListener('submit', e => { e.preventDefault(); submit(false); });
$('#form').addEventListener('input', () => { const n = $('#note'); n.className = 'note'; n.textContent = ''; $('#form').querySelector('[type=submit]').disabled = false; });

load();
"""


def _shell(title, body, script='', cls=''):
    return (
        '<!DOCTYPE html>\n<html lang="ru">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body{cls}>\n'
        f'{body}\n<script>{script}</script>\n</body>\n</html>\n'
    )


def error_page(message, status_title='Нет доступа'):
    return _shell(status_title, f'    <div class="center">\n        <div class="alert">! {html.escape(message)}</div>\n    </div>')


def _script(name, hw, text):
    return (COMMON + text).replace('__HW__', json.dumps(name)) \
        .replace('__MODE__', json.dumps('autograder' if hw.get('grading') == 'autograder' else 'defence')) \
        .replace('__OPEN__', json.dumps(datetime.now(timezone.utc) < hw['deadline']))


def _tabs(name, assistant, homeworks):
    return ''.join(
        f'<a class="tab{" active" if n == name else ""}" href="/hw/{html.escape(n)}">{html.escape(n)}'
        f'{" ⚙" if homeworks[n].get("grading") == "autograder" else ""}'
        f'<span>до {homeworks[n]["deadline"].strftime("%d.%m")}</span></a>'
        for n in assistant['homeworks'])


DEFENCE_HEAD = '<th>Оценка защиты</th>\n                <th>Комментарий</th>'
AUTO_FILTER = '<option value="all">Все</option>'
DEFENCE_FILTER = '''<option value="todo">Допущенные без оценки</option>
                <option value="admitted">Все допущенные</option>
                <option value="all">Все</option>
                <option value="graded">Только оценённые</option>'''
DEFENCE_HELP = ('Итог за домашку — оценка защиты; без защиты домашка ничего не стоит. Оценка защиты не выше {cap}; '
                'если она ниже 10, нужен комментарий. К защите допускаются студенты с успешным прогоном до дедлайна. '
                'Студент открывается по клику, оценка ставится на его странице.')
AUTO_HELP = 'Эта домашка оценивается только автогрейдером, защиты нет: итог — лучший прогон.'
CAPS = {'deadline': 'автогрейдера на дедлайне', 'best': 'лучшего прогона автогрейдера', 'max': '10'}

LIST = '''    <div class="container">
        <header>
            <div>
                <h1>Защита домашек</h1>
                <p>Глубинное обучение · Финтех ВШЭ · 2027 · {name}</p>
            </div>
            <div class="who">Ассистент<br><b>{assistant}</b></div>
        </header>

        <nav class="tabs">{tabs}</nav>
        <div class="tiles">
            <div class="tile"><div class="n" id="t-all">0</div><div class="l">Студентов</div></div>
            <div class="tile accent"><div class="n" id="t-adm">0</div><div class="l">{admitted}</div></div>
            <div class="tile ok"><div class="n" id="t-graded">0</div><div class="l">Оценены</div></div>
            <div class="tile"><div class="n" id="t-left">0</div><div class="l">Осталось оценить</div></div>
        </div>
        <div class="toolbar">
            <input type="search" id="q" placeholder="Имя или ник">
            <select id="filter">{filter}
                <option value="off">Только без результата</option>
            </select>
            {next}
        </div>
        <div class="card">
        <table>
            <thead><tr>
                <th>Студент</th>
                <th title="Лучший прогон автогрейдера; ⌛ — на дедлайне было меньше, выше не поставить">Автогрейдер</th>
                {no_defence}
                <th>Статус</th>{defence_head}
                <th title="{final_title}">Итог</th>
            </tr></thead>
            <tbody id="tbody"><tr><td colspan="{cols}" class="num small">Загружаю…</td></tr></tbody>
        </table>
        </div>

        <p class="help">{help}</p>
    </div>'''

FOCUS = '''    <div class="focus">
    <div class="container">
        <div class="top">
            <a class="back" href="/hw/{name}">← все студенты</a>
            <p class="sub">Защита · {name} · {assistant}</p>
        </div>
        <aside class="panel">
        <div class="card">
            <div class="timer" id="timer"></div>
            <h2 id="name">…</h2>
            <div class="nick" id="nick"></div>
            <div class="facts">
              <div class="fact"><div class="l">Автогрейдер</div><div class="v" id="auto">—</div><div class="fnote" id="auto-note"></div></div>
            </div>
            <form id="form" data-nick="{nick}" data-rev="0"></form>
            <div class="actions">
                <button class="btn primary" type="submit" form="form">Сохранить</button>
                <span class="note" id="note"></span>
            </div>
            <div class="prev" id="prev"></div>
        </div>
        </aside>
    </div>
    </div>'''


def page(name, assistant, homeworks, focus=None):
    hw = homeworks[name]
    auto = hw.get('grading') == 'autograder'
    tabs = _tabs(name, assistant, homeworks)
    if focus:
        body = FOCUS.format(name=html.escape(name), assistant=html.escape(assistant['name']), nick=html.escape(focus))
        script = _script(name, hw, FOCUS_SCRIPT).replace('__NICK__', json.dumps(focus)) \
            .replace('__MINUTES__', json.dumps(hw.get('defence_minutes', 10)))
        return _shell(f'Защита · {name}', body, script, cls=' class="focus"')
    body = LIST.format(
        name=html.escape(name), assistant=html.escape(assistant['name']), tabs=tabs,
        admitted='С результатом' if auto else 'Допущены к защите',
        filter=AUTO_FILTER if auto else DEFENCE_FILTER,
        next='' if auto else '<button class="btn" id="next" type="button">Кто защищает следующим?</button>',
        defence_head='' if auto else DEFENCE_HEAD, cols=4 if auto else 6,
        no_defence='<th title="Сколько прогонов сделано">Прогонов</th>' if auto else '',
        final_title='Лучший прогон автогрейдера' if auto else 'Оценка защиты',
        help=AUTO_HELP if auto else DEFENCE_HELP.format(cap=CAPS.get(hw.get('cap', 'deadline'), '')),
    )
    return _shell(f'Защита · {name}', body, _script(name, hw, LIST_SCRIPT))
