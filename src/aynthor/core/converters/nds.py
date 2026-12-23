"""Cut the unused end off a DS cart, with ndstrim.

melonDS can't read archives, so this is the only way to make a DS game smaller.

https://github.com/Nemris/ndstrim
"""

from __future__ import annotations

import shutil
from pathlib import Path

from aynthor.core.converters.base import BaseConverter
from aynthor.core.models import CompressionFormat, ConversionJob


class NdsTrimConverter(BaseConverter):
    format = CompressionFormat.NDS_TRIM
    tool = "ndstrim"

    def run(self, tool: Path, job: ConversionJob) -> tuple[bool, str]:
        target = job.output_path
        if target.resolve() != job.input_path.resolve():
            # ndstrim edits the file in place, so trim a copy.
            try:
                shutil.copy2(job.input_path, target)
            except OSError as exc:
                return False, f"Could not copy the game before trimming it: {exc}"
        return self.call(tool, ["-i", str(target)], "Trimmed.")
