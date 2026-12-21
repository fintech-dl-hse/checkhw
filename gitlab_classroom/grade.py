#!/usr/bin/env python3
"""Автопроверка домашки в пайплайне студента.

Ноутбук для проверки собирается заново: ячейки с решением берутся из ноутбука
студента (находятся по маркерам из homework.json — определение класса или
функции из задания), всё остальное — из эталонного ноутбука домашки: тестовые
ячейки, импорты, демонстрации. Правки тестов в ноутбуке студента ни на что не
влияют.

Каждый тест эталона выполняется отдельной ячейкой: напечатать «OK» вместо
прохождения теста нельзя, засчитывается только отсутствие ошибки в ячейке.

Итог — построчный отчёт в stdout с последней строкой `GRADE X/Y` (целые
баллы); тот же расклад пишется в grade.json, выполненный ноутбук — в
executed.ipynb.

Зависимости окружения раннера: nbformat, nbclient, ipykernel и библиотеки самой
домашки (torch и т.п.).
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path

# Вызов теста на верхнем уровне ячейки: test_xxx() — и print("OK..."), который
# в эталоне идёт следом и в проверке не нужен.
TEST_CALL = re.compile(r"^(test_\w+)\(\s*\)\s*(?:#.*)?$")
PRINT_AFTER = re.compile(r"^print\(.*\)\s*(?:#.*)?$")

TIMEOUT_ERROR = {
    "ename": "TimeoutError",
    "evalue": "ячейка выполнялась дольше лимита",
    "traceback": [],
}


def cell_text(cell):
    source = cell["source"]
    return "".join(source) if isinstance(source, list) else source


def split_test_cell(text):
    """Делит тестовую ячейку на обвязку (импорты, определения) и список тестов."""
    setup, tests, lines, i = [], [], text.splitlines(), 0
    while i < len(lines):
        match = TEST_CALL.match(lines[i])
        if match:
            tests.append(match.group(1))
            i += 1
            if i < len(lines) and PRINT_AFTER.match(lines[i]):
                i += 1
            continue
        setup.append(lines[i])
        i += 1
    return "\n".join(setup), tests


def clear_outputs(cell):
    cell = copy.deepcopy(cell)
    if cell["cell_type"] == "code":
        cell["outputs"] = []
        cell["execution_count"] = None
        cell["metadata"].pop("execution", None)
    return cell


def code_cell(source):
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": source.splitlines(keepends=True),
    }


def find_solution_cell(student_nb, marker):
    for cell in student_nb["cells"]:
        if cell["cell_type"] == "code" and marker in cell_text(cell):
            return cell
    return None


def assemble(canonical_nb, student_nb, config):
    """Собирает ноутбук к выполнению и отчёт о сборке.

    config — homework.json из эталонного проекта: notebook, solution_markers,
    test_cells (номер ячейки эталона -> баллы).
    """
    markers = config["solution_markers"]
    test_cells = {int(k): v for k, v in config["test_cells"].items()}
    report = {"solutions": [], "tests": [], "points": {}}
    cells = []
    for idx, cell in enumerate(canonical_nb["cells"]):
        text = cell_text(cell) if cell["cell_type"] == "code" else ""
        marker = next((m for m in markers if m in text), None)
        if marker is not None:
            student_cell = find_solution_cell(student_nb, marker)
            text = cell_text(student_cell) if student_cell is not None else ""
            report["solutions"].append({"marker": marker, "found": student_cell is not None,
                                        "todo": "NotImplementedError" in text, "at": len(cells)})
            cells.append(clear_outputs(student_cell if student_cell is not None else cell))
        elif idx in test_cells:
            setup, tests = split_test_cell(text)
            if setup.strip():
                cells.append(code_cell(setup))
            if tests:
                for name in tests:
                    report["tests"].append({"cell": idx, "name": name, "at": len(cells)})
                    cells.append(code_cell(f"{name}()"))
            else:
                # Вызовов на верхнем уровне нет — ячейка считается одним тестом.
                report["tests"].append({"cell": idx, "name": f"ячейка {idx}", "at": len(cells)})
                cells.append(clear_outputs(cell))
            report["points"][idx] = float(test_cells[idx])
        else:
            cells.append(clear_outputs(cell))
    nb = copy.deepcopy(canonical_nb)
    nb["cells"] = cells
    return nb, report


def error_of(cell):
    for output in cell.get("outputs", []):
        if output.get("output_type") == "error":
            return output
    return None


def describe_error(output):
    value = str(output.get("evalue", "")).strip().splitlines()
    value = value[0] if value else ""
    return f"{output.get('ename', 'Error')}: {value}"[:300]


def score(executed_nb, report):
    """Оценивает выполненный ноутбук: баллы ячейки делятся поровну между её тестами."""
    per_cell = {}
    for test in report["tests"]:
        cell = executed_nb["cells"][test["at"]]
        output = error_of(cell)
        ran = bool(cell.get("outputs")) or cell.get("execution_count") is not None
        test["status"] = "not run" if not ran and output is None else ("fail" if output is not None else "pass")
        test["error"] = describe_error(output) if output is not None else None
        per_cell.setdefault(test["cell"], []).append(test["status"] == "pass")

    total = 0
    for idx, passed in per_cell.items():
        points = report["points"][idx]
        total += round(points * sum(passed) / len(passed))
    maximum = sum(report["points"].values())
    return total, round(maximum)


def execute(nb, cwd, timeout, kernel):
    """Выполняет ноутбук; возвращает (выполненный ноутбук, выполнился ли до конца)."""
    import nbformat  # импорты здесь: скрипт нужен и без окружения раннера (тесты сборки)
    import nbclient

    for cell in nb["cells"]:  # nbclient ждёт source одной строкой, а не списком строк
        if isinstance(cell["source"], list):
            cell["source"] = "".join(cell["source"])
    nb = nbformat.from_dict(nb)
    client = nbclient.NotebookClient(
        nb,
        timeout=timeout,
        kernel_name=kernel,
        resources={"metadata": {"path": str(cwd)}},
        allow_errors=True,
        interrupt_on_timeout=True,
        error_on_timeout=TIMEOUT_ERROR,
    )
    try:
        client.execute()
    except Exception as e:  # ядро умерло — оцениваем то, что успело выполниться
        print(f"Выполнение прервано: {type(e).__name__}: {e}")
        return nb, False
    return nb, True


def print_report(student_nb_name, report, total, maximum, executed_nb, completed):
    print(f"Автопроверка домашки: ноутбук {student_nb_name}")
    print()
    print("Решение:")
    for solution in report["solutions"]:
        if not solution["found"]:
            print(f"  - {solution['marker']} — НЕ НАЙДЕНО в ноутбуке, ячейка осталась как в шаблоне")
            continue
        output = error_of(executed_nb["cells"][solution["at"]]) if executed_nb is not None else None
        if output is not None:
            print(f"  - {solution['marker']} — найдено, но при выполнении ячейки ошибка: {describe_error(output)}")
        elif solution["todo"]:
            print(f"  - {solution['marker']} — найдено, но внутри остался raise NotImplementedError")
        else:
            print(f"  - {solution['marker']} — найдено")
    print()
    print("Тесты:")
    for test in report["tests"]:
        if test["status"] == "pass":
            print(f"  PASS  {test['name']}")
        elif test["status"] == "not run":
            print(f"  FAIL  {test['name']} — не выполнен: {note_not_run(completed)}")
        else:
            print(f"  FAIL  {test['name']} — {test['error']}")
    passed = sum(t["status"] == "pass" for t in report["tests"])
    print()
    print(f"Итого: {passed}/{len(report['tests'])} тестов, {total}/{maximum} баллов")
    print(f"GRADE {total}/{maximum}")


def note_not_run(completed):
    return "ядро Python упало или время вышло" if not completed else "нет вывода"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", required=True, type=Path, help="клон эталонного проекта dl-ftiad/hw/hw-<имя>")
    parser.add_argument("--timeout", type=int, default=600, help="лимит на ячейку, секунды")
    parser.add_argument("--kernel", default="python3", help="имя ядра jupyter в окружении раннера")
    parser.add_argument("--executed", default="executed.ipynb", help="куда записать выполненный ноутбук")
    args = parser.parse_args(argv)

    config = json.loads((args.source / "homework.json").read_text(encoding="utf-8"))
    student_nb_path = Path(config["notebook"])
    if not student_nb_path.is_file():
        print(f"Ноутбук {student_nb_path} не найден в репозитории. Проверка невозможна.")
        return 2
    canonical = json.loads((args.source / config["notebook"]).read_text(encoding="utf-8"))
    student = json.loads(student_nb_path.read_text(encoding="utf-8"))

    nb, report = assemble(canonical, student, config)
    executed, completed = execute(nb, Path.cwd(), args.timeout, args.kernel)
    total, maximum = score(executed, report)

    print_report(config["notebook"], report, total, maximum, executed, completed)
    Path(args.executed).write_text(json.dumps(executed, ensure_ascii=False, indent=1), encoding="utf-8")
    Path("grade.json").write_text(
        json.dumps(
            {
                "homework": config.get("name"),
                "notebook": config["notebook"],
                "score": total,
                "max": maximum,
                "tests": report["tests"],
                "solutions": report["solutions"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if not any(t["status"] != "not run" for t in report["tests"]):
        print("Ни один тест не выполнен — окружение раннера сломано, оценка не ставится.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
