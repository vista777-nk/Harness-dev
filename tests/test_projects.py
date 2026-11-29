from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness.config import Settings
from harness.models import ProjectCreate
from harness.projects import ProjectRegistry, ProjectRegistryError


def registry(settings: Settings) -> ProjectRegistry:
    return ProjectRegistry(settings.projects_path)


def test_register_project_canonicalizes_root(settings: Settings, tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    item = registry(settings).create(
        ProjectCreate(name="实验项目", root=str(root), allowed_tools=["run_command"])
    )
    assert len(item.id) == 32
    assert item.root == str(root.resolve())
    assert item.allowed_tools == ["run_command"]
    assert [project.id for project in registry(settings).list()] == [item.id]


def test_duplicate_name_or_root_is_rejected(settings: Settings, tmp_path: Path) -> None:
    root = tmp_path / "project"
    root.mkdir()
    reg = registry(settings)
    reg.create(ProjectCreate(name="A", root=str(root), allowed_tools=["run_command"]))
    with pytest.raises(ProjectRegistryError) as duplicate_name:
        reg.create(ProjectCreate(name="a", root=str(root), allowed_tools=[]))
    assert duplicate_name.value.http_status == 409
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(ProjectRegistryError) as duplicate_root:
        reg.create(ProjectCreate(name="B", root=str(root), allowed_tools=[]))
    assert duplicate_root.value.http_status == 409


@pytest.mark.parametrize("root_kind", ["relative", "file", "missing"])
def test_invalid_roots_are_rejected(
    settings: Settings,
    tmp_path: Path,
    root_kind: str,
) -> None:
    if root_kind == "relative":
        root = "relative/path"
    elif root_kind == "file":
        root = str(tmp_path / "file.txt")
        Path(root).write_text("x", encoding="utf-8")
    else:
        root = str(tmp_path / "missing")
    with pytest.raises(ProjectRegistryError):
        registry(settings).create(ProjectCreate(name="X", root=root, allowed_tools=[]))


def test_corrupt_registry_is_not_silently_reset(settings: Settings) -> None:
    settings.projects_path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ProjectRegistryError) as exc:
        registry(settings).list()
    assert exc.value.http_status == 500
    assert settings.projects_path.read_text(encoding="utf-8") == "{not json"


def test_unknown_registry_field_is_rejected(settings: Settings) -> None:
    settings.projects_path.write_text(
        json.dumps({"version": 1, "projects": [], "extra": True}),
        encoding="utf-8",
    )
    with pytest.raises(ProjectRegistryError) as exc:
        registry(settings).list()
    assert exc.value.http_status == 500
    assert "extra" in str(exc.value)
