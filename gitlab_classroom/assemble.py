"""Сборка эталонного проекта домашки dl-ftiad/hw/hw-<имя>.

Файлы эталона — а точнее тот же их набор, что уйдёт каждому студенту:
  * ноутбук и прочие файлы шаблона с GitHub (fintech-dl-hse/hw-<имя>), без .github/;
  * .gitlab-ci.yml — канонический стуб пайплайна студента;
  * homework.json — что и как проверять (читает grade.py);
  * gitlab_classroom/grade.py и hook.py — то, что выполняется в пайплайне;
  * README.md с инструкцией для студента.
"""

import json
import subprocess
import tempfile
from pathlib import Path

from .settings import PACKAGE_DIR, TEMPLATES_DIR

SKIP_DIRS = {".git", ".github"}
RUNNER_FILES = ("gitlab_classroom/__init__.py", "gitlab_classroom/grade.py", "gitlab_classroom/hook.py")
README_REPLACE_BELOW = 100  # символов: шаблонный README короче — заменяем инструкцией


def clone_template(hw, github_token, dest):
    """Клонирует шаблон домашки с GitHub (depth 1). Токен в вывод не попадает."""
    url = f"https://github.com/{hw.template_repo}.git"
    if github_token:
        url = f"https://{github_token}@github.com/{hw.template_repo}.git"
    result = subprocess.run(["git", "clone", "--quiet", "--depth", "1", url, str(dest)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise SystemExit(f"Не склонировался {hw.template_repo}: "
                         f"{result.stderr.replace(github_token or '@@', '***').strip()}")
    return dest


def template_files(template_dir):
    """Файлы шаблона: путь -> байты, без .git и .github."""
    files = {}
    for path in sorted(Path(template_dir).rglob("*")):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(template_dir).parts):
            continue
        files[path.relative_to(template_dir).as_posix()] = path.read_bytes()
    return files


def render_stub(hw, settings):
    template = (TEMPLATES_DIR / "student.gitlab-ci.yml").read_text(encoding="utf-8")
    return template.format(hw_id=hw.hw_id, tags=", ".join(hw.tags), python=hw.python,
                           host=settings.gitlab_host, group=settings.group)


def render_readme(hw, settings):
    template = (TEMPLATES_DIR / "student.README.md").read_text(encoding="utf-8")
    return template.format(hw_id=hw.hw_id, notebook=hw.notebook, year=settings.year)


def build_files(hw, settings, template_dir):
    """Полный набор файлов эталона: путь -> содержимое (str или bytes)."""
    files = dict(template_files(template_dir))
    if len(files.get("README.md", b"")) < README_REPLACE_BELOW:
        del files["README.md"]
    files["README.md"] = render_readme(hw, settings)
    files[".gitlab-ci.yml"] = render_stub(hw, settings)
    files["homework.json"] = json.dumps(hw.shipped_config(), ensure_ascii=False, indent=2) + "\n"
    for name in RUNNER_FILES:
        files[name] = (PACKAGE_DIR / Path(name).name).read_text(encoding="utf-8")
    return dict(sorted(files.items()))


def check_notebook(hw, template_dir):
    """Сверяет описание домашки с шаблонным ноутбуком. Возвращает отчёт для печати."""
    from .grade import cell_text, split_test_cell  # noqa: WPS433 — grade.py автономен, импорт без окружения

    notebook = json.loads((Path(template_dir) / hw.notebook).read_text(encoding="utf-8"))
    problems = []
    for marker in hw.solution_markers:
        hits = [i for i, c in enumerate(notebook["cells"]) if c["cell_type"] == "code" and marker in cell_text(c)]
        if not hits:
            problems.append(f"маркер решения не найден в ноутбуке: {marker}")
    lines = [f"Ноутбук {hw.notebook}: {len(notebook['cells'])} ячеек"]
    for idx, points in sorted(hw.test_cells.items()):
        cell = notebook["cells"][idx]
        if cell["cell_type"] != "code":
            problems.append(f"ячейка {idx} — не код, а {cell['cell_type']}")
            continue
        setup, tests = split_test_cell(cell_text(cell))
        if not tests:
            problems.append(f"ячейка {idx}: нет вызовов test_*() на верхнем уровне — будет считаться одним тестом")
        lines.append(f"  ячейка {idx}: {points:g} баллов, тестов: {len(tests) or 1}"
                     f" ({', '.join(tests) or 'целиком'})")
    total = sum(hw.test_cells.values())
    if total != 100:
        problems.append(f"сумма баллов {total:g}, а не 100")
    return lines, problems


def plan_commit(existing, files, delete_extras=True):
    """Действия для commits API: только изменившееся. existing — путь -> bytes.

    delete_extras=False — не удалять файлы, которых нет в files (так обновляют
    репозитории студентов: ноутбук с решением не трогаем).
    """
    actions = []
    for path, content in files.items():
        data = content.encode("utf-8") if isinstance(content, str) else content
        if existing.get(path) == data:
            continue
        try:
            text = data.decode("utf-8")
            action = {"action": "create" if path not in existing else "update", "file_path": path, "content": text}
        except UnicodeDecodeError:
            import base64  # noqa: WPS433

            action = {"action": "create" if path not in existing else "update", "file_path": path,
                      "content": base64.b64encode(data).decode("ascii"), "encoding": "base64"}
        actions.append(action)
    if delete_extras:
        for path in existing:
            if path not in files:
                actions.append({"action": "delete", "file_path": path})
    return actions


def fetch_existing(gl, project_id):
    """Содержимое всех файлов проекта: путь -> bytes."""
    return {path: gl.read_file(project_id, path) for path in gl.repository_tree(project_id)}


def with_template(hw, settings, fn):
    """Клонирует шаблон во временную папку и передаёт её в fn."""
    with tempfile.TemporaryDirectory(prefix="gitlab-classroom-") as tmp:
        clone_template(hw, settings.github_token, tmp)
        return fn(Path(tmp))
