"""The scripts for developers, run from start to end without downloading or building anything."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

from aynthor import __version__
from aynthor.core.tools.manager import ToolsManager
from aynthor.core.tools.manifest import INSTALLABLE, TOOL_SPECS
from aynthor.core.tools.versions import Status, VersionReport

ROOT = Path(__file__).resolve().parents[1]


def load(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(("errors", "code"), [([], 0), (["chdman: no connection"], 1)])
def test_fetch_tools(monkeypatch, capsys, errors, code):
    monkeypatch.setattr(ToolsManager, "install_all", lambda _self, progress=None: errors)
    assert load("scripts/fetch_tools.py").main() == code
    shown = capsys.readouterr().out
    assert all(spec.label in shown for spec in INSTALLABLE)
    assert all(error in shown for error in errors)


@pytest.mark.parametrize("status", list(Status))
def test_check_tool_updates(monkeypatch, capsys, status):
    script = load("scripts/check_tool_updates.py")
    report = VersionReport(TOOL_SPECS[0], status, detail="9.9 is out")
    monkeypatch.setattr(script, "check_all", lambda _specs, on_report: on_report(report))
    assert script.main() == (1 if status is Status.BEHIND else 0)
    assert TOOL_SPECS[0].label in capsys.readouterr().out


def test_build_exe(monkeypatch, capsys, tmp_path):
    script = load("packaging/build_exe.py")
    for name in ("OUTPUT", "CHECKSUMS", "NOTES"):
        monkeypatch.setattr(script, name, tmp_path / getattr(script, name).name)
    for tool in script.BUNDLED_TOOLS:
        (tmp_path / tool).touch()
    monkeypatch.setattr(script, "TOOLS", tmp_path)
    monkeypatch.setattr(script, "ensure_pyinstaller", lambda: None)
    monkeypatch.setattr(subprocess, "check_call",
                        lambda *_args, **_kwargs: script.OUTPUT.write_bytes(b"exe"))
    assert script.main() == 0
    assert script.CHECKSUMS.is_file() and script.NOTES.is_file()
    assert f"gh release create v{__version__}" in capsys.readouterr().out
