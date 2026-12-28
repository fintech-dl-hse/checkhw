"""Autograder results as the defence page sees them, plus homework metadata.

The page needs two numbers per student and homework:
  admission — best autograder run finished before the deadline (0-10 scale),
               also the ceiling for the defence score; None if not admitted
  best      — best autograder run ever, late ones included (0-10 scale)
"""

import json
import os
from datetime import datetime, timezone


def load_homeworks():
    """Short homework name -> {id, deadline (datetime, UTC), max_points}.

    From the `HOMEWORKS` env var, one entry per homework:
    [{"id": "hw-mlp", "deadline": "2027-01-25T23:59:59", "max_points": 100}]

    Grading knobs (all optional):
      grading     "defence" (default) or "autograder" — no defence, best run counts
      undefended  fraction of the best run without a defence, 0 by default
      cap         what limits the defence score: "deadline" (default), "best", "max"
      defence_minutes  time budget for one defence on the page, 10 by default
    """
    raw = os.getenv('HOMEWORKS', '').strip()
    if not raw:
        raise RuntimeError('HOMEWORKS is not set')
    out = {}
    for item in json.loads(raw):
        name = item['id'][3:] if item['id'].startswith('hw-') else item['id']
        deadline = datetime.fromisoformat(item['deadline'])
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        out[name] = {'id': item['id'], 'deadline': deadline, 'max_points': float(item.get('max_points', 100)),
                     'grading': item.get('grading', 'defence'),
                     'defence_minutes': float(item.get('defence_minutes', 10))}
        if 'undefended' in item:
            out[name]['undefended'] = float(item['undefended'])
        if 'cap' in item:
            out[name]['cap'] = item['cap']
    return out


def _parse_time(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(value).replace('Z', '+00:00'))


def to_ten_scale(score, max_points):
    return None if score is None else score / max_points * 10


def summarise(runs, deadline, max_points):
    """Collapse a student's runs for one homework into admission and best."""
    on_time, ever = [], []
    for run in runs:
        score = to_ten_scale(run.get('score'), max_points)
        if score is None:
            continue
        ever.append(score)
        if _parse_time(run['at']) <= deadline:
            on_time.append(score)
    # Not admitted without a positive on-time run: a failed pipeline or a zero.
    admission = max(on_time) if on_time and max(on_time) > 0 else None
    return {
        'admission': admission,
        'best': max(ever) if ever else None,
        'runs': len(runs),
    }


class MemoryRuns:
    """Runs kept in memory: local runs and tests."""

    def __init__(self, runs=None):
        self._runs = runs or {}  # (hw, nick) -> [{'at': ..., 'score': pct or None}]

    def table(self, hw, deadline, max_points):
        out = {}
        for (h, nick), runs in self._runs.items():
            if h == hw:
                out[nick] = summarise(runs, deadline, max_points)
        return out


def load_runs():
    if os.getenv('DEFENCE_LOCAL') == '1':
        return _LOCAL_RUNS
    # TODO: read the rows the grade hook writes (repo_name = hw-<name>-<nick>,
    # check_run_summary = GRADE X/Y, completed_at_str) from YDB, then call
    # summarise() per student. Needs cloud access to build and test.
    raise NotImplementedError('reading autograder runs from YDB is not wired up yet')


# Filled by scripts/defence_local.py before the first request.
_LOCAL_RUNS = MemoryRuns()
