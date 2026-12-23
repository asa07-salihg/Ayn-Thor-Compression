"""The format catalogue and output naming."""

from __future__ import annotations

from pathlib import Path

import pytest

from aynthor.core.formats import (
    FORMAT_CATALOG,
    detect_format,
    format_info,
    known_extensions,
    suggest_output_path,
)
from aynthor.core.models import CompressionFormat, ConversionMode


def test_every_format_is_in_the_catalogue():
    assert {info.format for info in FORMAT_CATALOG} == set(CompressionFormat)


def test_no_format_appears_twice():
    formats = [info.format for info in FORMAT_CATALOG]
    assert len(formats) == len(set(formats))


def test_every_entry_explains_itself():
    for info in FORMAT_CATALOG:
        assert info.reason, f"{info.label} has no reason"
        assert info.extensions, f"{info.label} claims no extensions"


def test_every_entry_has_a_sentence_a_beginner_can_read():
    for info in FORMAT_CATALOG:
        assert info.plain, f"{info.label} has no plain description"
        assert info.plain.endswith("."), info.plain
        assert "\u2014" not in info.plain and "\u2013" not in info.plain, info.plain


def test_decrypt_3ds_is_last_so_auto_detect_prefers_compression():
    # `detect_format` takes the first match, and most .cia files are for compressing.
    assert FORMAT_CATALOG[-1].format == CompressionFormat.DEC_3DS
    assert detect_format(Path("game.cia")).format == CompressionFormat.Z3DS


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("game.cue", CompressionFormat.CHD),
        ("game.gdi", CompressionFormat.CHD),
        ("game.wbfs", CompressionFormat.RVZ),
        ("game.nds", CompressionFormat.NDS_TRIM),
        ("game.nsp", CompressionFormat.NSZ),
        ("game.sfc", CompressionFormat.SEVEN_ZIP),
        ("game.wud", CompressionFormat.WUA),
        ("game.zcci", CompressionFormat.Z3DS),
    ],
)
def test_detect_format_by_extension(name, expected):
    assert detect_format(Path(name)).format is expected


def test_detect_format_is_case_insensitive():
    assert detect_format(Path("GAME.CUE")).format is CompressionFormat.CHD


def test_unknown_extension_detects_nothing():
    assert detect_format(Path("notes.txt")) is None


def test_known_extensions_covers_the_catalogue():
    extensions = known_extensions()
    assert ".chd" in extensions and ".nsz" in extensions
    assert all(ext.startswith(".") for ext in extensions)


def test_add_files_filter_puts_archives_first_so_windows_does_not_hide_them():
    """Windows cuts a long list of extensions at the end."""
    from aynthor.core.formats import file_dialog_filter

    text = file_dialog_filter()
    first = text.split(";;")[0]
    assert first.startswith("Archives")
    assert "*.zip" in first and "*.7z" in first and "*.rar" in first
    assert len(first) < 80
    assert "All files (*)" in text
    for ext in known_extensions():
        assert f"*{ext}" in text


def test_known_extensions_include_rar_wrappers():
    assert ".rar" in known_extensions()


@pytest.mark.parametrize(
    ("source", "target", "expected"),
    [
        ("game.cue", CompressionFormat.CHD, "game.chd"),
        ("game.iso", CompressionFormat.RVZ, "game.rvz"),
        ("game.iso", CompressionFormat.CSO, "game.cso"),
        ("game.sfc", CompressionFormat.SEVEN_ZIP, "game.7z"),
        ("game.wud", CompressionFormat.WUA, "game.wua"),
        ("game.cci", CompressionFormat.Z3DS, "game.zcci"),
        ("game.3ds", CompressionFormat.Z3DS, "game.zcci"),
        ("game.cia", CompressionFormat.Z3DS, "game.zcia"),
        ("game.cxi", CompressionFormat.Z3DS, "game.zcxi"),
        ("game.3dsx", CompressionFormat.Z3DS, "game.z3dsx"),
        ("game.nsp", CompressionFormat.NSZ, "game.nsz"),
        ("game.xci", CompressionFormat.NSZ, "game.xcz"),
    ],
)
def test_compress_output_names(source, target, expected):
    assert suggest_output_path(Path(source), target).name == expected


@pytest.mark.parametrize(
    ("source", "target", "expected"),
    [
        ("game.chd", CompressionFormat.CHD, "game.cue"),
        ("game.rvz", CompressionFormat.RVZ, "game.iso"),
        ("game.cso", CompressionFormat.CSO, "game.iso"),
        ("game.zcci", CompressionFormat.Z3DS, "game.cci"),
        ("game.zcia", CompressionFormat.Z3DS, "game.cia"),
        ("game.nsz", CompressionFormat.NSZ, "game.nsp"),
        ("game.xcz", CompressionFormat.NSZ, "game.xci"),
    ],
)
def test_open_output_names(source, target, expected):
    result = suggest_output_path(Path(source), target, ConversionMode.DECOMPRESS)
    assert result.name == expected


def test_nds_trim_writes_over_its_input():
    source = Path("game.nds")
    assert suggest_output_path(source, CompressionFormat.NDS_TRIM) == source


