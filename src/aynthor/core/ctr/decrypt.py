"""Decrypt 3DS carts and CIAs.

A Python version of the Batch CIA 3DS Decryptor Redux script:

    ctrtool  reads the title id, version and crypto key
    decrypt  writes the decrypted partitions
    makerom  packs them into a .cci or .cia again

decrypt.exe writes next to itself, so the tools run from a folder of their own.

https://github.com/xxmichibxx/Batch-CIA-3DS-Decryptor-Redux
https://www.3dbrew.org/wiki/Title_list
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path

from aynthor.core.converters.base import missing_tool
from aynthor.core.net import sha256_of
from aynthor.core.system import app_data_dir, run_tool, tools_dir

Emit = Callable[[str], None]

REQUIRED_TOOLS = ("ctrtool.exe", "decrypt.exe", "makerom.exe", "seeddb.bin")

_TITLE_ID_RE = re.compile(r"Title\s?id:\s*([0-9a-fA-F]{16})")
_VERSION_RE = re.compile(r"TitleVersion:\s*(\d+)")
# ctrtool prints " > Crypto Key None" or "Crypto Key: None", depending on the version.
_CRYPTO_RE = re.compile(r"Crypto Key:?[ \t]*(\S.*)")
_CONTENT_ID_RE = re.compile(r"ContentId:\s*([0-9a-fA-F]{8})")

# Partition name -> index in the .cci.
_3DS_PARTITIONS = {
    "Main": 0,
    "Manual": 1,
    "DownloadPlay": 2,
    "Partition4": 3,
    "Partition5": 4,
    "Partition6": 5,
    "N3DSUpdateData": 6,
    "UpdateData": 7,
}

_SYSTEM_PREFIXES = ("00040010", "0004001b", "00040030", "0004009b",
                    "000400db", "00040130", "00040138")
_TWL_PREFIXES = ("00048005", "0004800f", "00048004")


class DecryptError(RuntimeError):
    pass


def workdir() -> Path:
    path = app_data_dir() / "3ds"
    path.mkdir(parents=True, exist_ok=True)
    return path


def missing_tools() -> list[str]:
    """Which of the needed files aren't there."""
    tools = tools_dir()
    return [name for name in REQUIRED_TOOLS if not (tools / name).is_file()]


def _stage_tools(dest: Path) -> None:
    tools = tools_dir()
    for name in REQUIRED_TOOLS:
        src = tools / name
        if not src.is_file():
            raise DecryptError(missing_tool(f"{Path(name).stem} (3DS Decryptor)", tools))
        target = dest / name
        # Compare the contents. The tools are started from this folder, and anyone can write
        # to it.
        if not target.is_file() or sha256_of(target) != sha256_of(src):
            target.unlink(missing_ok=True)
            shutil.copy2(src, target)


def _clean_ncch(dest: Path) -> None:
    for leftover in dest.glob("*.ncch"):
        leftover.unlink(missing_ok=True)
    for leftover in dest.glob("*.app*"):
        leftover.unlink(missing_ok=True)


def analyze(rom: Path, work: Path) -> tuple[str, int, str]:
    """Return (title id, version, crypto key line)."""
    result = run_tool(
        work / "ctrtool.exe",
        ["--seeddb=seeddb.bin", str(rom)],
        cwd=work,
    )
    text = (result.stdout or "") + (result.stderr or "")
    if "ERROR" in text and "Title id" not in text:
        raise DecryptError("Invalid or unreadable CIA/3DS file.")
    title_id = _TITLE_ID_RE.search(text)
    version = _VERSION_RE.search(text)
    crypto = _CRYPTO_RE.search(text)
    return (
        title_id.group(1) if title_id else "",
        int(version.group(1)) if version else 0,
        crypto.group(1).strip() if crypto else "",
    )


def content_ids(rom: Path, work: Path) -> list[str]:
    result = run_tool(work / "ctrtool.exe", ["--seeddb=seeddb.bin", str(rom)], cwd=work)
    return _CONTENT_ID_RE.findall((result.stdout or "") + (result.stderr or ""))


