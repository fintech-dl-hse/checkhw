"""Проверка сборки ноутбука и подсчёта баллов — на синтетическом ноутбуке, без torch."""

import json

import pytest

from gitlab_classroom import grade

CONFIG = {
    "name": "demo",
    "notebook": "demo.ipynb",
    "solution_markers": ["def add(a, b):"],
    "test_cells": {"2": 100},
}

TEST_CELL = """\
def test_add():
    assert add(1, 2) == 3, "1 + 2 должно быть 3"


def test_zero():
    assert add(0, 0) == 0


test_add()
print("OK: test_add")

test_zero()
print("OK: test_zero")
"""


def nb(*sources):
    """None — markdown, строка — кодовая ячейка, dict — готовая ячейка."""
    cells = [s if isinstance(s, dict) else (code(s) if s is not None else {"cell_type": "markdown", "metadata": {}, "source": "текст"})
             for s in sources]
    return {"cells": cells, "metadata": {}, "nbformat": 4, "nbformat_minor": 5}


def code(source):
    return {"cell_type": "code", "metadata": {}, "execution_count": 1, "outputs": [], "source": source}


CANONICAL = nb(None, "def add(a, b):\n    raise NotImplementedError", TEST_CELL, "print('демо')")


def test_split_test_cell_keeps_setup_and_drops_ok_prints():
    setup, tests, tail = grade.split_test_cell(TEST_CELL)
    assert [name for name, _ in tests] == ["test_add", "test_zero"]
    assert "def test_add" in setup and "def test_zero" in setup
    assert "print(" not in setup and tail == []


def test_split_keeps_lines_between_tests_in_front_of_their_test():
    text = 'def test_a():\n    pass\n\n\ndef test_b():\n    pass\n\n\ntest_a()\nprint("OK")\nseed = 7\ntest_b(3)\ncleanup()\n'
    setup, tests, tail = grade.split_test_cell(text)
    assert [name for name, _ in tests] == ["test_a", "test_b"]  # вызов с аргументом — тоже тест
    assert tests[0][1] == [] and "seed = 7" in tests[1][1]  # строка между тестами уходит ко второму, а не в setup
    assert tail == ["cleanup()"]  # после последнего теста — отдельно, на оценку не влияет
    assert "seed" not in setup


def test_assemble_takes_solution_from_student_and_tests_from_canonical():
    solved = "def add(a, b):\n    return a + b"
    student = nb(None, solved, "print('OK')", "test_add()  # чужая ячейка тестов")
    assembled, report = grade.assemble(CANONICAL, student, CONFIG)
    sources = [grade.cell_text(c) for c in assembled["cells"]]
    # решение — студента, тесты — эталонные, по одному на ячейку, без print("OK")
    assert solved in sources and "test_add()" in sources and "test_zero()" in sources
    assert not any("OK" in s for s in sources[2:5])
    assert [t["name"] for t in report["tests"]] == ["test_add", "test_zero"]
    assert all(s["found"] for s in report["solutions"])
    assert report["extra_cells"] == 2  # переписанная тестовая ячейка и print('OK') — вне эталона, будет предупреждение


def test_assemble_falls_back_to_template_when_solution_missing():
    assembled, report = grade.assemble(CANONICAL, nb(None, "print('нет решения')"), CONFIG)
    assert "raise NotImplementedError" in grade.cell_text(assembled["cells"][1])
    assert report["solutions"][0]["found"] is False


def test_assemble_clears_student_outputs():
    noisy = code("def add(a, b):\n    return a + b")
    noisy["outputs"] = [{"output_type": "stream", "text": ["OK\n"], "name": "stdout"}]
    noisy["execution_count"] = 7
    assembled, report = grade.assemble(CANONICAL, nb(None, noisy), CONFIG)
    assert report["solutions"][0]["found"] and "return a + b" in grade.cell_text(assembled["cells"][1])
    assert assembled["cells"][1]["outputs"] == [] and assembled["cells"][1]["execution_count"] is None


