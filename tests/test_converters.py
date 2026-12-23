"""Command lines, and converters that choose their own output name."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from aynthor.core.models import CompressionFormat, ConversionJob


def _nsz_job(src: Path, dst: Path) -> ConversionJob:
    return ConversionJob(
        input_path=src,
        output_path=dst,
        format=CompressionFormat.NSZ,
        options={"level": 18},
    )


def test_nsz_output_lands_on_the_path_the_queue_promised(tmp_path: Path, monkeypatch):
    """nsz takes a folder and names the file after the input."""
    from aynthor.core.converters import nsz as nsz_module

    keys = tmp_path / "prod.keys"
    keys.write_text("key = value\n")
    source = tmp_path / "Ys X Nordics [0100BAC01E57E800][v0].nsp"
    source.write_bytes(b"\0" * 64)
    folder = tmp_path / "switch" / "Ys X Nordics.nsz"
    folder.mkdir(parents=True)
    wanted = folder / "Ys X Nordics.nsz"

    def fake_run(_command, args, **_kwargs):
        out_dir = Path(args[args.index("-o") + 1])
        (out_dir / f"{source.stem}.nsz").write_bytes(b"compressed")
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(nsz_module, "run_tool", fake_run)
    monkeypatch.setattr(
        nsz_module, "nsz_command", lambda: (["nsz"], tmp_path, None))

    job = _nsz_job(source, wanted)
    job.options["keys_path"] = str(keys)
    ok, message = nsz_module.NszConverter().convert(job)

    assert ok, message
    assert wanted.read_bytes() == b"compressed"
    assert not list(folder.glob("*.aynthor-nsz-*"))


def test_nsz_does_not_write_over_the_file_the_policy_stepped_around(
    tmp_path: Path, monkeypatch,
):
    """The output is `Game_1.nsz` because there's already a `Game.nsz`."""
    from aynthor.core.converters import nsz as nsz_module

    keys = tmp_path / "prod.keys"
    keys.write_text("key = value\n")
    source = tmp_path / "Game.nsp"
    source.write_bytes(b"\0" * 64)
    existing = tmp_path / "out" / "Game.nsz"
    existing.parent.mkdir()
    existing.write_bytes(b"do not touch")

    def fake_run(_command, args, **_kwargs):
        out_dir = Path(args[args.index("-o") + 1])
        (out_dir / "Game.nsz").write_bytes(b"new")
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(nsz_module, "run_tool", fake_run)
    monkeypatch.setattr(
        nsz_module, "nsz_command", lambda: (["nsz"], tmp_path, None))

    job = _nsz_job(source, existing.with_name("Game_1.nsz"))
    job.options["keys_path"] = str(keys)
    ok, message = nsz_module.NszConverter().convert(job)

    assert ok, message
    assert existing.read_bytes() == b"do not touch"
    assert (tmp_path / "out" / "Game_1.nsz").read_bytes() == b"new"


C, D = {"mode": "compress"}, {"mode": "decompress"}


@pytest.mark.parametrize(("fmt", "source", "output", "options", "expected"), [
    ("chd", "Game.cue", "Game.chd", {**C, "codecs": ["zlib", "flac"]},
     "createcd -i {in} -o {out} -c cdzl,cdfl"),
    ("chd", "Game.iso", "Game.chd",
     {**C, "chd_type": "createdvd", "codecs": ["zlib", "huff"], "hunk_size": 2048},
     "createdvd -i {in} -o {out} -c zlib -hs 2048"),
    ("chd", "Game.chd", "Game.cue", D, "extractcd -i {in} -o {out}"),
    ("chd", "Game.chd", "Game.iso", {**D, "chd_type": "createdvd"},
     "extractdvd -i {in} -o {out}"),
    ("rvz", "Game.iso", "Game.rvz", {**C, "codec": "zstd", "level": 5, "block_size": 131072},
     "convert -i {in} -o {out} -f rvz -b 131072 -c zstd -l 5"),
    ("rvz", "Game.rvz", "Game.iso", D, "convert -i {in} -o {out} -f iso"),
    ("rvz", "Game.iso", "Game.gcz", {**C, "out_fmt": "gcz", "block_size": 32768},
     "convert -i {in} -o {out} -f gcz -b 32768"),
    ("cso", "Game.iso", "Game.cso", {**C, "methods": ["zlib"], "threads": 2},
     "--format=cso1 --use-zlib --threads=2 {in} -o {out}"),
    ("cso", "Game.cso", "Game.iso", D, "--decompress {in} -o {out}"),
    ("7z", "Game.sfc", "Game.7z", {**C, "method": "LZMA2"},
     "a -t7z -mx=9 -m0=LZMA2 -ms=on -mmt=on {out} {in}"),
    ("7z", "Game.neo", "Game.zip", {**C, "archive_type": "zip", "method": "LZMA2"},
     "a -tzip -mx=9 -mmt=on {out} {in}"),
    ("7z", "Game.7z", "Dr. Mario", D, "x {in} -o{out} -y"),
    ("wua", "Game.wua", "Out.wua", {**C, "level": 6}, "wup compress -o {out} -l 6 {in}"),
    ("nds_trim", "Game.nds", "Out.nds", C, "-i {out}"),
])
def test_each_tool_gets_the_right_arguments(
        tmp_path, monkeypatch, fmt, source, output, options, expected):
    from aynthor.core.converters import base
    from aynthor.core.converters.registry import get_converter

    calls: list[list[str]] = []
    monkeypatch.setattr(base, "tool_path", lambda _name: Path(__file__))
    monkeypatch.setattr(base, "run_tool", lambda _tool, args, **_kwargs: (
        calls.append(args), subprocess.CompletedProcess([], 0, "", ""))[1])
    job = ConversionJob(input_path=tmp_path / source, output_path=tmp_path / output,
                        format=CompressionFormat(fmt), options=dict(options))
    job.input_path.write_bytes(b"\0" * 64)

    ok, message = get_converter(job.format).convert(job)

    assert ok, message
    names = {str(job.input_path): "{in}", str(job.output_path): "{out}",
             f"-o{job.output_path}": "-o{out}"}
    assert " ".join(names.get(arg, arg) for arg in calls[0]) == expected


@pytest.mark.skipif(shutil.which("7za") is None, reason="needs a real 7-Zip")
def test_archiving_over_an_existing_archive_replaces_it(tmp_path: Path, monkeypatch):
    """7-Zip's `a` command adds to an archive that already exists."""
    from aynthor.core.converters import archive as archive_module
    from aynthor.core.converters import base

    monkeypatch.setattr(
        base, "tool_path", lambda _name: Path(shutil.which("7za")))

    first = tmp_path / "Game.sfc"
    first.write_bytes(b"a" * 512)
    second = tmp_path / "Other.sfc"
    second.write_bytes(b"b" * 512)
    output = tmp_path / "Game.7z"

    converter = archive_module.SevenZipConverter()
    for source in (first, second):
        ok, message = converter.convert(ConversionJob(
            input_path=source, output_path=output,
            format=CompressionFormat.SEVEN_ZIP,
            options={"archive_type": "7z", "level": 1},
        ))
        assert ok, message

    listing = subprocess.run(
        [shutil.which("7za"), "l", "-slt", str(output)],
        capture_output=True, text=True, check=True).stdout
    assert "Game.sfc" not in listing
    assert "Other.sfc" in listing
