"""Telling Switch base games, updates and DLC apart."""

from __future__ import annotations

from pathlib import Path

import pytest

from aynthor.core.switch import (
    ContentType,
    content_warnings,
    detect_content_type,
    is_switch_rom,
    normalize_game_name,
    sort_switch_files,
    summarize_group,
    title_family,
    titles_share_game,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        # The last three digits of the title id.
        ("Game [0100152000022000][v0].nsp", ContentType.BASE),
        ("Game [0100152000022800][v65536].nsp", ContentType.UPDATE),
        ("Game [0100152000022001][v0].nsp", ContentType.DLC),
        # Markers in the name.
        ("Game [UPD].nsp", ContentType.UPDATE),
        ("Game (update).nsp", ContentType.UPDATE),
        ("Game [DLC] Expansion.nsp", ContentType.DLC),
        ("Game [AOC].nsp", ContentType.DLC),
        ("Game v1.2.0.nsp", ContentType.UPDATE),
        ("Ys VIII Lacrimosa of DANA Elixir Set 1.nsp", ContentType.DLC),
        ("Game ARCUS Cover Set A.nsp", ContentType.DLC),
        ("Ys X Nordics 1.0.3.nsp", ContentType.UPDATE),
        # `_` counts as a letter in a regex, so \bdlc\b doesn't match here.
        ("v-ys_x_nordics_ys_x_advanced_pack_dlc.nsp", ContentType.DLC),
        ("v-ys_x_nordics_ys_x_costume_pack_dlc.nsp", ContentType.DLC),
        # No marker at all.
        ("Game.nsp", ContentType.BASE),
    ],
)
def test_detect_content_type(name, expected):
    assert detect_content_type(Path(name)) is expected


def test_markers_beat_the_title_id_only_when_the_id_is_absent():
    tagged = Path("Game [DLC] [0100152000022000][v0].nsp")
    assert detect_content_type(tagged) is ContentType.DLC


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Mario Kart 8 Deluxe [0100152000022000][v0].nsp", "Mario Kart 8 Deluxe"),
        ("Mario Kart 8 Deluxe [0100152000022800][v65536].nsp", "Mario Kart 8 Deluxe"),
        ("Mario_Kart_8_Deluxe.nsp", "Mario Kart 8 Deluxe"),
        ("Game [DLC] Pack 2.nsp", "Game"),
        ("Ys VIII Lacrimosa of DANA [01007F200B0C0000][v0].nsp",
         "Ys VIII Lacrimosa of DANA"),
        ("Ys VIII Lacrimosa of DANA Elixir Set 1 [01007F200B0C0001][v0].nsp",
         "Ys VIII Lacrimosa of DANA"),
        ("Ys VIII Lacrimosa of DANA Free Set 2 [01007F200B0C0002][v0].nsp",
         "Ys VIII Lacrimosa of DANA"),
        ("Ys VIII Lacrimosa of DANA Tempest Set 3 [01007F200B0C0003][v0].nsp",
         "Ys VIII Lacrimosa of DANA"),
        ("Ys X Nordics 1.0.3.nsp", "Ys X Nordics"),
        ("Ys X Nordics.xci", "Ys X Nordics"),
        # The title is repeated in the name of the DLC.
        ("The Legend of Heroes Trails of Cold Steel III Trails of Cold Steel III "
         "ARCUS Cover Set A.nsp",
         "The Legend of Heroes Trails of Cold Steel III"),
        ("The Legend of Heroes Trails of Cold Steel III.nsp",
         "The Legend of Heroes Trails of Cold Steel III"),
        ("v ys x nordics ys x advanced pack dlc.nsz", "ys x nordics"),
        ("v ys x nordics ys x costume pack dlc.nsz", "ys x nordics"),
        ("v ys x nordics ys x freebie set a dlc.nsz", "ys x nordics"),
        ("v-ys_x_nordics_ys_x_advanced_pack_dlc.nsp", "ys x nordics"),
        ("Ys X Nordics.nsp", "Ys X Nordics"),
        # Longer than the base game's title, but it starts with it.
        ("Ys IX Monstrum Nox Crimson King's Ecliptic Errant Costume.nsz",
         "Ys IX Monstrum Nox Crimson King's Ecliptic Errant"),
        ("Ys IX Monstrum Nox.nsp", "Ys IX Monstrum Nox"),
    ],
)
def test_normalize_game_name(name, expected):
    assert normalize_game_name(Path(name)) == expected


def test_costume_dlc_shares_the_base_title():
    dlc = normalize_game_name(Path(
        "Ys IX Monstrum Nox Crimson King's Ecliptic Errant Costume.nsz"))
    base = normalize_game_name(Path("Ys IX Monstrum Nox.nsp"))
    assert titles_share_game(dlc, base)


def test_any_name_starting_with_the_base_joins_it():
    base = "Ys X Nordics"
    assert titles_share_game(base, "Ys X Nordics ys x advanced pack dlc")
    assert titles_share_game(
        base, "Ys IX Monstrum Nox Crimson King's Ecliptic Errant Costume") is False
    assert titles_share_game(
        "Ys IX Monstrum Nox",
        "Ys IX Monstrum Nox Crimson King's Ecliptic Errant Costume",
    )


