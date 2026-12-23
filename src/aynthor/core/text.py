"""Small helpers for sizes, versions and names."""

from __future__ import annotations

import re
from pathlib import PurePosixPath


def human_size(num_bytes: float) -> str:
    """A size to show, such as 1.4 GB. "-" if it isn't known."""
    if num_bytes <= 0:
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if num_bytes < 1024:
            return f"{num_bytes:.{0 if unit in ('B', 'KB') else 1}f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


def counted(count: int, noun: str) -> str:
    """`1 file` or `3 files`."""
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def version_numbers(text: str) -> tuple[int, ...]:
    """The numbers in a version, for comparing. Tags look like `v1.0.6.3` or `26.02`.

    A tag without any becomes (0,), which is never newer.
    """
    return tuple(int(number) for number in re.findall(r"\d+", text.split("-")[0])) or (0,)


def leads_outside(name: str) -> bool:
    """True if a name from an archive would be unpacked somewhere else."""
    path = PurePosixPath(name.replace("\\", "/"))
    return path.is_absolute() or ".." in path.parts or name[1:2] == ":"
