"""The tools the app can install, each with a fixed version and SHA-256.

DolphinTool is the exception. Dolphin publishes no checksums for its Windows builds.
THIRD-PARTY-NOTICES.md says how to check the others yourself.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolFile:
    """One file in `tools/`."""

    name: str
    # Where the file is in the archive. None if the download is the file.
    member: str | None = None
    # None if the project publishes nothing to check against.
    sha256: str | None = None
    optional: bool = False


@dataclass(frozen=True)
class ToolSpec:
    key: str
    label: str
    description: str
    homepage: str
    license: str
    version: str
    files: tuple[ToolFile, ...]
    url: str | None = None
    pip_package: str | None = None
    # exe, zip or 7z.
    archive: str = "exe"
    needs_7zr: bool = False
    manual_hint: str = ""
    formats: tuple[str, ...] = field(default_factory=tuple)

    def filenames(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.files if not f.optional)


# Unpacks the .7z downloads. It's a single exe without dependencies.
BOOTSTRAP_KEY = "7zr"


TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        key=BOOTSTRAP_KEY,
        label="7zr (bootstrap)",
        description="Standalone extractor used to unpack the other tools' .7z archives.",
        homepage="https://www.7-zip.org/",
        license="LGPL-2.1-or-later",
        version="26.06",
        url="https://github.com/ip7z/7zip/releases/download/26.06/7zr.exe",
        archive="exe",
        files=(
            ToolFile("7zr.exe",
                     sha256="e80db2dad715a6c5adabe292d31ed54e11f4e9b99ca349827b50573b175891bc"),
        ),
    ),
    ToolSpec(
        key="chdman",
        label="chdman (MAME)",
        description="CHD for PS1, PS2, PSP and Dreamcast disc images.",
        homepage="https://www.mamedev.org/",
        license="GPL-2.0-or-later",
        version="namDHC v2.0 build",
        url="https://github.com/umageddon/namDHC/releases/download/v2.0/chdman.exe",
        archive="exe",
        files=(
            ToolFile("chdman.exe",
                     sha256="e475e5422e17557f38ec8e430e001cf566f377fed353d43c33a9fd8ce70c729d"),
        ),
        manual_hint="Or install MAME from mamedev.org and copy chdman.exe into tools/.",
        formats=("CHD",),
    ),
    ToolSpec(
        key="DolphinTool",
        label="DolphinTool",
        description="RVZ for GameCube and Wii disc images.",
        homepage="https://dolphin-emu.org/",
        license="GPL-2.0-or-later",
        version="2506a",
        url="https://dl.dolphin-emu.org/releases/2506a/dolphin-2506a-x64.7z",
        archive="7z",
        needs_7zr=True,
        files=(ToolFile("DolphinTool.exe", member="DolphinTool.exe", sha256=None),),
        manual_hint=(
            "Dolphin builds are unsigned and unpublished as checksums. If you already "
            "have Dolphin installed, use 'Select DolphinTool...' to copy the exe you "
            "already trust instead of downloading a second one."
        ),
        formats=("RVZ",),
    ),
    ToolSpec(
        key="maxcso",
        label="maxcso",
        description="CSO, ZSO and DAX for PSP and PS2 ISO images.",
        homepage="https://github.com/unknownbrackets/maxcso",
        license="ISC",
        version="1.13.0",
        url="https://github.com/unknownbrackets/maxcso/releases/download/v1.13.0/maxcso_v1.13.0_windows.7z",
        archive="7z",
        needs_7zr=True,
        files=(
            ToolFile("maxcso.exe", member="maxcso.exe",
                     sha256="05f90b74c4ccdb48f93f9e4c51cc96eb959fd7596d79ba80cf6d8008495fadfb"),
        ),
        formats=("CSO",),
    ),
    ToolSpec(
        key="7z",
        label="7-Zip",
        description="7z and ZIP archives for cartridge ROMs and arcade romsets.",
        homepage="https://www.7-zip.org/",
        license="LGPL-2.1-or-later",
        version="26.06",
        url="https://github.com/ip7z/7zip/releases/download/26.06/7z2606-extra.7z",
        archive="7z",
        needs_7zr=True,
        # The archive has three files named 7za.exe. This is the 64-bit one.
        files=(
            ToolFile("7za.exe", member="x64/7za.exe",
                     sha256="dd3757f31c97e33776f2590317d4fb12f2da075db3dbb1e3f94d0f2a01d84ffa"),
            ToolFile("7za.dll", member="x64/7za.dll",
                     sha256="2fcf9cea76d55f16c8c9113b63ffb82c66e96bc679b22459436031c252916551"),
        ),
        formats=("7z", "ZIP"),
    ),
    ToolSpec(
        key="ndstrim",
        label="ndstrim",
        description="Trims the unused tail off Nintendo DS cart images.",
        homepage="https://github.com/Nemris/ndstrim",
        license="MIT",
        version="0.2.1",
        url="https://github.com/Nemris/ndstrim/releases/download/v0.2.1/ndstrim_v0.2.1_x86_64-pc-windows-gnu.zip",
        archive="zip",
        files=(
            ToolFile("ndstrim.exe", member="ndstrim.exe",
                     sha256="873aa31f43b8b90378c871b2797c9e9cd1f3c38a996b8edf6e226d0862c71add"),
        ),
        formats=("NDS trim",),
    ),
    ToolSpec(
        key="rom-converto",
        label="rom-converto",
        description="WUA for Wii U, and the preferred ZCCI engine for 3DS.",
        homepage="https://github.com/DevYukine/rom-converto",
        license="MIT",
        version="0.24.0",
        url=("https://github.com/DevYukine/rom-converto/releases/download/v0.24.0/"
             "rom-converto-cli-windows-x64.exe"),
        archive="exe",
        files=(
            ToolFile("rom-converto.exe",
                     sha256="bee0ee3bac4183f8de3c9fd00fde3da6f73d92a2af2db203b525ea421d7ea5a4"),
        ),
        formats=("WUA", "ZCCI"),
    ),
    ToolSpec(
        key="3ds-decryptor",
        label="3DS Decryptor",
        description="ctrtool, decrypt and makerom: removes 3DS cart and CIA encryption.",
        homepage="https://github.com/xxmichibxx/Batch-CIA-3DS-Decryptor-Redux",
        license="MIT",
        version="1.0.6.3",
        # A tag, because a branch archive changes.
        url=("https://github.com/xxmichibxx/Batch-CIA-3DS-Decryptor-Redux/archive/"
             "refs/tags/v1.0.6.3.zip"),
        archive="zip",
        files=(
            ToolFile("ctrtool.exe", member="bin/ctrtool.exe",
                     sha256="921ab18aa2e0ca4ed1e7537f7dc1803a6eaae7c7251a678d6704111c7cb912e5"),
            ToolFile("decrypt.exe", member="bin/decrypt.exe",
                     sha256="35506bc9c5610cd41c7a6e6c377b01bca30217e61d5b5e4842156120fa9e59a0"),
            ToolFile("makerom.exe", member="bin/makerom.exe",
                     sha256="db810fb9c3d41ecaefa8fcbd13140ecafe9b95e6303cd9244c12a2bca70fa938"),
            ToolFile("seeddb.bin", member="bin/seeddb.bin",
                     sha256="ccdcea5e4465194158737462436ec10ae48669dd961902282ac2861e260d03c9"),
        ),
        formats=("Decrypt 3DS",),
    ),
    ToolSpec(
        key="z3ds_compress",
        label="z3ds_compress",
        description="Reference Azahar ZCCI compressor. Optional fallback for rom-converto.",
        homepage="https://github.com/energeticokay/z3ds_compress",
        license="GPL-3.0-or-later",
        version="corruption_fix",
        url=("https://github.com/energeticokay/z3ds_compress/releases/download/"
             "corruption_fix/z3ds_compressor_windows.zip"),
        archive="zip",
        files=(
            ToolFile("z3ds_compressor.exe", member="z3ds_compressor.exe",
                     sha256="d83f6f557896ef74bd491b9a6443d99db7b2ba7754e465a5c0d5d52369da6576"),
            ToolFile("libstdc++-6.dll", member="libstdc++-6.dll",
                     sha256="428d22a8a4d25e39edad36851122701b3460c2bcf628884cdd2664530d2dd634"),
            ToolFile("libwinpthread-1.dll", member="libwinpthread-1.dll",
                     sha256="f0c48bcf1f1f0a65b4f99406f56db7349ded8866cd86548687ab6a98e859af35"),
            ToolFile("libzstd.dll", member="libzstd.dll",
                     sha256="b13d4f30b93c96823473d742dda0075f7334cba03a40c33d8a7dc282e37b1500"),
            ToolFile("libgcc_s_seh-1.dll", member="libgcc_s_seh-1.dll",
                     sha256="2de4355648441db0230a9aba1a149fc829b094f83c14c37ea3f775356d33d8b1"),
        ),
        formats=("ZCCI",),
    ),
    ToolSpec(
        key="nsz",
        label="nsz",
        description="NSZ and XCZ for Nintendo Switch titles. Installed as a Python package.",
        homepage="https://github.com/nicoboss/nsz",
        license="MIT",
        version=">=5.0.0",
        pip_package="nsz",
        # pip checks this one.
        files=(),
        formats=("NSZ",),
    ),
)

SPECS_BY_KEY = {spec.key: spec for spec in TOOL_SPECS}

INSTALLABLE = tuple(spec for spec in TOOL_SPECS if spec.key != BOOTSTRAP_KEY)
