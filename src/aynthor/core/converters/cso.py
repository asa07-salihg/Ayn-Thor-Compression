"""CSO, ZSO and DAX, with maxcso.

https://github.com/unknownbrackets/maxcso
"""

from __future__ import annotations

from aynthor.core.converters.base import BaseConverter, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob


class MaxcsoConverter(BaseConverter):
    format = CompressionFormat.CSO
    tool = "maxcso"

    def arguments(self, job: ConversionJob) -> list[str]:
        opts = job.options
        if is_decompress(job):
            args = ["--decompress"]
        else:
            args = [f"--format={opts.get('cso_format', 'cso1')}"]
            if opts.get("fast"):
                args.append("--fast")
            # maxcso tries every method given and keeps the smallest result.
            args += [f"--use-{method}" for method in opts.get("methods", [])]
            if block := opts.get("block_size"):
                args.append(f"--block={block}")
        if threads := opts.get("threads"):
            args.append(f"--threads={threads}")
        return [*args, str(job.input_path), "-o", str(job.output_path)]
