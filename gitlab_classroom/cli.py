"""Команды утилиты: python3 -m gitlab_classroom <команда> --help."""

import argparse
import sys
from collections import Counter

from .assemble import build_files, check_notebook, fetch_existing, plan_commit, with_template
from .gitlab_api import DEVELOPER, GUEST, REPORTER, ROLE_NAMES, GitLab
from .settings import all_homeworks, load_homework, load_settings


def say(dry_run, text):
    print(("→ " if dry_run else "✓ ") + text)


def root_group(gl, settings):
    group = gl.group_by_path(settings.group)
    if group is None:
        raise SystemExit(f"Группа {settings.group} не найдена на {settings.gitlab_url}")
    return group


def ensure_subgroup(gl, dry_run, parent_id, path, name):
    """Подгруппа потока/исходников; в dry-run отсутствующая подгруппа остаётся None."""
    if dry_run:
        found = next((g for g in gl.get_all(f"/groups/{parent_id}/subgroups", search=path) if g["path"] == path), None)
        if found is None:
            print(f"→ создать подгруппу {path}")
        return found
    group, created = gl.ensure_subgroup(parent_id, path, name)
    say(False, f"подгруппа {group['full_path']}: {'создана' if created else 'на месте'}")
    return group


def role_or_none(access):
    return ROLE_NAMES.get(access, "нет")


def plan_role(access, target, what):
    """Строка плана: что уже есть и куда приводим (или «достаточно», если доступ не ниже)."""
    current = role_or_none(access)
    if access is not None and access >= target:
        return f"{what} {current} — достаточно"
    return f"{what} {current} → {ROLE_NAMES[target]}"


def students_word(n):
    """1 студент, 2 студента, 5 студентов."""
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return "студент"
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return "студента"
    return "студентов"


def ensure_student(gl, dry_run, settings, year_group, hw_group, user):
    """Подгруппа <год>/<ник> с ролью Developer и Reporter на hw/. При применении возвращает подгруппу."""
    nick = user["username"]
    if dry_run:
        if year_group is None:
            print(f"→ {nick}: создать подгруппу {settings.students_group}/{nick}, Developer")
        else:
            subgroup = gl.group_by_path(f"{year_group['full_path']}/{nick}")
            if subgroup:
                access = gl.effective_access(subgroup["id"], user["id"])
                print(f"→ {nick}: {plan_role(access, DEVELOPER, 'подгруппа ' + subgroup['full_path'] + ', доступ')}")
            else:
                print(f"→ {nick}: создать подгруппу {settings.students_group}/{nick}, Developer")
    else:
        subgroup, created = gl.ensure_subgroup(year_group["id"], nick, user["name"])
        action = gl.ensure_member(subgroup["id"], user["id"], DEVELOPER)
        say(False, f"{nick}: подгруппа {subgroup['full_path']} {'создана' if created else 'на месте'}, "
                   f"Developer — {action}")
    if hw_group is not None:
        if dry_run:
            access = gl.effective_access(hw_group["id"], user["id"])
            print(f"→ {nick}: {plan_role(access, REPORTER, 'доступ к ' + hw_group['full_path'])}")
        else:
            action = gl.ensure_member(hw_group["id"], user["id"], REPORTER)
            say(False, f"{nick}: Reporter на {hw_group['full_path']} — {action}")
    return None if dry_run else subgroup


def students_of(gl, root):
    """Ростер: гости корневой группы (студенты), без ботов и владельцев."""
    members = gl.members(root["id"])
    return [m for m in members if m["access_level"] == GUEST and not m.get("bot") and "bot" not in m["username"]]


def cmd_info(gl, settings, args):
    root = root_group(gl, settings)
    roles = Counter(ROLE_NAMES.get(m["access_level"], m["access_level"]) for m in gl.members(root["id"]))
    print(f"{root['full_path']} (id {root['id']}): " + ", ".join(f"{role} — {n}" for role, n in roles.items()))
    for path in (settings.hw_group, settings.students_group):
        group = gl.group_by_path(path)
        if group is None:
            print(f"  {path}: нет")
            continue
        subgroups = gl.get_all(f"/groups/{group['id']}/subgroups")
        projects = gl.get_all(f"/groups/{group['id']}/projects", include_subgroups="true")
        print(f"  {path}: подгрупп {len(subgroups)}, проектов {len(projects)}")
        for project in projects:
            print(f"    {project['path_with_namespace']}  {project['web_url']}")


