"""The converter base class and what the converters share."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from collections.abc import Callable
from contextlib import contextmanager, suppress
from pathlib import Path

from aynthor.core.models import CompressionFormat, ConversionJob, ConversionMode
from aynthor.core.sheets import is_sheet, missing_track, relative_tracks
from aynthor.core.system import run_tool, tool_path

# Matches "Compressing, 42.3% complete", "42%" and "42% 12 - name".
_PERCENT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")


def parse_progress(line: str) -> int | None:
    """The percentage in a line of tool output, or None."""
    match = _PERCENT.search(line)
    if not match:
        return None
    return max(0, min(100, int(float(match.group(1)))))


def is_decompress(job: ConversionJob) -> bool:
    return job.options.get("mode") == ConversionMode.DECOMPRESS.value


def missing_tool(name: str, folder: Path) -> str:
    """`core.explain` recognises this sentence and offers the Tools window."""
    return f"{name} is not installed (looked in {folder}). Open Tools to install it."


def place_file(
    job: ConversionJob,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[bool, str]:
    """Copy a file that needs no converting to its output path.

    `Game.chd` can move into a folder of the same name. Windows can't create that folder
    while the file is there, so the file is renamed first.
    """
    if is_sheet(job.input_path):
        return _place_disc(job, on_progress)
    return _place_one(job, on_progress)


def _place_one(
    job: ConversionJob,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[bool, str]:
    src = job.input_path
    dst = job.output_path
    try:
        if dst.resolve() == src.resolve():
            if on_progress:
                on_progress(100)
            return True, "Already in place."
    except OSError:
        pass

    parent = dst.parent
    try:
        if parent.exists() and parent.is_file():
            try:
                same = parent.resolve() == src.resolve()
            except OSError:
                same = parent == src
            if not same:
                return False, (
                    f"Could not create game folder: {parent.name} is already a file.")
            return _fold_into_own_name(src, dst, on_progress)
        parent.mkdir(parents=True, exist_ok=True)
        _copy_with_progress(src, dst, on_progress)
    except OSError as exc:
        return False, f"Could not copy into its folder: {exc}"
    return True, "Placed in its game folder."


def _place_disc(
    job: ConversionJob,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[bool, str]:
    """Copy a cue or GDI together with the tracks it lists.

    If the sheet was moved rather than copied, its tracks are moved too.
    """
    src = job.input_path
    problem = missing_track(src)
    if problem:
        return False, problem
    listed = relative_tracks(src)
    sizes = [src.parent.joinpath(*t.parts).stat().st_size for t in listed]
    sheet_size = src.stat().st_size
    total = max(1, sheet_size + sum(sizes))
    done = 0

    def scaled(size: int) -> Callable[[int], None] | None:
        if on_progress is None:
            return None
        start = done
        return lambda pct: on_progress(min(100, (start + size * pct // 100) * 100 // total))

    sheet = ConversionJob(input_path=src, output_path=job.output_path, format=job.format,
                          options=job.options)
    ok, message = _place_one(sheet, scaled(sheet_size))
    if not ok:
        return ok, message
    done = sheet_size
    folded = not src.is_file()   # it is now the folder it was folded into
    for track, size in zip(listed, sizes, strict=True):
        here = src.parent.joinpath(*track.parts)
        there = job.output_path.parent.joinpath(*track.parts)
        try:
            if there.exists() and there.resolve() == here.resolve():
                continue
            there.parent.mkdir(parents=True, exist_ok=True)
            if folded:
                here.replace(there)
            else:
                _copy_with_progress(here, there, scaled(size))
        except OSError as exc:
            return False, f"Could not copy {track.name} into its folder: {exc}"
        done += size
    if on_progress:
        on_progress(100)
    return True, message


def _fold_into_own_name(
    src: Path,
    dst: Path,
    on_progress: Callable[[int], None] | None = None,
) -> tuple[bool, str]:
    """Turn the file `Game.chd` into `Game.chd/Game.chd`."""
    aside = src.with_name(src.name + ".aynthor-placing")
    n = 0
    while aside.exists():
        n += 1
        aside = src.with_name(f"{src.name}.aynthor-placing-{n}")
    folder = dst.parent
    try:
        src.rename(aside)
        folder.mkdir(parents=True, exist_ok=False)
        aside.rename(dst)
    except OSError as exc:
        _rollback_fold(aside, src, folder)
        return False, f"Could not copy into its folder: {exc}"
    if on_progress:
        on_progress(100)
    return True, "Placed in its game folder."


_COPY_CHUNK = 8 * 1024 * 1024


def _copy_with_progress(
    src: Path,
    dst: Path,
    on_progress: Callable[[int], None] | None = None,
) -> None:
    """Copy `src` to `dst` and report 0-100.

    The copy gets a temporary name until it is complete, so a full card doesn't leave half a
    game behind that looks finished. It also gets a new modified time, which is how the
    batch knows it wrote the file and may delete the source.
    """
    total = src.stat().st_size
    partial = dst.with_name(dst.name + ".aynthor-part")
    copied = 0
    last = -1
    try:
        with src.open("rb") as incoming, partial.open("wb") as outgoing:
            while True:
                chunk = incoming.read(_COPY_CHUNK)
                if not chunk:
                    break
                outgoing.write(chunk)
                copied += len(chunk)
                if on_progress and total > 0:
                    pct = min(99, int(copied * 100 / total))
                    if pct != last:
                        last = pct
                        on_progress(pct)
        shutil.copymode(src, partial)
        os.replace(partial, dst)
    except BaseException:
        with suppress(OSError):
            partial.unlink(missing_ok=True)
        raise
    if on_progress:
        on_progress(100)


def _rollback_fold(aside: Path, src: Path, folder: Path) -> None:
    try:
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    except OSError:
        pass
    try:
        if aside.exists() and not src.exists():
            aside.rename(src)
    except OSError:
        pass


def failure(result: subprocess.CompletedProcess[str]) -> tuple[bool, str]:
    """The tool's own error text, or its exit code if it printed nothing."""
    return False, (result.stderr or result.stdout or "Unknown error").strip()


