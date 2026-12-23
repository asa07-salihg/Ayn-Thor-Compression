"""Run nsz in a process of its own.

The app starts itself again with `--nsz-cli`. pip's `nsz.exe` can't go into a one-file
build, and running nsz inside the app left its worker processes behind after a cancel.

https://github.com/nicoboss/nsz
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from aynthor.core.runtime import is_frozen
from aynthor.core.system import app_data_dir


def nsz_command() -> tuple[list[str], Path, dict[str, str]]:
    """Return the command prefix, the working directory and extra environment."""
    workdir = app_data_dir()
    if is_frozen():
        return [sys.executable, "--nsz-cli"], workdir, {}
    # From source, so `-m aynthor` works without installing the package.
    project_root = Path(__file__).resolve().parents[2]
    pythonpath = os.pathsep.join(
        p for p in (str(project_root), os.environ.get("PYTHONPATH", "")) if p
    )
    return (
        [sys.executable, "-m", "aynthor", "--nsz-cli"],
        workdir,
        {"PYTHONPATH": pythonpath},
    )


@contextmanager
def staged_keys(keys_file: Path, workdir: Path) -> Iterator[None]:
    """Copy the keys to where nsz reads them, and delete the copy afterwards.

    nsz only looks for keys.txt in its working directory. If that is the file the user
    picked, it is used in place and never deleted.
    """
    target = workdir / "keys.txt"
    if keys_file.resolve() == target.resolve():
        yield
        return

    workdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(keys_file, target)
    try:
        yield
    finally:
        with suppress(OSError):
            target.unlink(missing_ok=True)


def run_nsz_cli(args: list[str]) -> int:
    sys.argv = ["nsz", *args]
    try:
        # nsz checks for keys and sets up multiprocessing when it is imported.
        from nsz import main as nsz_main

        nsz_main()
    except SystemExit as exc:
        code = exc.code
        if isinstance(code, int):
            return code
        return 0 if code is None else 1
    except Exception as exc:  # noqa: BLE001 - surface tool errors to the caller
        print(f"nsz failed: {exc}", file=sys.stderr)
        return 1
    return 0