def test_normalize_never_returns_an_empty_name():
    assert normalize_game_name(Path("[DLC].nsp")) != ""


@pytest.mark.parametrize(
    ("name", "expected"),
    [("game.nsp", True), ("game.xci", True), ("game.nsz", True),
     ("game.xcz", True), ("game.iso", False)],
)
def test_is_switch_rom(name, expected):
    assert is_switch_rom(Path(name)) is expected


def test_sort_puts_base_first():
    files = [Path("G [0100000000000800][v1].nsp"),
             Path("G [0100000000000001][v0].nsp"),
             Path("G [0100000000000000][v0].nsp")]
    ordered = [detect_content_type(p) for p in sort_switch_files(files)]
    assert ordered == [ContentType.BASE, ContentType.UPDATE, ContentType.DLC]


def test_a_base_and_its_update_normalise_to_the_same_name():
    base = normalize_game_name(Path("Zelda TOTK [01007EF00011E000][v0].nsp"))
    update = normalize_game_name(Path("Zelda TOTK [01007EF00011E800][v65536].nsp"))
    assert base == update


def test_title_family_keeps_base_update_and_dlc_together():
    base = Path("Ys [01007F200B0C0000][v0].nsp")
    update = Path("Ys [01007F200B0C0800][v1].nsp")
    dlc = Path("Ys Elixir Set 1 [01007F200B0C0001][v0].nsp")
    other = Path("Other [0100AAAAAAAAA000][v0].nsp")
    assert title_family(base) == title_family(update) == title_family(dlc)
    assert title_family(base) != title_family(other)


@pytest.mark.parametrize(("base", "part"), [
    ("The Legend of Heroes Trails of Cold Steel III.nsp",
     "The Legend of Heroes Trails of Cold Steel III Update.nsp"),
    ("The Legend of Heroes Trails of Cold Steel III.nsp",
     "The Legend of Heroes Trails of Cold Steel III Trails of Cold Steel III "
     "ARCUS Cover Set A.nsp"),
    ("Ys X Nordics.nsp", "v ys x nordics ys x advanced pack dlc.nsz"),
    ("Ys X Nordics.nsp", "v ys x nordics ys x freebie set a dlc.nsz"),
])
def test_a_part_without_a_title_id_is_matched_by_name(base, part):
    assert titles_share_game(normalize_game_name(Path(base)), normalize_game_name(Path(part)))


def test_update_without_a_base_is_flagged():
    assert content_warnings([ContentType.UPDATE]) == ["Update without Base"]


def test_dlc_without_a_base_is_flagged():
    assert content_warnings([ContentType.DLC]) == ["DLC without Base"]


def test_a_complete_set_is_not_flagged():
    assert content_warnings([ContentType.BASE, ContentType.UPDATE, ContentType.DLC]) == []


def test_summarize_group_reads_as_a_sentence():
    summary = summarize_group([ContentType.BASE, ContentType.DLC, ContentType.DLC])
    assert summary == "Base + 2 DLC"


def test_a_title_id_beats_a_word_that_is_part_of_the_name():
    """"Pack" and "Pass" are normally words for DLC."""
    eight = Path("The Jackbox Party Pack 8 [0100C5000EEC6000][v0].nsp")
    nine = Path("The Jackbox Party Pack 9 [0100C5000EED0000][v0].nsp")
    assert detect_content_type(eight) is ContentType.BASE
    assert normalize_game_name(eight) == "The Jackbox Party Pack 8"
    assert normalize_game_name(nine) == "The Jackbox Party Pack 9"
    assert title_family(eight) != title_family(nine)

    passes = Path("Pokemon Sword Expansion Pass [0100ABF008968000][v0].nsp")
    assert detect_content_type(passes) is ContentType.BASE


def test_a_cartridge_whose_title_contains_pack_is_still_the_base():
    cart = Path("The Jackbox Party Pack 8.xci")
    assert detect_content_type(cart) is ContentType.BASE
    assert detect_content_type(Path("Game Update.xci")) is ContentType.UPDATE
    assert detect_content_type(
        Path("Game [DLC] [0100152000022000][v0].xci")) is ContentType.DLC


def test_a_bracketed_marker_still_beats_the_title_id():
    assert detect_content_type(
        Path("Game [DLC] [0100152000022000][v0].nsp")) is ContentType.DLC
    assert detect_content_type(
        Path("Game (update) [0100152000022000][v0].nsp")) is ContentType.UPDATE


def test_real_dlc_shares_a_family_with_its_base():
    """The id of a DLC is the base game's id plus 0x1000 and its number."""
    base = Path("Zelda TOTK [01007EF00011E000][v0].nsp")
    update = Path("Zelda TOTK [01007EF00011E800][v65536].nsp")
    dlc = Path("Zelda TOTK Master Works [01007EF00011F001][v0].nsp")
    other = Path("Metroid Dread [010093801237C000][v0].nsp")

    assert title_family(base) == title_family(update) == title_family(dlc)
    assert title_family(base) != title_family(other)
