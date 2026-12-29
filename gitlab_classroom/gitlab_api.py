"""Тонкий клиент GitLab API v4: ретраи, пагинация и доменные операции класса."""

import sys
import time
from urllib.parse import quote

import requests

PER_PAGE = 100

GUEST, REPORTER, DEVELOPER, MAINTAINER, OWNER = 10, 20, 30, 40, 50
ROLE_NAMES = {GUEST: "Guest", REPORTER: "Reporter", DEVELOPER: "Developer", MAINTAINER: "Maintainer", OWNER: "Owner"}

# Проекты в подгруппе студента создаёт только преподаватель (владелец группы).
PROJECT_CREATION_BY_OWNERS = "maintainer"
SUBGROUP_CREATION_BY_OWNERS = "owner"


# Webhook проекта: только события джобов, всё остальное выключено.
JOB_HOOK = {"job_events": True, "push_events": False, "tag_push_events": False,
            "issue_events": False, "merge_requests_events": False, "pipeline_events": False,
            "wiki_page_events": False, "release_events": False, "note_events": False,
            "confidential_issues_events": False, "confidential_note_events": False,
            "deployment_events": False, "feature_flag_events": False, "vulnerability_events": False}


class GitLabError(RuntimeError):
    def __init__(self, method, path, status, body):
        self.status = status
        super().__init__(f"{method} {path} -> {status}: {body}")