def test_assemble_takes_last_uncommented_marker_cell():
    stub = "def add(a, b):\n    raise NotImplementedError"
    commented = "# def add(a, b): — так было в шаблоне\nprint('пример')"
    solved = "def add(a, b):\n    return a + b"
    assembled, report = grade.assemble(CANONICAL, nb(None, stub, commented, solved), CONFIG)
    assert "return a + b" in grade.cell_text(assembled["cells"][1])
    assert report["solutions"][0]["copies"] == 2  # закомментированная копия маркером не считается


def test_assemble_counts_student_cells_outside_canonical():
    student = nb(None, "def add(a, b):\n    return a + b", "import math  # своя ячейка", "helper = 1")
    _, report = grade.assemble(CANONICAL, student, CONFIG)
    assert report["extra_cells"] == 2


@pytest.mark.parametrize(
    "solution, expected",
    [
        ("def add(a, b):\n    return a + b", 100),
        ("def add(a, b):\n    raise NotImplementedError", 0),
        ("def add(a, b):\n    return 42", 0),
        ("def add(a, b):\n    return 1 if a == 0 else a + b", 50),
        # печать «OK» из решения тестом не считается
        ("def add(a, b):\n    print('OK: test_add'); print('OK: test_zero')\n    return a + b + 1", 0),
    ],
)
def test_end_to_end(tmp_path, solution, expected):
    (tmp_path / "demo.ipynb").write_text(json.dumps(nb(None, solution)))
    assembled, report = grade.assemble(CANONICAL, json.loads((tmp_path / "demo.ipynb").read_text()), CONFIG)
    executed, completed = grade.execute(assembled, tmp_path, timeout=60, kernel="python3")
    assert completed
    total, maximum = grade.score(executed, report)
    assert (total, maximum) == (expected, 100)
    assert all(t["status"] == "pass" for t in report["tests"]) == (expected == 100)


def test_main_no_grade_when_nothing_ran(tmp_path, monkeypatch, capsys):
    (tmp_path / "demo.ipynb").write_text(json.dumps(nb(None, "def add(a, b):\n    return a + b")))
    (tmp_path / "homework.json").write_text(json.dumps(CONFIG))
    monkeypatch.chdir(tmp_path)
    code = grade.main(["--source", str(tmp_path), "--kernel", "no-such-kernel"])
    out = capsys.readouterr().out
    assert code == 2 and "GRADE" not in out and "оценка не ставится" in out
    result = json.loads((tmp_path / "grade.json").read_text())
    assert result["graded"] is False and result["score"] is None


def test_score_counts_cell_points_evenly():
    report = {"tests": [{"cell": 0, "name": "a", "at": 0},
                        {"cell": 0, "name": "b", "at": 1},
                        {"cell": 0, "name": "c", "at": 2}],
              "points": {0: 50}}
    executed = nb("x", "x", "x")
    executed["cells"][0]["outputs"] = [{"output_type": "stream", "text": ["ok"], "name": "stdout"}]
    executed["cells"][1]["outputs"] = [{"output_type": "error", "ename": "AssertionError", "evalue": "не сошлось",
                                        "traceback": ["..."]}]
    executed["cells"][2]["execution_count"] = None  # не выполнялась — тоже не зачёт
    assert grade.score(executed, report) == (17, 50)
    assert [t["status"] for t in report["tests"]] == ["pass", "fail", "not run"]
    assert report["tests"][1]["error"] == "AssertionError: не сошлось"


def test_score_rounds_half_up_once():
    report = {"tests": [{"cell": 0, "name": "a", "at": 0}, {"cell": 0, "name": "b", "at": 1}],
              "points": {0: 25}}
    executed = nb("x", "y")
    executed["cells"][0]["outputs"] = [{"output_type": "stream", "text": ["ok"], "name": "stdout"}]
    executed["cells"][1]["outputs"] = [{"output_type": "error", "ename": "AssertionError", "evalue": "x",
                                        "traceback": ["..."]}]
    assert grade.score(executed, report) == (13, 25)  # 12.5 — вверх, а не к чётному