@contextmanager
def size_progress(output: Path, expected_bytes: int, callback):
    """Report progress from the size of the output file.

    rom-converto only draws its progress bar in a terminal. This stops at 99, and the
    finished job reports 100.
    """
    if not callback or expected_bytes <= 0:
        yield
        return

    stop = threading.Event()

    def poll() -> None:
        last = -1
        while not stop.wait(0.4):
            try:
                size = output.stat().st_size
            except OSError:
                continue
            pct = min(99, int(size * 100 / expected_bytes))
            if pct != last:
                last = pct
                callback(pct)

    worker = threading.Thread(target=poll, daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=1.0)


class ConvertError(Exception):
    """The message can be shown as it is."""


class BaseConverter:
    """Runs an external tool for one format.

    Most converters only name their tool and return its arguments. The others implement
    `run` themselves.
    """

    format: CompressionFormat
    tool = ""         # file name without .exe. Empty if `run` looks for its own tools.
    tool_name = ""    # shown when it's missing. The same as `tool` when it's empty.
    on_progress: Callable[[int], None] | None = None

    def convert(self, job: ConversionJob) -> tuple[bool, str]:
        """Return (ok, message for the user)."""
        if not job.input_path.is_file():
            return False, f"File not found: {job.input_path}"
        tool = tool_path(self.tool) if self.tool else Path()
        if self.tool and not tool.is_file():
            return False, missing_tool(self.tool_name or self.tool, tool.parent)
        return self.run(tool, job)

    def run(self, tool: Path, job: ConversionJob) -> tuple[bool, str]:
        try:
            args = self.arguments(job)
        except ConvertError as exc:
            return False, str(exc)
        return self.call(tool, args)

    def arguments(self, job: ConversionJob) -> list[str]:
        """Arguments for the tool. Raises ConvertError if the job can't be done."""
        raise NotImplementedError

    def call(self, tool: Path, args: list[str], done: str = "Converted.") -> tuple[bool, str]:
        result = run_tool(tool, args, on_output=self.emit)
        return (True, done) if result.returncode == 0 else failure(result)

    def emit(self, line: str) -> None:
        """Report progress if this line of output has a percentage."""
        percent = parse_progress(line)
        if percent is not None and self.on_progress is not None:
            self.on_progress(percent)
