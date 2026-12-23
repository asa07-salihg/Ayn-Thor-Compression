"""CHD, with MAME's chdman.

https://docs.mamedev.org/tools/chdman.html
"""

from __future__ import annotations

from aynthor.core.converters.base import BaseConverter, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob

# chdman has its own names for the CD codecs.
_CD_CODECS = {"zlib": "cdzl", "zstd": "cdzs", "lzma": "cdlz", "flac": "cdfl"}

# Images with tracks. Everything else is read as one data image.
_CD_EXTENSIONS = {".cue", ".gdi", ".bin", ".toc"}

# chdman's limit.
_MAX_CODECS = 4


class ChdmanConverter(BaseConverter):
    format = CompressionFormat.CHD
    tool = "chdman"

    def arguments(self, job: ConversionJob) -> list[str]:
        return self._extract(job) if is_decompress(job) else self._create(job)

    @staticmethod
    def _create(job: ConversionJob) -> list[str]:
        opts = job.options
        command = opts.get("chd_type", "auto")
        if command == "auto":
            is_cd = job.input_path.suffix.lower() in _CD_EXTENSIONS
            command = "createcd" if is_cd else "createdvd"
        args = [command, "-i", str(job.input_path), "-o", str(job.output_path)]

        codecs = opts.get("codecs", [])
        if command == "createcd":
            codecs = [_CD_CODECS[codec] for codec in codecs if codec in _CD_CODECS]
        else:
            codecs = [codec for codec in codecs if codec != "huff"]      # only for CDs
        if opts.get("no_compression"):
            codecs = ["none"]
        if codecs:
            args += ["-c", ",".join(codecs[:_MAX_CODECS])]
        if hunk := opts.get("hunk_size"):
            args += ["-hs", str(hunk)]
        if processors := opts.get("num_processors"):
            args += ["-np", str(processors)]
        return args

    @staticmethod
    def _extract(job: ConversionJob) -> list[str]:
        command = job.options.get("chd_type", "auto").replace("create", "extract")
        if command == "auto":
            # A DVD comes back as one .iso, a CD as cue and bin.
            is_dvd = job.output_path.suffix.lower() == ".iso"
            command = "extractdvd" if is_dvd else "extractcd"
        if command == "extractdvd" and job.output_path.suffix.lower() != ".iso":
            job.output_path = job.output_path.with_suffix(".iso")
        return [command, "-i", str(job.input_path), "-o", str(job.output_path)]
