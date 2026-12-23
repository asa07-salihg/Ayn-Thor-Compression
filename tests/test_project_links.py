"""Links and names that have to match in several files."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from aynthor import (
    CHANGELOG_URL,
    ISSUES_URL,
    LATEST_RELEASE_URL,
    PROJECT_NAME,
    PROJECT_OWNER,
    PROJECT_REPO,
    PROJECT_URL,
    RELEASE_ASSET,
    SUPPORT_URL,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "aynthor"


def test_the_urls_are_built_from_the_repository_name():
    assert f"{PROJECT_OWNER}/{PROJECT_NAME}" == PROJECT_REPO
    for url in (PROJECT_URL, ISSUES_URL, LATEST_RELEASE_URL, CHANGELOG_URL):
        assert url.startswith(f"https://github.com/{PROJECT_REPO}")


def test_the_support_address_matches_the_sponsor_button():
    """The About window and GitHub's Sponsor button."""
    funding = (ROOT / ".github" / "FUNDING.yml").read_text(encoding="utf-8")
    handle = SUPPORT_URL.rstrip("/").rsplit("/", 1)[-1]
    assert f"buy_me_a_coffee: {handle}" in funding
    assert SUPPORT_URL in (ROOT / "README.md").read_text(encoding="utf-8")


def test_no_module_hardcodes_the_project_url():
    """Only `aynthor/__init__.py` has it."""
    offenders = []
    for path in SOURCE.rglob("*.py"):
        if path.name == "__init__.py" and path.parent == SOURCE:
            continue
        text = path.read_text(encoding="utf-8")
        if f"github.com/{PROJECT_OWNER}" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_the_release_asset_name_is_what_the_workflow_publishes():
    """The updater looks for this file name."""
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert RELEASE_ASSET in workflow


@pytest.mark.parametrize("document", ["README.md", "SECURITY.md", "CONTRIBUTING.md"])
def test_documents_point_at_the_same_repository(document):
    text = (ROOT / document).read_text(encoding="utf-8")
    for url in re.findall(r"https://github\.com/[\w.-]+/[\w.-]+", text):
        owner_repo = url.removeprefix("https://github.com/")
        if owner_repo.split("/")[0] != PROJECT_OWNER:
            continue  # a third-party project, checked elsewhere
        assert owner_repo.removesuffix(".git") == PROJECT_REPO, url


QT_FREE_SUITE = "tests/test_ui_smoke.py"


def test_core_imports_neither_qt_nor_the_interface():
    """CI runs these tests without PySide6."""
    offenders = []
    for path in (SOURCE / "core").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "PySide6" in text or "from aynthor.ui" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_only_the_smoke_suite_imports_qt():
    import ast

    offenders = []
    for path in sorted((ROOT / "tests").glob("*.py")):
        if path.relative_to(ROOT).as_posix() == QT_FREE_SUITE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            if any(n.startswith(("PySide6", "aynthor.ui")) for n in names):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []
