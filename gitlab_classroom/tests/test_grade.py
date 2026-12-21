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
    return {"cells": [code(src) if src is not None else {"cell_type": "markdown", "metadata": {}, "source": "текст"}
                      for src in sources], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}


def code(source):
    return {"cell_type": "code", "metadata": {}, "execution_count": 1, "outputs": [], "source": source}


CANONICAL = nb(None, "def add(a, b):\n    raise NotImplementedError", TEST_CELL, "print('демо')")


def test_split_test_cell_keeps_setup_and_drops_ok_prints():
    setup, tests = grade.split_test_cell(TEST_CELL)
    assert tests == ["test_add", "test_zero"]
    assert "def test_add" in setup and "def test_zero" in setup
    assert "print(" not in setup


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


def test_assemble_falls_back_to_template_when_solution_missing():
    assembled, report = grade.assemble(CANONICAL, nb(None, "print('нет решения')"), CONFIG)
    assert "raise NotImplementedError" in grade.cell_text(assembled["cells"][1])
    assert report["solutions"][0]["found"] is False


def test_assemble_clears_student_outputs():
    noisy = code("def add(a, b):\n    return a + b")
    noisy["outputs"] = [{"output_type": "stream", "text": ["OK\n"], "name": "stdout"}]
    assembled, _ = grade.assemble(CANONICAL, nb(None, noisy), CONFIG)
    assert assembled["cells"][1]["outputs"] == []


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
