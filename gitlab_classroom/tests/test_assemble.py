"""План коммита по хешам файлов и сверка описания домашки с шаблоном."""

import hashlib
import json

from gitlab_classroom import assemble
from gitlab_classroom.settings import Homework, Settings

HW = Homework(name="demo", notebook="demo.ipynb", solution_markers=("def add(a, b):",),
              test_cells={2: 100}, tags=("course-cpu",), python="python3")


def git_blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_blob_id_matches_git():
    assert assemble.blob_id("привет\n") == git_blob("привет\n".encode("utf-8"))


def test_plan_commit_compares_by_hash_without_reading_files():
    tree = {"a.txt": git_blob(b"same\n"), "old.txt": git_blob(b"x\n")}
    actions = assemble.plan_commit({"a.txt": "same\n", "b.txt": "new\n", "c.bin": b"\xff\x00"}, tree)
    assert [(a["action"], a["file_path"]) for a in actions] == [
        ("create", "b.txt"), ("create", "c.bin"), ("delete", "old.txt")]
    assert actions[1]["encoding"] == "base64"  # не-UTF-8 уходит в base64
    assert [a["file_path"] for a in assemble.plan_commit({"a.txt": "same\n"}, tree, delete_extras=False)] == []


def test_plan_commit_updates_changed_file():
    tree = {"a.txt": git_blob(b"before\n")}
    assert assemble.plan_commit({"a.txt": "after\n"}, tree) == [
        {"action": "update", "file_path": "a.txt", "content": "after\n"}]


def notebook(*cells):
    return {"cells": list(cells), "metadata": {}, "nbformat": 4, "nbformat_minor": 5}


def code(source):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": source}


def test_check_notebook_reports_out_of_range_and_mixed_cells(tmp_path):
    nb = notebook(code("print('x')"),
                  code("def add(a, b):\n    raise NotImplementedError"),
                  code("def test_a():\n    pass\n\n\ntest_a()\nprint('OK')"),
                  code("def sub(a, b):\n    return a - b\n\n\ndef test_b():\n    pass\n\n\ntest_b()"))
    (tmp_path / "demo.ipynb").write_text(json.dumps(nb))
    lines, problems = assemble.check_notebook(HW, tmp_path)
    assert not problems and "  ячейка 2: 100 баллов, тестов: 1 (test_a)" in lines

    bad = Homework(name="demo", notebook="demo.ipynb", solution_markers=("def add(a, b):",),
                   test_cells={7: 50, 1: 50}, tags=("course-cpu",), python="python3")
    _, problems = assemble.check_notebook(bad, tmp_path)
    assert problems == ["ячейка 1 — и решение, и тестовая: баллы не будут учтены", "ячейка 7 — за пределами ноутбука (4 ячеек)"]


def test_build_files_always_ships_student_readme(tmp_path):
    (tmp_path / "demo.ipynb").write_text(json.dumps(notebook(code("print(1)"))))  # шаблон без README.md
    settings = Settings(gitlab_url="https://git.example", token="x", group="g", year="2027", github_token="")
    files = assemble.build_files(HW, settings, tmp_path)
    assert files["README.md"].startswith("# Домашняя работа `hw-demo`")
    assert set(assemble.RUNNER_FILES) <= set(files)
    assert "git.example/g/hw/hw-demo.git" in files[".gitlab-ci.yml"]
