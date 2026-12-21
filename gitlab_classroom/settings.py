"""Настройки из окружения и описания домашек.

Токен и адрес GitLab — те же переменные, что пишет роль fintech-dl-course:

    set -a; . ~/.config/fintech-dl-course/gitlab.env; set +a
"""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
HOMEWORKS_DIR = PACKAGE_DIR / "homeworks"
TEMPLATES_DIR = PACKAGE_DIR / "templates"
REPO_ROOT = PACKAGE_DIR.parent

TOKEN_VARS = ("FINTECH_DL_COURSE_GITLAB_OWNER_TOKEN", "GITLAB_TOKEN")
DEFAULT_RUNNER_PYTHON = "/data/bin/miniconda3/envs/jupyter-actions/bin/python"
TEMPLATE_ORG = "fintech-dl-hse"


@dataclass(frozen=True)
class Homework:
    name: str
    notebook: str
    solution_markers: tuple
    test_cells: dict
    tags: tuple
    python: str

    @property
    def hw_id(self):
        return f"hw-{self.name}"

    @property
    def template_repo(self):
        return f"{TEMPLATE_ORG}/{self.hw_id}"

    def shipped_config(self):
        """homework.json в эталонном проекте — его читает grade.py в пайплайне."""
        points = lambda v: int(v) if float(v).is_integer() else v  # noqa: E731
        return {
            "name": self.name,
            "notebook": self.notebook,
            "solution_markers": list(self.solution_markers),
            "test_cells": {str(k): points(v) for k, v in sorted(self.test_cells.items())},
        }


def load_homework(name):
    name = name.removeprefix("hw-")
    path = HOMEWORKS_DIR / f"{name}.json"
    if not path.is_file():
        known = ", ".join(sorted(p.stem for p in HOMEWORKS_DIR.glob("*.json")))
        raise SystemExit(f"Домашка {name} не описана в {HOMEWORKS_DIR} (есть: {known})")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Homework(
        name=name,
        notebook=raw["notebook"],
        solution_markers=tuple(raw["solution_markers"]),
        test_cells={int(k): float(v) for k, v in raw["test_cells"].items()},
        tags=tuple(raw.get("tags", ("course-cpu",))),
        python=raw.get("python", DEFAULT_RUNNER_PYTHON),
    )


def all_homeworks():
    return sorted(p.stem for p in HOMEWORKS_DIR.glob("*.json"))


@dataclass(frozen=True)
class Settings:
    gitlab_url: str
    token: str
    group: str
    year: str
    github_token: str

    @property
    def gitlab_host(self):
        return re.sub(r"^https?://", "", self.gitlab_url)

    @property
    def hw_group(self):
        return f"{self.group}/hw"

    @property
    def students_group(self):
        return f"{self.group}/{self.year}"

    def student_group(self, nick):
        return f"{self.students_group}/{nick}"

    def source_project(self, hw):
        return f"{self.hw_group}/{hw.hw_id}"

    def student_project(self, hw, nick):
        return f"{self.students_group}/{nick}/{hw.hw_id}"

    def source_url(self, hw):
        return f"{self.gitlab_url}/{self.source_project(hw)}"

    def student_url(self, hw, nick):
        return f"{self.gitlab_url}/{self.student_project(hw, nick)}"


def github_token_from_remote():
    """PAT организации курса — из URL remote origin рабочей копии checkhw."""
    try:
        url = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "remote", "get-url", "origin"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""
    match = re.match(r"https://([^@]+)@github\.com/", url)
    return match.group(1).split(":")[-1] if match else ""


def load_settings():
    token = next((os.environ[k] for k in TOKEN_VARS if os.environ.get(k)), "")
    if not token:
        raise SystemExit(
            "Нет токена GitLab: задайте FINTECH_DL_COURSE_GITLAB_OWNER_TOKEN "
            "(set -a; . ~/.config/fintech-dl-course/gitlab.env; set +a)"
        )
    return Settings(
        gitlab_url=os.environ.get("GITLAB_URL", "https://git.cs.hse.ru").rstrip("/"),
        token=token,
        group=os.environ.get("GITLAB_CLASSROOM_GROUP", "dl-ftiad"),
        year=os.environ.get("GITLAB_CLASSROOM_YEAR", "2027"),
        github_token=os.environ.get("GITHUB_TOKEN", "") or github_token_from_remote(),
    )
