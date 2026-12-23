"""Check for a new release and replace the exe with it.

This only runs when the user asks. The download has to match the release's SHA256SUMS.txt. A
running exe can't be overwritten, so a small script swaps the files once the app has closed.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aynthor import CHECKSUM_ASSET, PROJECT_REPO, RELEASE_ASSET, __version__
from aynthor.core import net
from aynthor.core.runtime import is_frozen
from aynthor.core.system import no_window_kwargs
from aynthor.core.text import version_numbers

LATEST_RELEASE_API = f"https://api.github.com/repos/{PROJECT_REPO}/releases/latest"

_TIMEOUT = 15


class UpdateError(RuntimeError):
    """The message can be shown as it is."""


@dataclass(frozen=True)
class Release:
    version: str          # normalised, without the leading v
    tag: str
    page_url: str
    notes: str
    asset_url: str | None
    asset_size: int
    checksum_url: str | None

    @property
    def is_installable(self) -> bool:
        return bool(self.asset_url and self.checksum_url)


def is_newer(candidate: str, current: str = __version__) -> bool:
    return version_numbers(candidate) > version_numbers(current)


def fetch_latest(timeout: int = _TIMEOUT) -> Release:
    """The latest release on GitHub."""
    try:
        payload = net.fetch_json(LATEST_RELEASE_API, timeout=timeout)
    except net.NetworkError as exc:
        if exc.status == 404:
            raise UpdateError("There is no release yet.") from exc
        raise UpdateError(str(exc)) from exc

    assets = {a.get("name"): a for a in payload.get("assets", []) if a.get("name")}
    exe = assets.get(RELEASE_ASSET)
    checksums = assets.get(CHECKSUM_ASSET)
    tag = str(payload.get("tag_name") or "")

    return Release(
        version=tag.lstrip("vV"),
        tag=tag,
        page_url=str(payload.get("html_url") or ""),
        notes=str(payload.get("body") or "").strip(),
        asset_url=exe.get("browser_download_url") if exe else None,
        asset_size=int(exe.get("size", 0)) if exe else 0,
        checksum_url=checksums.get("browser_download_url") if checksums else None,
    )


def check() -> Release | None:
    """The latest release if it is newer than this one, or None."""
    release = fetch_latest()
    return release if is_newer(release.version) else None


def _download(url: str, destination: Path, on_progress: Callable[[int], None] | None,
              expected_size: int = 0) -> Path:
    try:
        return net.download(url, destination, on_progress,
                            expected_size=expected_size, timeout=_TIMEOUT)
    except net.NetworkError as exc:
        raise UpdateError(str(exc)) from exc


def _expected_digest(checksum_text: str, asset_name: str) -> str:
    """Find the hash for `asset_name` in the checksum file.

    It has to be a real SHA-256 and the file may only be listed once.
    """
    found: list[str] = []
    for line in checksum_text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == asset_name:
            found.append(parts[0].lower())

    if not found:
        raise UpdateError(f"{asset_name} is not listed in {CHECKSUM_ASSET}.")
    if len(set(found)) > 1:
        raise UpdateError(
            f"{CHECKSUM_ASSET} lists {asset_name} more than once, with different "
            "hashes. Nothing was installed.")
    digest = found[0]
    if not _SHA256_RE.fullmatch(digest):
        raise UpdateError(
            f"The hash listed for {asset_name} is not a SHA-256. Nothing was "
            "installed.")
    return digest


def download_verified(release: Release,
                      on_progress: Callable[[int], None] | None = None) -> Path:
    """Download the new exe next to the current one and check it."""
    if not (release.asset_url and release.checksum_url):
        raise UpdateError(
            f"Release {release.tag} has no {RELEASE_ASSET} with a {CHECKSUM_ASSET} "
            "beside it, so it cannot be verified. Download it by hand instead.")

    # Same drive, so replacing it is only a rename.
    target_dir = (Path(sys.executable).resolve().parent if is_frozen()
                  else Path(tempfile.gettempdir()))
    download = target_dir / f"{RELEASE_ASSET}.new"
    download.unlink(missing_ok=True)

    with tempfile.TemporaryDirectory() as scratch:
        sums = _download(release.checksum_url, Path(scratch) / CHECKSUM_ASSET, None)
        expected = _expected_digest(sums.read_text(encoding="utf-8", errors="replace"),
                                    RELEASE_ASSET)

    _download(release.asset_url, download, on_progress, release.asset_size)
    actual = net.sha256_of(download)
    if actual != expected:
        download.unlink(missing_ok=True)
        raise UpdateError(
            "The download did not match the checksum published with the release "
            f"and was discarded.\n  expected {expected}\n  got      {actual}")

    if on_progress:
        on_progress(100)
    return download


# These can't be passed to a batch file.
_UNSCRIPTABLE = ('"', '\r', '\n')

_SHA256_RE = re.compile(r"[0-9a-f]{64}")

_SWAP_SCRIPT = """@echo off
chcp 65001 >nul
setlocal
set "TARGET=%AYN_TARGET%"
set "NEW=%AYN_NEW%"
set "OLD=%AYN_TARGET%.old"

for /l %%i in (1,1,60) do (
    ping -n 2 127.0.0.1 >nul
    del "%OLD%" >nul 2>&1
    move /y "%TARGET%" "%OLD%" >nul 2>&1 && goto :replace
)
goto :cleanup

:replace
move /y "%NEW%" "%TARGET%" >nul 2>&1 || move /y "%OLD%" "%TARGET%" >nul 2>&1
start "" "%TARGET%"

:cleanup
ping -n 3 127.0.0.1 >nul
del "%OLD%" >nul 2>&1
del "%~f0" >nul 2>&1
"""


def apply_update(download: Path) -> None:
    """Start the swap script. The app has to quit right after this."""
    if not is_frozen():
        raise UpdateError(
            "This is running from source, so there is no executable to replace. "
            "Use `git pull` instead.")

    target = Path(sys.executable).resolve()
    new = download.resolve()
    for path in (target, new):
        if any(ch in str(path) for ch in _UNSCRIPTABLE):
            raise UpdateError(
                f"This folder cannot be updated automatically because its path "
                f"contains one of {' '.join(_UNSCRIPTABLE)}:\n  {path}\n"
                "Download the new version and replace the file by hand.")

    script = target.parent / "aynthor-update.cmd"
    # The paths are passed as environment variables, because cmd would misread names with ü
    # or & in the file.
    script.write_text(_SWAP_SCRIPT, encoding="utf-8")
    env = os.environ.copy()
    env["AYN_TARGET"] = str(target)
    env["AYN_NEW"] = str(new)
    # Without this the new exe looks for its files in the old one's temporary folder.
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"

    subprocess.Popen(
        ["cmd", "/c", str(script)],
        cwd=str(target.parent),
        env=env,
        close_fds=True,
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        **{k: v for k, v in no_window_kwargs().items() if k != "creationflags"},
    )


def can_self_update() -> bool:
    """False when run from source or from a folder that can't be written to."""
    if not is_frozen():
        return False
    probe = Path(sys.executable).resolve().parent / ".aynthor-write-test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        return False
    return True
