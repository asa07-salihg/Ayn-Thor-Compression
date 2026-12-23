"""RVZ, WIA and GCZ, with DolphinTool.

https://github.com/dolphin-emu/dolphin/tree/master/Source/Core/DolphinTool
"""

from __future__ import annotations

from aynthor.core.converters.base import BaseConverter, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob


class DolphinConverter(BaseConverter):
    format = CompressionFormat.RVZ
    tool = "DolphinTool"

    def arguments(self, job: ConversionJob) -> list[str]:
        opts = job.options
        target = "iso" if is_decompress(job) else opts.get("out_fmt", "rvz")
        args = ["convert", "-i", str(job.input_path), "-o", str(job.output_path), "-f", target]
        if opts.get("scrub"):
            args.append("-s")
        if target in ("rvz", "wia", "gcz") and (block := opts.get("block_size")):
            args += ["-b", str(block)]
        if target in ("rvz", "wia"):       # GCZ always uses deflate
            codec = opts.get("codec", "zstd")
            args += ["-c", codec]
            if codec != "none":
                args += ["-l", str(opts.get("level", 5))]
        return args
