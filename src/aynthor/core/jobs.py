"""Turn queue rows into jobs."""

from __future__ import annotations

from pathlib import Path

from aynthor.core.device.deliver import remote_for
from aynthor.core.models import CompressionFormat, ConversionJob, QueueItem
from aynthor.core.output import device_staging
from aynthor.core.settings import FormatSettings


def _absolute(path: Path) -> Path:
    """Make the path absolute, so a ROM named `-o` can't be read as an option.

    The converters don't support `--`.
    """
    return path if path.is_absolute() else path.resolve()


def job_options(settings: FormatSettings, item: QueueItem) -> dict:
    """The format's defaults, then the app settings, then the row's own options."""
    options = settings.for_format(item.format)
    options["mode"] = item.mode.value
    options["on_conflict"] = settings.on_conflict
    options["delete_source"] = settings.delete_source

    if item.tool_options:
        options.update(item.tool_options)

    # Keys chosen on the NSZ page come first.
    if (item.format == CompressionFormat.NSZ
            and settings.keys_path
            and not options.get("keys_path")):
        options["keys_path"] = settings.keys_path

    return options


CONFLICT_POLICIES = ("skip", "rename", "overwrite")


def conflict_policy(value: str) -> str:
    """The saved setting. Anything unknown counts as skip, so a bad value can't overwrite
    files.
    """
    return value if value in CONFLICT_POLICIES else "skip"


def resolve_output_path(
    output: Path, on_conflict: str, taken: set[Path] | None = None,
) -> Path | None:
    """Where to write, or None to skip the job.

    `taken` holds the outputs of earlier jobs in this run. Two rows can lead to the same
    file, for example `Disc 1/Game.iso` and `Disc 2/Game.iso`.
    """
    claimed = taken if taken is not None else set()

    def busy(candidate: Path) -> bool:
        return candidate.exists() or candidate in claimed

    if not busy(output):
        return output
    if on_conflict == "skip":
        return None
    if on_conflict == "rename":
        candidate = output
        counter = 1
        while busy(candidate):
            candidate = output.with_name(f"{output.stem}_{counter}{output.suffix}")
            counter += 1
        return candidate
    # Overwriting an old file is fine, but not one from this run.
    if output not in claimed:
        return output
    candidate = output
    counter = 1
    while busy(candidate):
        candidate = output.with_name(f"{output.stem}_{counter}{output.suffix}")
        counter += 1
    return candidate


def build_jobs(
    queue: list[tuple[int, QueueItem]],
    settings: FormatSettings,
) -> list[tuple[int, ConversionJob]]:
    """Return (row id, job) pairs. Existing files are checked later, when each job starts."""
    jobs: list[tuple[int, ConversionJob]] = []
    staging = device_staging(settings)

    for row, item in queue:
        if item.format is None:
            continue

        input_size = item.source_bytes if item.source_bytes > 0 else 0
        if input_size <= 0:
            try:
                input_size = item.path.stat().st_size
            except OSError:
                input_size = 0

        output = _absolute(item.output)
        remote = remote_for(output, _absolute(staging)) if staging is not None else None
        jobs.append((
            row,
            ConversionJob(
                input_path=_absolute(item.path),
                output_path=output,
                format=item.format,
                options=job_options(settings, item),
                member=item.member,
                remote=remote.as_posix() if remote is not None else "",
                input_size=input_size,
            ),
        ))
    return jobs
