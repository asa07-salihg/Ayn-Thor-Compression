"""WUA for Cemu, with rom-converto. It can't be converted back.

https://github.com/DevYukine/rom-converto
"""

from __future__ import annotations

from pathlib import Path

from aynthor.core.converters.base import BaseConverter, ConvertError, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob


class WuaConverter(BaseConverter):
    format = CompressionFormat.WUA
    tool = "rom-converto"

    def arguments(self, job: ConversionJob) -> list[str]:
        if is_decompress(job):
            raise ConvertError("A WUA can't be converted back.")
        args = ["wup", "compress", "-o", str(job.output_path)]
        if level := job.options.get("level"):
            args += ["-l", str(level)]
        # Folder dumps have their key inside.
        if job.input_path.suffix.lower() in (".wud", ".wux"):
            args += self._disc_key(job)
        return [*args, str(job.input_path)]

    @staticmethod
    def _disc_key(job: ConversionJob) -> list[str]:
        if chosen := job.options.get("key_path"):
            if not Path(chosen).is_file():
                raise ConvertError(f"Disc key not found: {chosen}")
            return ["--key", str(chosen)]
        # rom-converto finds a key next to the disc itself.
        disc = job.input_path
        if not disc.with_suffix(".key").is_file() and not (disc.parent / "game.key").is_file():
            raise ConvertError(
                f"This disc image needs its key. Put {disc.stem}.key or game.key next to it, or "
                "choose one under Settings > WUA.")
        return []