def cmd_roster(gl, settings, args):
    root = root_group(gl, settings)
    hw_group = ensure_subgroup(gl, not args.apply, root["id"], "hw", "hw")
    year_group = ensure_subgroup(gl, not args.apply, root["id"], settings.year, settings.year)
    students = students_of(gl, root)
    print(f"Студентов в ростере (гости {root['full_path']}): {len(students)}")
    for user in students:
        ensure_student(gl, not args.apply, settings, year_group, hw_group, user)
    print("Ничего не изменено — это план. Для применения добавьте --apply." if not args.apply else "Готово.")


def cmd_check(gl, settings, args):
    hw = load_homework(args.homework)

    def report(template_dir):
        lines, problems = check_notebook(hw, template_dir)
        print("\n".join(lines))
        return problems

    problems = with_template(hw, settings, report)
    for problem in problems:
        print(f"ПРОБЛЕМА: {problem}")
    return 1 if problems else 0


def cmd_sync(gl, settings, args):
    hw = load_homework(args.homework)
    root = root_group(gl, settings)
    hw_group = ensure_subgroup(gl, args.dry_run, root["id"], "hw", "hw")
    project = gl.project_by_path(settings.source_project(hw))
    if project is not None and not args.dry_run:
        gl.edit_project(project["id"], builds_access_level="disabled")

    def files_of(template_dir):
        lines, problems = check_notebook(hw, template_dir)
        print("\n".join(lines))
        if problems:
            raise SystemExit("Описание домашки не сходится с шаблоном:\n  " + "\n  ".join(problems))
        files = build_files(hw, settings, template_dir)
        # Стуб уезжает всем студентам: битый YAML означал бы упавшие пайплайны у всего потока.
        valid, errors, warnings = gl.lint_ci(files[".gitlab-ci.yml"], project["id"] if project else None)
        if not valid:
            raise SystemExit(".gitlab-ci.yml не проходит линт GitLab:\n  " + "\n  ".join(errors))
        print(".gitlab-ci.yml: линт OK" + (f" (предупреждения: {'; '.join(warnings)})" if warnings else ""))
        return files

    files = with_template(hw, settings, files_of)
    if args.dry_run:
        if project is None:
            print(f"→ создать проект {settings.source_project(hw)} (private, CI выключен)")
        print(f"→ записать {len(files)} файлов в {settings.source_project(hw)}:")
        for path in files:
            print(f"    {path}")
        return 0

    if project is None:
        project = gl.create_project(hw_group["id"], hw.hw_id, hw.hw_id, builds_access_level="disabled",
                                    auto_devops_enabled=False)
        say(False, f"проект {project['path_with_namespace']} создан")
    existing = fetch_existing(gl, project["id"])
    actions = plan_commit(existing, files)
    commit = gl.commit(project["id"], f"{hw.hw_id}: эталон для GitLab-класса", actions,
                       start_branch="main" if existing else None)
    if commit is None:
        print(f"{settings.source_project(hw)}: изменений нет")
    else:
        print(f"{settings.source_project(hw)}: коммит {commit['short_id']}, действий {len(actions)}")
        for action in actions:
            print(f"    {action['action']:6} {action['file_path']}")
    print(project["web_url"])
    return 0


