"""Run the jobs one after another and report how each one went.

Whether a job is skipped is decided when its turn comes. By then the earlier jobs have
written their files, and a device can be asked what it already has.

One at a time, because the converters use every core and an SD card is slow with two
writers.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, ExitStack, contextmanager, suppress
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path, PurePosixPath

from aynthor.core.converters.base import ConvertError, is_decompress, place_file
from aynthor.core.converters.registry import get_converter
from aynthor.core.device import deliver
from aynthor.core.device.fs import DeviceError, DeviceFS, SendCancelled
from aynthor.core.jobs import resolve_output_path
from aynthor.core.models import CompressionFormat, ConversionJob, ConversionMode
from aynthor.core.sheets import disc_size, is_sheet, missing_track, tracks
from aynthor.core.system import clear_tool_stop, stop_running_tool
from aynthor.core.text import human_size
from aynthor.core.unpack import ArchiveScratch, UnpackError, extract_member_to, unpacked

# Seconds. Some filesystems only store whole ones.
CLOCK_MARGIN = 2.0

# Games are converted in a folder whose name starts like this. A day after a crash it's deleted.
WORKSHOP = ".aynthor-job-"
LEFTOVER_AGE = 24 * 60 * 60


class Outcome(str, Enum):
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


def _nothing(*_args: object) -> None:
    return None


@dataclass
class Events:
    log: Callable[[str], None] = _nothing
    started: Callable[[int], None] = _nothing
    progress: Callable[[int, int], None] = _nothing
    stage: Callable[[int, str], None] = _nothing
    finished: Callable[[int, ConversionJob, Outcome, str], None] = _nothing


OpenDevice = Callable[[], AbstractContextManager[DeviceFS]]


@dataclass
class _Session:
    """The device, opened once for all jobs."""

    opener: OpenDevice
    stack: ExitStack = field(default_factory=ExitStack)
    fs: DeviceFS | None = None

    def get(self) -> DeviceFS:
        if self.fs is None:
            self.fs = self.stack.enter_context(self.opener())
        return self.fs

    def drop(self) -> None:
        """Close a device that stopped answering. The next job opens it again."""
        self.stack.close()
        self.stack = ExitStack()
        self.fs = None


class Batch:
    def __init__(
        self,
        jobs: list[tuple[int, ConversionJob]],
        *,
        policy: str = "skip",
        events: Events | None = None,
        open_device: OpenDevice | None = None,
    ) -> None:
        self.jobs = jobs
        self.policy = policy
        self.events = events or Events()
        self._device = _Session(open_device) if open_device is not None else None
        self.cancelled = False
        self._claimed: set[Path] = set()
        self._sent: set[PurePosixPath] = set()
        self._scratches: dict[Path, ArchiveScratch] = {}
        self._pending_members: Counter[Path] = Counter()
        self._failed_archives: set[Path] = set()
        self._settled: set[int] = set()

    def cancel(self) -> None:
        self.cancelled = True
        stop_running_tool()

    def run(self) -> None:
        clear_tool_stop()
        total = len(self.jobs)
        self._pending_members = Counter(job.input_path for _, job in self.jobs if job.member)
        try:
            for index, (row, job) in enumerate(self.jobs, start=1):
                if self.cancelled:
                    self.events.log(f"Stopped with {total - index + 1} left to do.")
                    break
                self.events.started(row)
                shown = job.input_path.name
                if job.member:
                    shown = f"{shown} [{job.member.rsplit('/', 1)[-1]}]"
                self.events.log(f"[{index}/{total}] {shown}")
                try:
                    outcome, message = self._one(row, job)
                except Exception as exc:  # noqa: BLE001 - one bad job must not end the batch
                    outcome, message = Outcome.FAILED, f"{type(exc).__name__}: {exc}"
                self._settle(job, failed=outcome is Outcome.FAILED)
                if self.cancelled and outcome is Outcome.FAILED:
                    # The user stopped it, so whatever the tool says isn't an error.
                    outcome = Outcome.SKIPPED
                    if not message.startswith("Stopped"):
                        message = "Stopped before it was finished."
                job.status = outcome.value
                job.message = message
                self.events.finished(row, job, outcome, message)
        finally:
            self._close_scratches()
            if self._device is not None:
                self._device.drop()
            clear_tool_stop()     # or 7-Zip couldn't list the next archive that's added

    def _one(self, row: int, job: ConversionJob) -> tuple[Outcome, str]:
        started_at = time.time()
        if job.remote:
            return self._to_device(row, job)

        if self._nothing_to_do(job):
            return Outcome.SKIPPED, (
                f"Nothing to do: {job.input_path.name} is already a "
                f"{job.input_path.suffix.lstrip('.')} where it belongs.")
        in_place = _same(job.output_path) == _same(job.input_path)
        output = (job.output_path if in_place
                  else resolve_output_path(job.output_path, self.policy, self._claimed))
        if output is None:
            return Outcome.SKIPPED, f"{job.output_path.name} is already there."
        job.output_path = output
        self._claimed.add(output)

        if only_copies(job) and not job.member:
            ok, message = self.execute(row, job)
        else:
            ok, message = self._convert(row, job)
        self._measure(job)
        self._settle(job, failed=not ok)
        if not ok:
            return Outcome.FAILED, message
        if job.options.get("delete_source") and self.delete_source(job, started_at):
            message = f"{message} Source deleted."
        return Outcome.DONE, message

    def _convert(self, row: int, job: ConversionJob) -> tuple[bool, str]:
        """Convert in a temporary folder next to the output, and move the result out of it.

        A game that fails, is stopped or loses power halfway never has its final name, so the
        next run can't take it for a finished one.
        """
        output, folder = job.output_path, job.output_path.parent
        new_folder = not folder.exists()
        ok = False
        workshop = None
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _remove_leftovers(folder)
            workshop = Path(tempfile.mkdtemp(prefix=WORKSHOP, dir=folder))
            job.output_path = workshop / output.name
            ok, message = self.execute(row, job)
            if ok:
                job.output_path = self._move_out(job, workshop, output)
            return ok, message
        except ConvertError as exc:
            ok = False
            return False, str(exc)
        except OSError as exc:
            ok = False
            return False, f"Could not write to {folder}: {exc}"
        finally:
            if not ok:
                job.output_path = output
            if workshop is not None:
                shutil.rmtree(workshop, ignore_errors=True)
            if new_folder and not ok:
                with suppress(OSError):
                    folder.rmdir()

    def _move_out(self, job: ConversionJob, workshop: Path, output: Path) -> Path:
        """Move everything in `workshop` to its final place. Returns the finished file."""
        made = job.output_path
        if not made.exists():
            raise ConvertError("The converter finished without writing a file.")
        if made.name != output.name:
            # The converter knows better, for example what is inside a .z3ds.
            named = output.with_name(made.name)
            if _same(named) == _same(job.input_path):
                named = named.with_name(f"{named.stem}-decompressed{named.suffix}")
            free = resolve_output_path(named, self.policy, self._claimed)
            if free is None:
                raise ConvertError(f"{named.name} is already there.")
            output = free
            self._claimed.add(output)

        moves = [(path, output.parent / path.relative_to(workshop))
                 for path in sorted(workshop.rglob("*")) if path.is_file() and path != made]
        if made.is_dir():
            moves = [(path, output / path.relative_to(made)) for path, _target in moves]
        else:
            moves.append((made, output))      # last, after the tracks it lists
        if self.policy != "overwrite":
            for _path, target in moves[:-1]:
                if target.exists():
                    raise ConvertError(f"{target.name} is already there.")
        for path, target in moves:
            target.parent.mkdir(parents=True, exist_ok=True)
            path.replace(target)
        return output

    def _to_device(self, row: int, job: ConversionJob) -> tuple[Outcome, str]:
        assert self._device is not None, "a job for a device needs a device to open"
        try:
            fs = self._device.get()
            decided = self._plan(fs, job, PurePosixPath(job.remote))
        except DeviceError as exc:
            self._device.drop()
            return Outcome.FAILED, str(exc)
        if decided.remote is None:
            return Outcome.SKIPPED, decided.reason
        remote = decided.remote

        local = job.input_path
        if job.member or not only_copies(job):
            problem = self._stage(row, job, fs)
            local = job.output_path
        else:
            problem = missing_track(local)
        if problem:
            return Outcome.FAILED, problem

        kept = ""
        if local == job.output_path:
            kept = " The converted file is kept, and goes across on the next Start."
        size = _size(local)
        self.events.stage(row, f"Sending to {fs.label}")
        self.events.progress(row, 0)
        try:
            wanted = PurePosixPath(job.remote)
            if local.is_file() and local.suffix != wanted.suffix:
                # A .z3ds only says what it holds once it's open.
                wanted = wanted.with_suffix(local.suffix)
                decided = self._plan(fs, job, wanted)
                if decided.remote is None:
                    return Outcome.SKIPPED, decided.reason
                remote = decided.remote
            self._sent.update(deliver.send(
                fs, local, decided, on_progress=self._progress(row),
                cancelled=lambda: self.cancelled, sent=self._sent))
        except SendCancelled:
            return Outcome.FAILED, f"Stopped before it was sent.{kept}"
        except DeviceError as exc:
            self._device.drop()
            return Outcome.FAILED, f"{exc}{kept}"

        self._settle(job, failed=False)
        job.output_size = size
        if local == job.output_path:
            deliver.clear(local)
        message = f"Sent to {fs.label}."
        if remote.stem != wanted.stem:
            message = f"Sent to {fs.label} as {remote.name}."
        if job.options.get("delete_source") and self._delete_after_send(job):
            message = f"{message} Source deleted."
        return Outcome.DONE, message

    def _plan(self, fs: DeviceFS, job: ConversionJob, remote: PurePosixPath) -> deliver.Plan:
        unpacks = is_decompress(job) and job.format is CompressionFormat.SEVEN_ZIP
        return deliver.plan(fs, remote, self.policy, self._sent, folder=unpacks)

    def _stage(self, row: int, job: ConversionJob, fs: DeviceFS) -> str:
        """Convert the file for the device on this PC. Returns an error message, or ""."""
        made_from = deliver.fingerprint(
            job.input_path, job.member, job.format.value, job.options)
        if deliver.can_reuse(job.output_path, made_from):
            self.events.log(f"Using {job.output_path.name}, converted on the last run.")
            return ""
        problem = self._no_room(fs, job)
        if problem:
            return problem
        # Left over from a run that was killed. chdman wouldn't overwrite it.
        deliver.clear(job.output_path)
        ok, message = self.execute(row, job)
        if not ok:
            deliver.clear(job.output_path)
            return message
        deliver.remember(job.output_path, made_from)
        return ""

    @staticmethod
    def _no_room(fs: DeviceFS, job: ConversionJob) -> str:
        """An error message if the device has too little space, checked before converting."""
        try:
            free = fs.free_space()
        except DeviceError as exc:
            return str(exc)
        size = job.input_size or disc_size(job.input_path)
        if size + deliver.HEADROOM <= free:
            return ""
        return (f"{job.input_path.name} needs about {human_size(size)} and {fs.label} has "
                f"{human_size(free)} left.")

    def _delete_after_send(self, job: ConversionJob) -> bool:
        if job.member and not self._archive_finished(job.input_path):
            return False
        return self._remove_source(job.input_path, kept=job.output_path)

    def _remove_source(self, source: Path, kept: Path | None = None) -> bool:
        """Delete the source, with its tracks if it is a cue sheet."""
        in_use = {_same(t) for t in tracks(kept)} if kept is not None else set()
        listed = [t for t in tracks(source) if _same(t) not in in_use]
        try:
            source.unlink()
        except OSError as exc:
            self.events.log(f"Could not delete {source.name}: {exc}")
            return False
        for track in listed:
            try:
                track.unlink(missing_ok=True)
            except OSError as exc:
                self.events.log(f"Could not delete {track.name}: {exc}")
        return True

    @staticmethod
    def _measure(job: ConversionJob) -> None:
        # Now, because the converter may have changed the output's name.
        job.output_size = _size(job.output_path)

    @staticmethod
    def _nothing_to_do(job: ConversionJob) -> bool:
        if job.member or job.format is CompressionFormat.NDS_TRIM:
            return False
        if job.options.get("mode") not in (None, ConversionMode.COMPRESS.value,
                                           ConversionMode.MOVE.value):
            return False
        try:
            return job.output_path.resolve() == job.input_path.resolve()
        except OSError:
            return job.output_path == job.input_path

    def execute(self, row: int, job: ConversionJob) -> tuple[bool, str]:
        """Convert the file, or copy it if it only has to move."""
        parent = job.output_path.parent
        if not parent.is_file():
            # For `Game.7z/Game.7z` the parent is still the source file. `place_file`
            # handles that.
            parent.mkdir(parents=True, exist_ok=True)
        original = job.input_path
        converter = get_converter(job.format)
        progress = self._progress(row)
        try:
            # Write it straight to its folder. A cue sheet needs its tracks from the archive
            # too, so it takes the longer way below.
            if job.member and only_copies(job) and not is_sheet(Path(job.member)):
                return self._place_archive_member(job, progress)

            with self._opened(job, progress) as source:
                job.input_path = source
                if only_copies(job):
                    self.events.log(f"Copying into {job.output_path.parent.name}...")
                    return place_file(job, on_progress=progress)
                converter.on_progress = progress
                try:
                    return converter.convert(job)
                finally:
                    converter.on_progress = None
        finally:
            job.input_path = original

    def _progress(self, row: int) -> Callable[[int], None]:
        return lambda pct: self.events.progress(row, pct)

    def _place_archive_member(self, job: ConversionJob,
                              progress: Callable[[int], None]) -> tuple[bool, str]:
        archive = job.input_path
        self.events.log(f"Extracting into {job.output_path.parent.name}...")
        try:
            extract_member_to(archive, job.member, job.output_path, on_progress=progress)
        except UnpackError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, f"Could not extract into its folder: {exc}"
        return True, "Placed in its game folder."

    @contextmanager
    def _opened(self, job: ConversionJob, progress: Callable[[int], None]) -> Iterator[Path]:
        """The file to convert, unpacked first if it's in an archive.

        Jobs from the same archive share one unpacked copy.
        """
        if not job.member:
            yield job.input_path
            return
        archive = job.input_path
        if self._pending_members[archive] <= 0:
            with unpacked(archive, job.member, on_progress=progress) as inner:
                yield inner
            return
        scratch = self._scratches.get(archive)
        if scratch is None:
            scratch = ArchiveScratch(archive, on_progress=progress)
            self._scratches[archive] = scratch
        yield scratch.path_for(job.member)

    def _settle(self, job: ConversionJob, *, failed: bool) -> None:
        """Mark a job from an archive as finished, once. After the last one the unpacked copy
        is deleted.
        """
        if not job.member or id(job) in self._settled:
            return
        self._settled.add(id(job))
        archive = job.input_path
        if failed:
            self._failed_archives.add(archive)
        self._pending_members[archive] -= 1
        if self._pending_members[archive] <= 0 and archive in self._scratches:
            self._scratches.pop(archive).close()

    def _archive_finished(self, archive: Path) -> bool:
        return self._pending_members[archive] <= 0 and archive not in self._failed_archives

    def _close_scratches(self) -> None:
        for scratch in self._scratches.values():
            scratch.close()
        self._scratches.clear()

    def delete_source(self, job: ConversionJob, started_at: float) -> bool:
        """Delete the source, but only if this run wrote a proper output.

        The modified time matters. A tool can exit with 0 without writing anything, and an
        old output would then pass for a new one.
        """
        try:
            if job.member and not self._archive_finished(job.input_path):
                # Another ROM from this archive isn't done yet, or it failed.
                return False
            if job.output_path.resolve() == job.input_path.resolve():
                return False
            if not job.input_path.is_file():
                # Already moved into its folder, which now has this name.
                return True
            if not job.output_path.is_file() or job.output_path.stat().st_size == 0:
                self.events.log(f"Kept {job.input_path.name}: the output looks empty.")
                return False
            if job.output_path.stat().st_mtime < started_at - CLOCK_MARGIN:
                self.events.log(
                    f"Kept {job.input_path.name}: {job.output_path.name} was already "
                    "there and this run did not write it.")
                return False
        except OSError as exc:
            self.events.log(f"Could not delete {job.input_path.name}: {exc}")
            return False
        return self._remove_source(job.input_path, kept=job.output_path)


def _size(path: Path) -> int:
    """Size of a file, a disc with its tracks, or a folder. 0 if it isn't there."""
    if path.is_dir():
        return sum(file.stat().st_size for file in path.rglob("*") if file.is_file())
    return disc_size(path)


def _same(path: Path) -> Path:
    try:
        return path.resolve()
    except OSError:
        return path


def only_copies(job: ConversionJob) -> bool:
    """True if the ROM isn't converted, only copied or taken out of its archive."""
    if job.options.get("mode") == ConversionMode.MOVE.value:
        return True
    if is_decompress(job) or job.format in (
            CompressionFormat.NDS_TRIM, CompressionFormat.DEC_3DS):
        return False
    source = Path(job.member) if job.member else job.input_path
    return source.suffix.lower() == job.output_path.suffix.lower()


def _remove_leftovers(folder: Path) -> None:
    """Delete what a crash or power cut left here. Newer ones can belong to another window."""
    with suppress(OSError):
        for path in folder.glob(f"{WORKSHOP}*"):
            if path.is_dir() and time.time() - path.stat().st_mtime > LEFTOVER_AGE:
                shutil.rmtree(path, ignore_errors=True)