@pytest.mark.parametrize(
    ("source", "expected"),
    [("game.cia", "game-decrypted.cia"),
     ("game.3ds", "game-decrypted.cci"),
     ("game.cci", "game-decrypted.cci")],
)
def test_decrypt_output_names(source, expected):
    """A .3ds and a .cci are both NCSD carts and both come back out as .cci."""
    assert suggest_output_path(Path(source), CompressionFormat.DEC_3DS).name == expected


def test_archive_open_targets_a_folder():
    result = suggest_output_path(Path("/roms/pack.7z"), CompressionFormat.SEVEN_ZIP,
                                 ConversionMode.DECOMPRESS)
    assert result.suffix == ""
    assert result.name == "pack"


def test_format_info_round_trip():
    for info in FORMAT_CATALOG:
        assert format_info(info.format) is info


def test_a_file_already_in_the_target_format_is_queued_as_an_expand():
    from aynthor.core.formats import natural_mode
    from aynthor.core.models import CompressionFormat, ConversionMode

    assert natural_mode(Path("Chrono Cross.chd"), CompressionFormat.CHD) \
        is ConversionMode.DECOMPRESS
    assert natural_mode(Path("Chrono Cross.cue"), CompressionFormat.CHD) \
        is ConversionMode.COMPRESS


@pytest.mark.parametrize("name, fmt", [
    ("game.rvz", CompressionFormat.RVZ),
    ("game.cso", CompressionFormat.CSO),
    ("game.zso", CompressionFormat.CSO),
    ("game.zcci", CompressionFormat.Z3DS),
    ("game.zcia", CompressionFormat.Z3DS),
    ("game.nsz", CompressionFormat.NSZ),
    ("game.xcz", CompressionFormat.NSZ),
])
def test_every_compressed_container_expands_on_the_way_in(name, fmt):
    from aynthor.core.formats import natural_mode
    from aynthor.core.models import ConversionMode

    assert natural_mode(Path(name), fmt) is ConversionMode.DECOMPRESS


@pytest.mark.parametrize("name, fmt", [
    # RetroArch and MAME read these as they are.
    ("Chrono Trigger.7z", CompressionFormat.SEVEN_ZIP),
    ("sf2.zip", CompressionFormat.SEVEN_ZIP),
    # The name doesn't say if it has been trimmed or decrypted.
    ("game.nds", CompressionFormat.NDS_TRIM),
    ("game.cci", CompressionFormat.DEC_3DS),
    # This can't be reversed.
    ("game.wua", CompressionFormat.WUA),
])
def test_the_formats_that_must_not_auto_expand_do_not(name, fmt):
    from aynthor.core.formats import natural_mode
    from aynthor.core.models import ConversionMode

    assert natural_mode(Path(name), fmt) is ConversionMode.COMPRESS


def test_reverse_on_only_names_extensions_the_format_already_claims():
    from aynthor.core.formats import FORMAT_CATALOG

    for info in FORMAT_CATALOG:
        assert set(info.reverse_on) <= set(info.extensions), info.label


def test_a_format_that_opens_files_has_a_word_for_it():
    from aynthor.core.formats import FORMAT_CATALOG, format_info

    for info in FORMAT_CATALOG:
        assert info.reverse or not info.reverse_on, info.label
    assert format_info(CompressionFormat.SEVEN_ZIP).reverse == "Unzip"
    assert format_info(CompressionFormat.CHD).reverse == "Decompress"


def test_only_a_finished_file_can_be_reversed():
    from aynthor.core.formats import can_reverse

    assert can_reverse(Path("Game.chd"), CompressionFormat.CHD)
    assert can_reverse(Path("Game.zip"), CompressionFormat.SEVEN_ZIP)
    assert not can_reverse(Path("Game.iso"), CompressionFormat.CHD)
    assert not can_reverse(Path("Game.sfc"), CompressionFormat.SEVEN_ZIP)
    assert not can_reverse(Path("Game.wua"), CompressionFormat.WUA)


def test_every_format_is_described():
    from aynthor.core.formats import format_info

    for fmt in CompressionFormat:
        assert format_info(fmt).plain


def test_the_arcade_preset_writes_a_zip_that_is_named_zip():
    """FBNeo and MAME only look for game.zip."""
    from aynthor.core.presets import PRESETS

    arcade = PRESETS.get("fbneo")
    assert arcade is not None
    assert arcade.options.get("archive_type") == "zip"

    out = suggest_output_path(Path("sf2.zip"), CompressionFormat.SEVEN_ZIP,
                              options=arcade.options)
    assert out.suffix == ".zip"


def test_seven_zip_keeps_7z_when_nothing_says_otherwise():
    assert suggest_output_path(
        Path("Super Mario World.sfc"), CompressionFormat.SEVEN_ZIP).suffix == ".7z"
    assert suggest_output_path(
        Path("Super Mario World.sfc"), CompressionFormat.SEVEN_ZIP,
        options={"archive_type": "7z"}).suffix == ".7z"


@pytest.mark.parametrize("cso_format, expected", [
    ("cso1", ".cso"),
    ("cso2", ".cso"),
    ("zso", ".zso"),
    ("dax", ".dax"),
])
def test_maxcso_names_the_container_it_was_asked_for(cso_format, expected):
    out = suggest_output_path(Path("game.iso"), CompressionFormat.CSO,
                              options={"cso_format": cso_format})
    assert out.suffix == expected
