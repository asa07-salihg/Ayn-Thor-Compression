"""Folders, tool paths, and running an external tool."""

from __future__ import annotations

import codecs
import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Any

from aynthor.core.runtime import app_root, ensure_tools_extracted, is_frozen

IS_WINDOWS = sys.platform == "win32"

_tool_lock = threading.Lock()
_tool_stop = threading.Event()
_tool_process: subprocess.Popen | None = None


def stop_running_tool() -> None:
    """Stop the tool that is running now."""
    _tool_stop.set()
    with _tool_lock:
        process = _tool_process
    if process is None or process.poll() is not None:
        return
    with suppress(OSError):
        process.kill()


def clear_tool_stop() -> None:
    """Allow tools to run again after a stop."""
    _tool_stop.clear()


def no_window_kwargs() -> dict:
    """Keep Windows from opening a console window for each tool."""
    if not IS_WINDOWS:
        return {}
    return {"creationflags": 0x08000000}      # CREATE_NO_WINDOW


def app_data_dir() -> Path:
    """A folder the user can always write to."""
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    path = base / "AynThorCompression"
    path.mkdir(parents=True, exist_ok=True)
    return path


def tools_dir() -> Path:
    """The `tools` folder next to the app, or the one in the user's profile."""
    if is_frozen():
        extracted = ensure_tools_extracted()
        if any(extracted.iterdir()):
            return extracted

    local = app_root() / "tools"
    local.mkdir(parents=True, exist_ok=True)
    if any(local.iterdir()):
        return local

    fallback = app_data_dir() / "tools"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def tool_path(name: str) -> Path:
    """Path of a tool, even if it isn't there."""
    tools = tools_dir()
    candidates = [tools / f"{name}.exe", tools / name] if IS_WINDOWS else [tools / name]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


def find_prod_keys() -> Path | None:
    """The first prod.keys found in the usual places, or None."""
    for candidate in (
        app_root() / "prod.keys",
        Path.home() / ".switch" / "prod.keys",
        app_data_dir() / "prod.keys",
    ):
        if candidate.is_file():
            return candidate
    return None


def run_tool(
    executable: Path | str,
    args: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    on_output: Callable[[str], None] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a tool. With `on_output`, each line is passed on as it arrives."""
    command = [str(executable), *args]
    if _tool_stop.is_set():
        return subprocess.CompletedProcess(command, 1, "", "")
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env={**os.environ, **(env or {})},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if on_output is None else subprocess.STDOUT,
        **no_window_kwargs(),
    )
    _claim(process)
    try:
        if on_output is None:
            out, err = process.communicate()
            return subprocess.CompletedProcess(
                command, process.returncode, _decode(out), _decode(err))
        lines = _read_lines(process.stdout, on_output)
        return subprocess.CompletedProcess(command, process.wait(), "\n".join(lines), "")
    finally:
        _release(process)


def _decode(output: bytes) -> str:
    return output.decode("utf-8", "replace").replace("\r\n", "\n")


def _read_lines(stream: Any, on_output: Callable[[str], None]) -> list[str]:
    """Pass on each line and return them all.

    `read1` returns what is there without waiting for more. Tools update their progress with
    \\r, so reading by line would give everything at the end.
    """
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    lines: list[str] = []
    rest = ""
    with stream:
        while chunk := stream.read1(8192):
            *done, rest = re.split(r"[\r\n]", rest + decoder.decode(chunk))
            for line in filter(None, done):
                lines.append(line)
                on_output(line)
    if rest := rest + decoder.decode(b"", final=True):
        lines.append(rest)
        on_output(rest)
    return lines


def _claim(process: subprocess.Popen) -> None:
    global _tool_process
    with _tool_lock:
        if _tool_stop.is_set():
            with suppress(OSError):
                process.kill()
        else:
            _tool_process = process


def _release(process: subprocess.Popen) -> None:
    global _tool_process
    with _tool_lock:
        if _tool_process is process:
            _tool_process = None
