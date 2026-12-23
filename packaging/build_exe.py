"""Build the Windows exe and its checksum file.

    python packaging/build_exe.py [--allow-missing-tools]

It also writes the release notes from CHANGELOG.md and prints the command that publishes the
release. The updater refuses a release without `SHA256SUMS.txt`. With --allow-missing-tools
the exe downloads its tools on first use.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aynthor import CHECKSUM_ASSET, RELEASE_ASSET, __version__

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
SPEC = ROOT / "packaging" / "AynThorCompression.spec"
OUTPUT = ROOT / "dist" / RELEASE_ASSET
CHECKSUMS = ROOT / "dist" / CHECKSUM_ASSET
NOTES = ROOT / "dist" / "release-notes.md"

# Not z3ds_compressor, because rom-converto does the same job and has no DLLs.
BUNDLED_TOOLS = (
    "chdman.exe",
    "DolphinTool.exe",
    "maxcso.exe",
    "7za.exe",
    "rom-converto.exe",
    "ndstrim.exe",
    "ctrtool.exe",
    "decrypt.exe",
    "makerom.exe",
    "seeddb.bin",
)


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Installing PyInstaller.")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller>=6.0"])


def output_is_locked() -> bool:
    if not OUTPUT.is_file():
        return False
    try:
        with OUTPUT.open("ab"):
            return False
    except OSError:
        return True


def main() -> int:
    release_notes(__version__)      # fails now and not after the build
    ensure_pyinstaller()

    if output_is_locked():
        print(f"{OUTPUT.name} is running. Close it and try again.")
        return 1

    missing = [name for name in BUNDLED_TOOLS if not (TOOLS / name).is_file()]
    if missing:
        print("Missing from tools/:", ", ".join(missing))
        if "--allow-missing-tools" not in sys.argv[1:]:
            print("Run `python scripts/fetch_tools.py` first, or pass --allow-missing-tools.")
            return 1
        print("Building without them. The app can download them at runtime.")

    subprocess.check_call(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(SPEC)],
        cwd=ROOT,
    )

    if not OUTPUT.is_file():
        print("PyInstaller finished but produced no exe at", OUTPUT)
        return 1

    digest = write_checksums()
    NOTES.write_text(release_notes(__version__), encoding="utf-8")
    print(f"\n{OUTPUT}  ({OUTPUT.stat().st_size / (1024 * 1024):.1f} MB)")
    print(f"{CHECKSUMS}")
    print(f"  {digest}")
    print("\nOn first run the exe creates a tools/ folder beside itself.")
    print(f"\nTo publish version {__version__}:")
    print(f"  gh release create v{__version__} \"{OUTPUT}\" \"{CHECKSUMS}\" "
          f"--title v{__version__} --notes-file \"{NOTES}\"")
    return 0


def release_notes(version: str) -> str:
    """The section for this version from CHANGELOG.md."""
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for section in changelog.split("\n## ")[1:]:
        heading, _, body = section.partition("\n")
        if heading.strip() == version:
            return body.strip() + "\n"
    raise SystemExit(f"CHANGELOG.md has no section for {version}.")


def write_checksums() -> str:
    """Write `dist/SHA256SUMS.txt` in the format of `sha256sum`, with file names only."""
    digest = hashlib.sha256()
    with OUTPUT.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    hexdigest = digest.hexdigest()
    CHECKSUMS.write_text(f"{hexdigest}  {OUTPUT.name}\n", encoding="utf-8")
    return hexdigest


if __name__ == "__main__":
    raise SystemExit(main())
