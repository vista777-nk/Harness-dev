"""Strict local project registry for tool-scoped execution.

The registry is intentionally small: a JSON file under Harness home, canonical
absolute roots, and an explicit tool whitelist per project. It never deletes or
rewrites user files outside its own JSON file.
"""

from __future__ import annotations

import json
import os
import threading
import uuid
from pathlib import Path

from pydantic import ValidationError

from .config import utc_now
from .models import Project, ProjectCreate

REGISTRY_VERSION = 1
SUPPORTED_TOOLS = frozenset({"run_command", "list_files", "read_file"})


class ProjectRegistryError(RuntimeError):
    """Raised when the registry cannot be trusted or a project is invalid."""

    def __init__(self, message: str, *, http_status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status


def _reject_file_root(path: Path) -> None:
    if path == Path(path.anchor):
        raise ProjectRegistryError("项目根不能是文件系统根。")


class ProjectRegistry:
    """A serialized JSON registry with canonical project roots."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _load(self) -> list[Project]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ProjectRegistryError(
                f"无法读取项目登记：{exc}", http_status=500
            ) from exc
        if not isinstance(raw, dict):
            raise ProjectRegistryError("项目登记必须是 JSON 对象", http_status=500)
        unknown = sorted(set(raw) - {"version", "projects"})
        if unknown:
            raise ProjectRegistryError(
                f"项目登记包含未知字段：{'、'.join(unknown)}", http_status=500
            )
        if raw.get("version") != REGISTRY_VERSION:
            raise ProjectRegistryError(
                f"项目登记版本不受支持：{raw.get('version')!r}", http_status=500
            )
        items = raw.get("projects")
        if not isinstance(items, list):
            raise ProjectRegistryError("projects 必须是数组", http_status=500)

        projects: list[Project] = []
        names: set[str] = set()
        roots: set[str] = set()
        ids: set[str] = set()
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise ProjectRegistryError(
                    f"projects 第 {index} 项必须是对象", http_status=500
                )
            try:
                project = Project.model_validate(item)
            except ValidationError as exc:
                raise ProjectRegistryError(
                    f"projects 第 {index} 项校验失败：{exc}", http_status=500
                ) from exc
            name_key = project.name.casefold()
            root_key = os.path.normcase(project.root)
            if name_key in names:
                raise ProjectRegistryError(
                    f"项目名重复：{project.name}", http_status=500
                )
            if root_key in roots:
                raise ProjectRegistryError(
                    f"项目根重复：{project.root}", http_status=500
                )
            if project.id in ids:
                raise ProjectRegistryError(
                    f"项目 id 重复：{project.id}", http_status=500
                )
            if any(tool not in SUPPORTED_TOOLS for tool in project.allowed_tools):
                raise ProjectRegistryError(
                    f"项目含未知工具：{project.name}", http_status=500
                )
            names.add(name_key)
            roots.add(root_key)
            ids.add(project.id)
            projects.append(project)
        return projects

    def _write(self, projects: list[Project]) -> None:
        payload = {
            "version": REGISTRY_VERSION,
            "projects": [project.model_dump(mode="json") for project in projects],
        }
        tmp_path = self.path.with_name(f"{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(tmp_path, self.path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @staticmethod
    def _canonical_root(value: str) -> Path:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            raise ProjectRegistryError("项目根必须是绝对路径")
        try:
            root = candidate.resolve(strict=True)
        except OSError as exc:
            raise ProjectRegistryError(f"项目根无法解析：{exc}") from exc
        if not root.is_dir():
            raise ProjectRegistryError("项目根必须是已存在的目录")
        _reject_file_root(root)
        return root

    def list(self) -> list[Project]:
        with self._lock:
            return self._load()

    def get(self, project_id: str) -> Project | None:
        with self._lock:
            for project in self._load():
                if project.id == project_id:
                    return project
        return None

    def create(self, data: ProjectCreate) -> Project:
        root = self._canonical_root(data.root)
        allowed_tools = list(dict.fromkeys(data.allowed_tools))
        unknown = [tool for tool in allowed_tools if tool not in SUPPORTED_TOOLS]
        if unknown:
            raise ProjectRegistryError(f"未知工具：{'、'.join(unknown)}")
        with self._lock:
            projects = self._load()
            if any(
                project.name.casefold() == data.name.casefold() for project in projects
            ):
                raise ProjectRegistryError(
                    f"项目名已存在：{data.name}", http_status=409
                )
            root_key = os.path.normcase(str(root))
            if any(os.path.normcase(project.root) == root_key for project in projects):
                raise ProjectRegistryError(
                    f"项目根已登记：{root}", http_status=409
                )
            now = utc_now()
            project = Project(
                id=uuid.uuid4().hex,
                name=data.name,
                root=str(root),
                allowed_tools=allowed_tools,
                created_at=now,
                updated_at=now,
            )
            projects.append(project)
            self._write(projects)
            return project

    def require(self, project_id: str) -> Project:
        project = self.get(project_id)
        if project is None:
            raise ProjectRegistryError(f"项目未登记：{project_id}")
        return project