def cmd_release(gl, settings, args):
    hw = load_homework(args.homework)
    source = gl.project_by_path(settings.source_project(hw))
    if source is None:
        raise SystemExit(f"Эталон {settings.source_project(hw)} не найден — сначала sync {hw.name}")
    files = fetch_existing(gl, source["id"])
    if not files:
        raise SystemExit(f"Эталон {settings.source_project(hw)} пуст")
    actions = plan_commit({}, files)
    # Ноутбук с заданием — единственный файл, который студент пишет сам; при обновлении его не трогаем.
    infra = {path: content for path, content in files.items() if path != hw.notebook}

    root = root_group(gl, settings)
    hw_group = gl.group_by_path(settings.hw_group)
    year_group = ensure_subgroup(gl, not args.apply, root["id"], settings.year, settings.year)
    if args.all:
        users = students_of(gl, root)
    else:
        users = [u for nick in args.student for u in gl.get_all("/users", username=nick)]
        missing = set(args.student) - {u["username"] for u in users}
        if missing:
            raise SystemExit(f"Не найдены в GitLab: {', '.join(sorted(missing))} (нужно войти на git.cs.hse.ru)")
    print(f"Выдача {hw.hw_id}: {len(users)} {students_word(len(users))}")
    for user in users:
        nick = user["username"]
        subgroup = ensure_student(gl, not args.apply, settings, year_group, hw_group, user)
        path = settings.student_project(hw, nick)
        project = gl.project_by_path(path)
        if project is not None:
            update_existing(gl, args, hw, nick, path, project, infra)
            continue
        if not args.apply:
            print(f"→ {nick}: создать {path}, защитить main, разрешить job token")
            continue
        project = gl.create_project(subgroup["id"], hw.hw_id, hw.hw_id, builds_access_level="enabled",
                                    auto_devops_enabled=False, auto_cancel_pending_pipelines="enabled")
        gl.protect_branch(project["id"])
        gl.commit(project["id"], f"{hw.hw_id}: выдача домашки", actions)
        gl.allow_job_token(source["id"], project["id"])
        print(f"  ✓ {nick}: {project['web_url']}")
    if not args.apply:
        print("Ничего не изменено — это план. Для применения добавьте --apply.")
    return 0


def update_existing(gl, args, hw, nick, path, project, infra):
    """Уже выданный проект: с --update подтягивает инфраструктуру (всё, кроме ноутбука) до эталона."""
    changes = plan_commit(fetch_existing(gl, project["id"]), infra, delete_extras=False)
    if not changes:
        print(f"  {nick}: {path} на месте")
        return
    names = ", ".join(c["file_path"] for c in changes)
    if not args.update:
        print(f"  {nick}: {path} уже есть, отличается от эталона ({names}) — обновить: --update")
    elif args.apply:
        gl.commit(project["id"], f"{hw.hw_id}: обновление автопроверки", changes)
        print(f"  ✓ {nick}: {path} обновлён ({names})")
    else:
        print(f"→ {nick}: обновить {path} ({names})")


def build_parser():
    parser = argparse.ArgumentParser(prog="gitlab-classroom",
                                     description="Выдача и автопроверка домашек в GitLab ФКН")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="что сейчас в группе").set_defaults(fn=cmd_info)
    roster = sub.add_parser("roster", help="подгруппы 2027/<ник> и права студентов")
    roster.add_argument("--apply", action="store_true", help="изменить, а не только показать план")
    roster.set_defaults(fn=cmd_roster)
    check = sub.add_parser("check", help="сверить описание домашки с шаблонным ноутбуком")
    check.add_argument("homework", help=f"имя домашки без hw- ({', '.join(all_homeworks())})")
    check.set_defaults(fn=cmd_check)
    sync = sub.add_parser("sync", help="собрать эталон dl-ftiad/hw/hw-<имя>")
    sync.add_argument("homework")
    sync.add_argument("--dry-run", action="store_true", help="показать файлы, ничего не записывая")
    sync.set_defaults(fn=cmd_sync)
    release = sub.add_parser("release", help="выдать домашку студентам: 2027/<ник>/hw-<имя>")
    release.add_argument("homework")
    who = release.add_mutually_exclusive_group(required=True)
    who.add_argument("--student", action="append", default=[], metavar="NICK", help="ник студента (можно несколько)")
    who.add_argument("--all", action="store_true", help="все студенты ростера")
    release.add_argument("--apply", action="store_true", help="изменить, а не только показать план")
    release.add_argument("--update", action="store_true",
                         help="уже выданные проекты: подтянуть всё, кроме ноутбука, до эталона")
    release.set_defaults(fn=cmd_release)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    settings = load_settings()
    gl = GitLab(settings.gitlab_url, settings.token)
    try:
        return args.fn(gl, settings, args)
    except Exception as e:  # noqa: BLE001 — ошибка API должна читаться, а не стеком
        if hasattr(e, "status"):
            print(f"Ошибка GitLab: {e}", file=sys.stderr)
            return 1
        raise
