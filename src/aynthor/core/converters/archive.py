"""7z and ZIP, with 7-Zip.

RetroArch opens a 7z directly. FBNeo and MAME need a real zip.
"""

from __future__ import annotations

from aynthor.core.converters.base import BaseConverter, ConvertError, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob


class SevenZipConverter(BaseConverter):
    format = CompressionFormat.SEVEN_ZIP
    tool = "7za"
    tool_name = "7-Zip (7za)"

    def arguments(self, job: ConversionJob) -> list[str]:
        opts = job.options
        if is_decompress(job):
            return ["x", str(job.input_path), f"-o{job.output_path}", "-y"]

        kind = opts.get("archive_type", "7z")
        args = ["a", f"-t{kind}", f"-mx={opts.get('level', 9)}"]
        if kind == "7z":
            # ZIP doesn't support LZMA2.
            if method := opts.get("method"):
                args.append(f"-m0={method}")
            args.append(f"-ms={'on' if opts.get('solid', True) else 'off'}")
        args.append(f"-mmt={opts.get('threads') or 'on'}")
        # `7za a` adds to an existing archive, so the old one has to go first.
        try:
            job.output_path.unlink(missing_ok=True)
        except OSError as exc:
            raise ConvertError(f"Could not replace {job.output_path.name}: {exc}") from exc
        return [*args, str(job.output_path), str(job.input_path)]