def _dump_ncch(rom: Path, work: Path, emit: Emit) -> list[Path]:
    """Write `<stem>.<part>.ncch` files next to decrypt.exe."""
    _clean_ncch(work)
    emit(f"Decrypting partitions: {rom.name}")
    result = run_tool(work / "decrypt.exe", [str(rom)], cwd=work)
    ncch = sorted(work.glob("*.ncch"))
    if result.returncode != 0 or not ncch:
        output = (result.stderr or result.stdout).strip().splitlines()
        reason = f" It said: {output[-1]}" if output else ""
        raise DecryptError(f"decrypt.exe could not read this file.{reason}")
    return ncch


def _part_key(path: Path) -> str:
    # `<stem>.<part>.ncch`. The stem can contain dots.
    return path.suffixes[-2].lstrip(".") if len(path.suffixes) >= 2 else path.stem


def decrypt_cart(rom: Path, output: Path, emit: Emit) -> Path:
    """Decrypt a .3ds or .cci into a trimmed .cci."""
    work = workdir()
    _stage_tools(work)
    try:
        title_id, version, crypto = analyze(rom, work)
        if "None" in crypto:
            raise DecryptError("Already decrypted (Crypto Key: None).")
        emit(f"Title {title_id} v{version}")
        ncch = _dump_ncch(rom, work, emit)

        args = ["-f", "cci", "-ignoresign", "-target", "p", "-o", str(output)]
        for part in ncch:
            index = _3DS_PARTITIONS.get(_part_key(part))
            if index is None:
                continue
            args += ["-i", f"{part.name}:{index}:{index}"]
        emit("Rebuilding CCI...")
        output.unlink(missing_ok=True)
        result = run_tool(work / "makerom.exe", args, cwd=work)
        if result.returncode != 0 or not output.is_file():
            output.unlink(missing_ok=True)
            raise DecryptError("makerom failed to build the CCI.")
        return output
    finally:
        _clean_ncch(work)


def decrypt_cia(rom: Path, output: Path, emit: Emit, *, to_cci: bool = False) -> Path:
    """Decrypt a .cia, and turn games into .cci if asked to."""
    work = workdir()
    _stage_tools(work)
    try:
        title_id, version, crypto = analyze(rom, work)
        prefix = title_id[:8].lower()
        if prefix in _TWL_PREFIXES:
            raise DecryptError("TWL (DSiWare) titles are not supported. "
                               "Play them with melonDS instead.")
        if "None" in crypto:
            raise DecryptError("Already decrypted (Crypto Key: None).")
        if "Secure" not in crypto:
            raise DecryptError(f"Unsupported CIA type (title {title_id or '?'}).")
        emit(f"Title {title_id} v{version}")

        is_patch = prefix == "0004000e"
        is_dlc = prefix == "0004008c"
        is_game = prefix == "00040000"
        is_demo = prefix == "00040002"
        if not (is_patch or is_dlc or is_game or is_demo or prefix in _SYSTEM_PREFIXES):
            raise DecryptError(f"Unknown CIA type (title {title_id}).")

        ids = content_ids(rom, work) if (is_patch or is_dlc) else []
        ncch = _dump_ncch(rom, work, emit)

        args = ["-f", "cia"]
        if is_dlc:
            args.append("-dlc")
        args += ["-ignoresign", "-target", "p", "-o", str(output)]
        for i, part in enumerate(ncch):
            if is_patch or is_dlc:
                content_id = int(ids[i], 16) if i < len(ids) else i
                args += ["-i", f"{part.name}:{i}:{content_id}"]
            else:
                args += ["-i", f"{part.name}:{i}:{i}"]
        args += ["-ver", str(version)]
        emit("Rebuilding CIA...")
        output.unlink(missing_ok=True)
        result = run_tool(work / "makerom.exe", args, cwd=work)
        if result.returncode != 0 or not output.is_file():
            output.unlink(missing_ok=True)
            raise DecryptError("makerom failed to build the CIA.")

        if to_cci and is_game:
            cci_out = output.with_suffix(".cci")
            if cci_out.exists():
                # The conflict setting only covered `output`.
                emit(f"{cci_out.name} already exists; keeping the decrypted CIA.")
                return output
            emit("Converting to CCI...")
            run_tool(work / "makerom.exe", ["-ciatocci", str(output), "-o", str(cci_out)], cwd=work)
            if cci_out.is_file():
                output.unlink(missing_ok=True)
                return cci_out
            emit("CCI conversion failed; keeping the decrypted CIA.")
        return output
    finally:
        _clean_ncch(work)
