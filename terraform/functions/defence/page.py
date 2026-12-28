"""HTML for the defence grades page, in the style of the course site."""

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
.container { max-width: 1360px; margin: 0 auto; padding: 2rem 1.5rem 4rem; }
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
.gform { display: flex; gap: 0.4rem; align-items: center; }
.gform input[type=number] { width: 5.2rem; }
.gform input[type=text] { width: 20rem; }
.gform input { font: inherit; font-size: 0.9rem; border: 1px solid var(--border); border-radius: 8px; padding: 0.4rem 0.6rem; }
.gform input:disabled { background: var(--surface2); color: var(--text-dim); }
.gform .btn { padding: 0.4rem 0.8rem; }
.gform .btn.save { visibility: hidden; }
.gcell .btn.save { background: var(--surface); color: var(--text-dim); border-color: transparent; visibility: hidden; }
tr:has(.gform.dirty) .btn.save { visibility: visible; }
tr:has(.gform.dirty) .btn.save:hover { color: var(--text); }
tr.dirty-row .btn.save { background: var(--accent); color: #fff; }
.note { font-size: 0.8rem; margin-top: 0.2rem; }
.note.ok { color: var(--ok); }
.note.err { color: var(--bad); }
.note.old { color: var(--text-dim); }
.help { margin-top: 0.8rem; font-size: 0.86rem; color: var(--text-dim); }
.center { min-height: 70vh; display: flex; align-items: center; justify-content: center; }
.alert { background: var(--bad-bg); border: 2px solid var(--bad); border-radius: var(--radius); color: var(--bad);
         padding: 1.2rem 1.6rem; font-weight: 600; max-width: 30rem; text-align: center; }
"""

SCRIPT = r"""
const HW = __HW__;
const MODE = __MODE__;   // "defence" — assistants grade the defence; "autograder" — no defence
const OPEN = __OPEN__;   // deadline not reached yet: defence comes later
const AUTO = MODE === 'autograder';
const state = {rows: [], filter: AUTO ? 'all' : (new URLSearchParams(location.search).get('f') || 'todo'), q: ''};
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = v => v === null || v === undefined ? '—' : (Math.round(v * 100) / 100).toLocaleString('ru-RU');
const who = r => r.fio || r.nick;

function statusOf(r) {
    if (AUTO) return r.best > 0 ? ['ok', 'автогрейдер'] : r.runs ? ['warn', 'нет результата'] : ['off', 'нет прогонов'];
    if (!r.admitted) return r.runs ? ['warn', 'не допущен'] : ['off', 'нет прогонов'];
    if (r.grade) return ['ok', 'оценён'];
    if (OPEN) return ['off', 'ещё сдаётся'];
    return ['ok', 'готов к защите'];
}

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

function rowHtml(r) {
    const [cls, label] = statusOf(r);
    const g = r.grade || {};
    const reason = !r.admitted && r.runs ? ' title="Нет успешного прогона до дедлайна"' : '';
    const by = g.assistant ? ` title="${esc(g.assistant)}, ${new Date(g.updated_at * 1000).toLocaleString('ru-RU')}${g.comment ? ' — ' + esc(g.comment) : ''}"` : '';
    const when = g.assistant ? esc(g.assistant) + ' · ' + new Date(g.updated_at * 1000).toLocaleTimeString('ru-RU', {hour: '2-digit', minute: '2-digit'}) : '';
    const form = AUTO ? '' : `
      <td><form class="gform" data-nick="${esc(r.nick)}" data-rev="${g.rev || 0}">
            <input type="number" name="score" min="0" max="${r.admitted ? r.ceiling : 0}" step="0.5"
                   value="${g.score ?? ''}" placeholder="0–${fmt(r.ceiling)}" ${r.admitted ? '' : 'disabled'}>
          </form></td>
      <td><input type="text" name="comment" maxlength="1000" placeholder="почему такая оценка"
                 value="${esc(g.comment || '')}" ${r.admitted ? '' : 'disabled'}></td>`;
    const save = AUTO ? '' : `
      <td class="gcell"><button class="btn save" type="submit" ${r.admitted ? '' : 'disabled'}>Сохранить</button>
          <div class="note ${g.assistant ? 'old' : ''}"${by}>${when}</div></td>`;
    return `<tr class="${g.score !== undefined ? 'graded' : ''} ${r.admitted ? '' : 'off'}" data-nick="${esc(r.nick)}">
      <td class="stu"><b>${esc(who(r))}</b><span>${esc(r.nick)}</span></td>
      <td class="num">${fmt(r.admission)}</td>
      <td class="num">${fmt(r.best)}</td>
      <td class="num small">${AUTO ? r.runs : fmt(r.auto_only)}</td>
      <td${reason}><span class="badge ${cls}">${label}</span></td>${form}
      <td class="final">${fmt(r.final)}</td>${save}
    </tr>`;
}

// The score input, the comment input and the button live in three cells of
// one row but belong to one form: the `form` attribute attaches them by id.
function wire() {
    document.querySelectorAll('tr[data-nick]').forEach(tr => {
        const f = tr.querySelector('form');
        if (!f) return;
        f.id = 'f-' + f.dataset.nick;
        tr.querySelectorAll('input[name=comment], button.save').forEach(el => el.setAttribute('form', f.id));
        const mark = () => { f.classList.add('dirty'); tr.classList.add('dirty-row'); };
        f.addEventListener('input', mark);
        f.addEventListener('submit', async e => {
            e.preventDefault();
            const fd = new FormData(f);
            const note = tr.querySelector('.note');
            note.className = 'note'; note.textContent = 'Сохраняю…';
            const res = await fetch('/api/grade', {method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({hw: HW, nick: f.dataset.nick, score: fd.get('score'), comment: fd.get('comment'), rev: +f.dataset.rev})});
            const data = await res.json();
            if (!res.ok) { note.className = 'note err'; note.textContent = data.error; return; }
            const i = state.rows.findIndex(r => r.nick === f.dataset.nick);
            state.rows[i] = {...state.rows[i], ...data.row};
            render();
        });
    });
}

function render() {
    const rows = state.rows.filter(visible);
    $('#tbody').innerHTML = rows.map(rowHtml).join('') ||
        `<tr><td colspan="${AUTO ? 6 : 9}" class="num small" style="text-align:center;padding:2rem">Никого не найдено</td></tr>`;
    wire();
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
$('#filter').addEventListener('change', e => { state.filter = e.target.value; render(); });
$('#q').addEventListener('input', e => { state.q = e.target.value; render(); });
if ($('#next')) $('#next').addEventListener('click', () => {
    const pool = state.rows.filter(r => r.admitted && !r.grade);
    $('#next-out').textContent = pool.length ? 'Следующий: ' + who(pool[Math.floor(Math.random() * pool.length)]) : 'Все допущенные оценены';
});
load();
"""


def _shell(title, body, script=''):
    return (
        '<!DOCTYPE html>\n<html lang="ru">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'<title>{html.escape(title)}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n'
        f'{body}\n<script>{script}</script>\n</body>\n</html>\n'
    )


def error_page(message, status_title='Нет доступа'):
    return _shell(status_title, f'    <div class="center">\n        <div class="alert">! {html.escape(message)}</div>\n    </div>')


DEFENCE_HEAD = '<th>Оценка защиты</th>\n                <th>Комментарий</th>'
AUTO_FILTER = '<option value="all">Все</option>'
DEFENCE_FILTER = '''<option value="todo">Допущенные без оценки</option>
                <option value="admitted">Все допущенные</option>
                <option value="all">Все</option>
                <option value="graded">Только оценённые</option>'''
DEFENCE_HELP = ('Итог за домашку — оценка защиты; без защиты домашка ничего не стоит. Оценка защиты не выше {cap}; '
                'если она ниже 10, нужен комментарий. К защите допускаются студенты с успешным прогоном до дедлайна.')
AUTO_HELP = 'Эта домашка оценивается только автогрейдером, защиты нет: итог — лучший прогон.'
CAPS = {'deadline': 'автогрейдера на дедлайне', 'best': 'лучшего прогона автогрейдера', 'max': '10'}

TILES = '''        <div class="tiles">
            <div class="tile"><div class="n" id="t-all">0</div><div class="l">Студентов</div></div>
            <div class="tile accent"><div class="n" id="t-adm">0</div><div class="l">{admitted}</div></div>
            <div class="tile ok"><div class="n" id="t-graded">0</div><div class="l">Оценены</div></div>
            <div class="tile"><div class="n" id="t-left">0</div><div class="l">Осталось оценить</div></div>
        </div>
'''
TOOLBAR = '''        <div class="toolbar">
            <input type="search" id="q" placeholder="Имя или ник">
            <select id="filter">{filter}
                <option value="off">Только без результата</option>
            </select>
            {next}
        </div>
'''
NEXT = '<button class="btn" id="next" type="button">Кто защищает следующим?</button>\n            <span class="next" id="next-out"></span>'
TABLE = '''        <div class="card">
        <table>
            <thead><tr>
                <th>Студент</th>
                <th title="Лучший прогон автогрейдера до дедлайна">Автогрейдер на дедлайне</th>
                <th title="Лучший прогон автогрейдера за всё время">Лучший прогон</th>
                <th title="{no_defence_title}">{no_defence}</th>
                <th>Статус</th>{defence_head}
                <th title="{final_title}">Итог</th>{defence_col}
            </tr></thead>
            <tbody id="tbody"><tr><td colspan="{cols}" class="num small">Загружаю…</td></tr></tbody>
        </table>
        </div>

        <p class="help">{help}</p>
    </div>'''


def page(name, assistant, homeworks):
    hw = homeworks[name]
    auto = hw.get('grading') == 'autograder'
    open_ = datetime.now(timezone.utc) < hw['deadline']
    tabs = ''.join(
        f'<a class="tab{" active" if n == name else ""}" href="/hw/{html.escape(n)}">{html.escape(n)}'
        f'{" ⚙" if homeworks[n].get("grading") == "autograder" else ""}'
        f'<span>до {homeworks[n]["deadline"].strftime("%d.%m")}</span></a>'
        for n in assistant['homeworks'])
    body = f'''    <div class="container">
        <header>
            <div>
                <h1>Защита домашек</h1>
                <p>Глубинное обучение · Финтех ВШЭ · 2027 · {html.escape(name)}</p>
            </div>
            <div class="who">Ассистент<br><b>{html.escape(assistant["name"])}</b></div>
        </header>

        <nav class="tabs">{tabs}</nav>
''' + TILES.format(admitted='С результатом' if auto else 'Допущены к защите') + TOOLBAR.format(
        filter=AUTO_FILTER if auto else DEFENCE_FILTER, next='' if auto else NEXT) + TABLE.format(
        defence_head='' if auto else DEFENCE_HEAD, defence_col='' if auto else '<th></th>',
        cols=6 if auto else 9,
        no_defence='Прогонов' if auto else 'Без защиты',
        no_defence_title='Сколько прогонов сделано' if auto else 'Что получает студент без защиты',
        final_title='Лучший прогон автогрейдера' if auto else 'Оценка защиты',
        help=AUTO_HELP if auto else DEFENCE_HELP.format(cap=CAPS.get(hw.get('cap', 'deadline'), '')),
    )
    script = (SCRIPT.replace('__HW__', json.dumps(name))
              .replace('__MODE__', json.dumps('autograder' if auto else 'defence'))
              .replace('__OPEN__', json.dumps(open_)))
    return _shell(f'Защита · {name}', body, script)
