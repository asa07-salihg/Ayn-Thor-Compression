"""Download, check and install the converters.

Nothing goes into `tools/` until its SHA-256 matches. Archives are unpacked in a temporary
folder and only the files that are needed get copied.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from aynthor.core import net
from aynthor.core.net import sha256_of
from aynthor.core.system import no_window_kwargs, tools_dir
from aynthor.core.text import leads_outside
from aynthor.core.tools.manifest import (
    BOOTSTRAP_KEY,
    INSTALLABLE,
    SPECS_BY_KEY,
    TOOL_SPECS,
    ToolFile,
    ToolSpec,
)
from aynthor.core.tools.pins import clear_pin, effective_file_hashes, save_pin
from aynthor.core.tools.versions import url_for_tag

Progress = Callable[[str], None]

# Far more than any real release has. The archive isn't checked yet at this point, so it
# could contain anything.
_MAX_MEMBERS = 10_000
_MAX_UNPACKED = 4 * 1024**3


class ToolError(RuntimeError):
    """The message can be shown as it is."""


class ToolsManager:
    def __init__(self) -> None:
        self.tools_root = tools_dir()
        self.tools_root.mkdir(parents=True, exist_ok=True)
        self._available: dict[str, bool] = {}

    def refresh(self) -> None:
        """Look for the tools again."""
        self._available.clear()

    def is_available(self, key: str) -> bool:
        """Remembered until `refresh`, because the window asks often."""
        cached = self._available.get(key)
        if cached is not None:
            return cached
        self._available[key] = self._probe(key)
        return self._available[key]

    def _probe(self, key: str) -> bool:
        spec = SPECS_BY_KEY.get(key)
        if spec is None:
            return False
        if spec.pip_package:
            # nsz is part of the exe.
            return importlib.util.find_spec(spec.pip_package) is not None
        return all((self.tools_root / name).is_file() for name in spec.filenames())

    def status(self) -> dict[str, bool]:
        return {spec.key: self.is_available(spec.key) for spec in INSTALLABLE}

    def matches_manifest(self, key: str) -> bool:
        """True if the installed files have the expected checksums.

        Those come from `pins.json` for a tool the user updated, otherwise from the
        manifest. DolphinTool has none and always counts as matching.
        """
        spec = SPECS_BY_KEY.get(key)
        if spec is None or spec.pip_package:
            return True
        expected_hashes = effective_file_hashes(spec)
        for name, digest in expected_hashes.items():
            if digest is None:
                continue
            path = self.tools_root / name
            if not path.is_file() or sha256_of(path) != digest:
                return False
        return True

    def outdated(self) -> list[str]:
        """Installed tools that differ from this release's versions."""
        return [
            spec.key
            for spec in INSTALLABLE
            if self.is_available(spec.key) and not self.matches_manifest(spec.key)
        ]

    def install_all(self, progress: Progress | None = None) -> list[str]:
        """Install what is missing or outdated. Returns the errors."""
        say = progress or (lambda _msg: None)
        errors: list[str] = []

        for spec in TOOL_SPECS:
            present = self.is_available(spec.key) or (
                spec.key == BOOTSTRAP_KEY and (self.tools_root / "7zr.exe").is_file()
            )
            if present and not self.matches_manifest(spec.key):
                say(f"{spec.label}: installed copy is not {spec.version}, replacing it")
                present = False
            if present:
                if spec.key != BOOTSTRAP_KEY:
                    say(f"{spec.label}: already installed")
                continue
            try:
                self.install(spec.key, say)
                self.refresh()
            except Exception as exc:  # noqa: BLE001 - every failure is reportable
                message = f"{spec.label}: {exc}"
                if spec.manual_hint:
                    message += f"\n  {spec.manual_hint}"
                errors.append(message)
                say(f"FAILED {message}")

        return errors

    def install(self, key: str, progress: Progress | None = None) -> None:
        say = progress or (lambda _msg: None)
        spec = SPECS_BY_KEY[key]

        if spec.pip_package:
            say(f"{spec.label}: installing {spec.pip_package} with pip")
            self._pip_install(spec.pip_package)
            say(f"{spec.label}: installed")
            return

        if spec.needs_7zr and not (self.tools_root / "7zr.exe").is_file():
            self.install(BOOTSTRAP_KEY, say)

        if not spec.url:
            raise ToolError(spec.manual_hint or "This tool has to be installed by hand.")

        say(f"{spec.label}: downloading {spec.version}")
        with self._fetched(spec, spec.url) as staged:
            self._verify(spec, staged)
            self._copy_in(staged)
            clear_pin(key)
        say(f"{spec.label}: installed and verified")

    def upgrade(self, key: str, tag: str, progress: Progress | None = None) -> None:
        """Install version `tag` and save its checksum in pins.json."""
        say = progress or (lambda _msg: None)
        spec = SPECS_BY_KEY[key]

        if spec.pip_package:
            say(f"{spec.label}: upgrading {spec.pip_package} with pip")
            self._pip_install(spec.pip_package)
            say(f"{spec.label}: installed")
            return

        if any(f.sha256 is None for f in spec.files):
            raise ToolError(
                f"{spec.label} publishes no checksum. Use 'Use my own DolphinTool...' "
                "or wait for the next app release."
            )

        if key == "7z":
            # The 7zr from the same release is needed to unpack it.
            self.upgrade(BOOTSTRAP_KEY, tag, say)

        if spec.needs_7zr and not (self.tools_root / "7zr.exe").is_file():
            self.install(BOOTSTRAP_KEY, say)

        try:
            url = url_for_tag(spec, tag)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc

        say(f"{spec.label}: downloading {tag}")
        with self._fetched(spec, url) as staged:
            hashes = {name: sha256_of(path) for name, path in staged.items()}
            self._copy_in(staged)
            save_pin(key, version=tag, url=url, files=hashes)
        say(f"{spec.label}: installed {tag} and saved its checksum")

    def upgrade_all(
        self,
        updates: list[tuple[str, str]],
        progress: Progress | None = None,
    ) -> list[str]:
        """Update several tools. Returns the errors."""
        say = progress or (lambda _msg: None)
        errors: list[str] = []
        for key, tag in updates:
            try:
                self.upgrade(key, tag, say)
                self.refresh()
            except Exception as exc:  # noqa: BLE001
                message = f"{SPECS_BY_KEY[key].label}: {exc}"
                errors.append(message)
                say(f"FAILED {message}")
        return errors

    @contextmanager
    def _fetched(self, spec: ToolSpec, url: str) -> Iterator[dict[str, Path]]:
        """Download and unpack a tool. Yields file name -> path in a temporary folder."""
        scratch = self.tools_root / f"_staging_{spec.key}"
        shutil.rmtree(scratch, ignore_errors=True)
        scratch.mkdir(parents=True)
        try:
            yield self._stage(spec, net.download(url, scratch / "download.bin"), scratch)
        except net.NetworkError as exc:
            raise ToolError(str(exc)) from exc
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def _copy_in(self, staged: dict[str, Path]) -> None:
        for name, path in staged.items():
            shutil.copy2(path, self.tools_root / name)

    def _stage(self, spec: ToolSpec, download: Path, scratch: Path) -> dict[str, Path]:
        """Unpack the download and find the files that are needed."""
        if spec.archive == "exe":
            only = spec.files[0]
            target = scratch / only.name
            download.replace(target)
            return {only.name: target}

        extracted = scratch / "unpacked"
        extracted.mkdir()
        if spec.archive == "zip":
            self._extract_zip(download, extracted)
        elif spec.archive == "7z":
            self._extract_7z(download, extracted)
        else:
            raise ToolError(f"Unsupported archive type: {spec.archive}")

        staged: dict[str, Path] = {}
        for wanted in spec.files:
            found = self._find_member(extracted, wanted)
            if found is None:
                if wanted.optional:
                    continue
                raise ToolError(f"{wanted.member or wanted.name} was not in the archive.")
            self._assert_inside(extracted, found)
            staged[wanted.name] = found
        return staged

    @staticmethod
    def _assert_inside(root: Path, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_relative_to(root.resolve()):
            raise ToolError(f"Archive wrote outside the extraction folder: {path}")
        return resolved

    def _extract_zip(self, archive: Path, into: Path) -> None:
        with zipfile.ZipFile(archive) as opened:
            members = opened.infolist()
            # A small archive can unpack to far more than fits on the disk.
            if len(members) > _MAX_MEMBERS:
                raise ToolError(
                    f"Archive holds {len(members)} entries, more than the "
                    f"{_MAX_MEMBERS} a converter release ever should.")
            declared = sum(info.file_size for info in members)
            if declared > _MAX_UNPACKED:
                raise ToolError(
                    f"Archive unpacks to {declared / 1e9:.1f} GB, over the "
                    f"{_MAX_UNPACKED / 1e9:.0f} GB limit.")
            for info in members:
                if leads_outside(info.filename):
                    raise ToolError(f"Archive entry leads outside its folder: {info.filename}")
            opened.extractall(into)

    def _extract_7z(self, archive: Path, into: Path) -> None:
        # Only our checked copy. A 7z found on PATH could be anything.
        seven_zr = self.tools_root / "7zr.exe"
        if not seven_zr.is_file():
            raise ToolError(
                "The verified 7zr is not installed, and no other copy is trusted "
                "to unpack this. Install the tools again from the Tools window.")
        result = subprocess.run(
            [str(seven_zr), "x", str(archive), f"-o{into}", "-y"],
            capture_output=True, text=True, check=False, **no_window_kwargs(),
        )
        if result.returncode != 0:
            raise ToolError((result.stderr or result.stdout or "7zr failed").strip())

        # 7-Zip should have refused these already.
        for extracted in into.rglob("*"):
            self._assert_inside(into, extracted)

    @staticmethod
    def _find_member(root: Path, wanted: ToolFile) -> Path | None:
        """Find a file by the end of its path, because the top folder usually has the version
        in its name.
        """
        needle = (wanted.member or wanted.name).replace("\\", "/").lower()
        for candidate in sorted(root.rglob("*")):
            if not candidate.is_file():
                continue
            path = candidate.relative_to(root).as_posix().lower()
            if path == needle or path.endswith("/" + needle):
                return candidate
        return None

    @staticmethod
    def _verify(spec: ToolSpec, staged: dict[str, Path]) -> None:
        for wanted in spec.files:
            path = staged.get(wanted.name)
            if path is None or wanted.sha256 is None:
                continue
            actual = sha256_of(path)
            if actual != wanted.sha256:
                raise ToolError(
                    f"{wanted.name} does not match the checksum and was not installed.\n"
                    f"  expected {wanted.sha256}\n  got      {actual}")

    @staticmethod
    def _pip_install(package: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", package],
            capture_output=True, text=True, check=False, **no_window_kwargs(),
        )
        if result.returncode != 0:
            raise ToolError((result.stderr or result.stdout or "pip failed").strip())
