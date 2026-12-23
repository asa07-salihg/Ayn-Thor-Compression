from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from aynthor.core.net import sha256_of
from aynthor.core.text import human_size, leads_outside, version_numbers


@pytest.mark.parametrize(("size", "text"), [
    (0, "-"), (1023, "1023 B"), (1536, "2 KB"), (6416917776, "6.0 GB"), (3 << 40, "3.0 TB")])
def test_human_size(size, text):
    assert human_size(size) == text


@pytest.mark.parametrize(("text", "numbers"), [
    ("1.0.0", (1, 0, 0)), ("v1.0.6.3", (1, 0, 6, 3)), ("26.02", (26, 2)),
    ("namDHC v2.0 build", (2, 0)), ("2.0.0-beta.1", (2, 0, 0)), ("nightly", (0,))])
def test_versions_compare_as_numbers(text, numbers):
    assert version_numbers(text) == numbers


@pytest.mark.parametrize("name", [
    "../evil.exe", "a/../../evil.exe", "/evil.exe", "C:/evil.exe", "..\\evil.exe", "\\evil.exe"])
def test_archive_names_that_lead_outside_the_folder(name):
    assert leads_outside(name)


@pytest.mark.parametrize("name", [
    "tool.exe", "x64/7za.exe", "Repo-1.2.3/bin/ctrtool.exe", "Game...iso", "Disc 1/Game.cue"])
def test_ordinary_archive_names(name):
    assert not leads_outside(name)


def test_sha256_of_a_file_larger_than_one_chunk(tmp_path: Path):
    payload = b"y" * (1024 * 1024 + 3)
    (tmp_path / "blob").write_bytes(payload)
    assert sha256_of(tmp_path / "blob") == hashlib.sha256(payload).hexdigest()