class GitLab:
    def __init__(self, base_url, token, timeout=30, retries=4):
        self.api = base_url.rstrip("/") + "/api/v4"
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        self.session.headers["PRIVATE-TOKEN"] = token

    # --- транспорт

    def request(self, method, path, params=None, json=None):
        """Повторяет безопасно: GET/PUT идемпотентны — на 5xx, 429 и сбой сети;
        POST не идемпотентен (создание группы/проекта/члена), поэтому только на 429:
        5xx после фактического создания при повторе дал бы «already taken»."""
        response = None
        for attempt in range(self.retries):
            try:
                response = self.session.request(method, self.api + path, params=params, json=json, timeout=self.timeout)
            except requests.ConnectionError as e:
                if method == "POST" or attempt == self.retries - 1:
                    raise
                print(f"GitLab не отвечает ({e.__class__.__name__}), повторяю…", file=sys.stderr)
                time.sleep(2 * (attempt + 1))
                continue
            if response.status_code < 500 and response.status_code != 429:
                break
            if method == "POST" and response.status_code != 429:
                break
            time.sleep(self.retry_after(response, 2 * (attempt + 1)))
        if response.status_code >= 400:
            raise GitLabError(method, path, response.status_code, response.text[:300])
        return response

    @staticmethod
    def retry_after(response, default):
        try:
            return min(int(response.headers.get("Retry-After", "")), 15)
        except ValueError:
            return default

    def get(self, path, **params):
        return self.request("GET", path, params=params or None).json()

    def get_optional(self, path, **params):
        try:
            return self.get(path, **params)
        except GitLabError as e:
            if e.status == 404:
                return None
            raise

    def get_all(self, path, **params):
        """Постраничный список; пустой ответ или 404 — пустой список."""
        items = []
        for page in range(1, 100):
            try:
                chunk = self.get(path, per_page=PER_PAGE, page=page, **params)
            except GitLabError as e:
                if e.status == 404:
                    break
                raise
            items.extend(chunk)
            if len(chunk) < PER_PAGE:
                break
        return items

    def post(self, path, json=None, **params):
        return self.request("POST", path, params=params or None, json=json).json()

    def put(self, path, json=None, **params):
        return self.request("PUT", path, params=params or None, json=json).json()

    # --- группы и участники

    @staticmethod
    def encoded(path):
        return quote(path, safe="")

    def group_by_path(self, full_path):
        return self.get_optional(f"/groups/{self.encoded(full_path)}")

    @staticmethod
    def subgroup_defaults():
        return {"project_creation_level": PROJECT_CREATION_BY_OWNERS,
                "subgroup_creation_level": SUBGROUP_CREATION_BY_OWNERS,
                "request_access_enabled": False}

    def ensure_subgroup(self, parent_id, path, name, **attrs):
        """Создаёт подгруппу, если её нет. Возвращает (group, created)."""
        attrs = {**self.subgroup_defaults(), **attrs}
        for group in self.get_all(f"/groups/{parent_id}/subgroups", search=path):
            if group["path"] == path:
                return self._align_group(group, attrs), False
        payload = {"name": name, "path": path, "parent_id": parent_id, "visibility": "private", **attrs}
        return self.post("/groups", json=payload), True

    def _align_group(self, group, attrs):
        """Приводит существующую подгруппу к нужным настройкам, если они сбились."""
        needs = {k: v for k, v in attrs.items() if group.get(k) != v}
        return self.put(f"/groups/{group['id']}", json=needs) if needs else group

    def members(self, group_id):
        return self.get_all(f"/groups/{group_id}/members")

    def effective_access(self, group_id, user_id):
        member = self.get_optional(f"/groups/{group_id}/members/all/{user_id}")
        return member["access_level"] if member else None

    def ensure_member(self, group_id, user_id, access_level):
        """Возвращает added / updated / kept.

        Сначала смотрит эффективную роль (с унаследованной): GitLab не позволяет
        дать в подгруппе роль ниже унаследованной от родителя — такое членство
        просто пропускаем, оно и так достаточно.
        """
        effective = self.effective_access(group_id, user_id)
        if effective is not None and effective >= access_level:
            return "kept"
        current = self.get_optional(f"/groups/{group_id}/members/{user_id}")
        if current is None:
            self.post(f"/groups/{group_id}/members", json={"user_id": user_id, "access_level": access_level})
            return "added"
        self.put(f"/groups/{group_id}/members/{user_id}", json={"access_level": access_level})
        return "updated"

    # --- проекты

    def project_by_path(self, full_path):
        return self.get_optional(f"/projects/{self.encoded(full_path)}")

    def create_project(self, namespace_id, path, name, **attrs):
        payload = {"name": name, "path": path, "namespace_id": namespace_id, "visibility": "private",
                   "initialize_with_readme": False, "container_registry_enabled": False, **attrs}
        return self.post("/projects", json=payload)

    def edit_project(self, project_id, **attrs):
        return self.put(f"/projects/{project_id}", json=attrs)

    def repository_tree(self, project_id, ref="main"):
        """Словарь путь файла -> blob_id для ветки; пустой репозиторий — {}."""
        try:
            entries = self.get_all(f"/projects/{project_id}/repository/tree", ref=ref, recursive="true")
        except GitLabError as e:
            if e.status in (404, 400):
                return {}
            raise
        return {e["path"]: e["id"] for e in entries if e["type"] == "blob"}

    def read_file(self, project_id, path, ref="main"):
        response = self.request("GET", f"/projects/{project_id}/repository/files/{self.encoded(path)}/raw",
                                params={"ref": ref})
        return response.content

    def commit(self, project_id, message, actions, branch="main", start_branch=None):
        """Коммит с действиями над файлами; пустой список действий — None."""
        if not actions:
            return None
        payload = {"branch": branch, "commit_message": message, "actions": actions}
        if start_branch:
            payload["start_branch"] = start_branch
        return self.post(f"/projects/{project_id}/repository/commits", json=payload)

    def protect_branch(self, project_id, branch="main", push_access_level=DEVELOPER, merge_access_level=DEVELOPER):
        """main: студент пушит, но не переписывает историю."""
        existing = self.get_all(f"/projects/{project_id}/protected_branches")
        if any(b["name"] == branch for b in existing):
            return
        self.post(f"/projects/{project_id}/protected_branches",
                  json={"name": branch, "push_access_level": push_access_level,
                        "merge_access_level": merge_access_level, "allow_force_push": False})

    def lint_ci(self, content, project_id=None):
        """Проверяет .gitlab-ci.yml на этом инстансе; возвращает (valid, errors, warnings)."""
        path = f"/projects/{project_id}/ci/lint" if project_id else "/ci/lint"
        result = self.post(path, json={"content": content})
        return result["valid"], result["errors"], result["warnings"]

    def ensure_job_hook(self, project_id, url):
        """Webhook джобов проекта -> функция оценок ( hook.py из after_script кладёт оценку только
        если лог уже доехал; обычно строку пишет именно этот webhook). Возвращает added / kept."""
        wanted = {**JOB_HOOK, "url": url}
        for hook in self.get_all(f"/projects/{project_id}/hooks"):
            if hook["url"] == url:
                needs = {k: v for k, v in wanted.items() if hook.get(k) != v}   # API возвращает все ключи
                if needs:
                    self.put(f"/projects/{project_id}/hooks/{hook['id']}", json=needs)
                    return "updated"
                return "kept"
        self.post(f"/projects/{project_id}/hooks", json=wanted)
        return "added"

    def allow_job_token(self, source_project_id, target_project_id):
        """Разрешает джобам проекта target клонировать проект source по CI_JOB_TOKEN."""
        allowed = self.get_all(f"/projects/{source_project_id}/job_token_scope/allowlist")
        if any(p["id"] == target_project_id for p in allowed):
            return "kept"
        self.post(f"/projects/{source_project_id}/job_token_scope/allowlist",
                  json={"target_project_id": target_project_id})
        return "added"
