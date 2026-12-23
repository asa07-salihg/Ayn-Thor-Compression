"""NSZ and XCZ, with nsz. It needs the user's own keys.

https://github.com/nicoboss/nsz
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from aynthor.core.converters.base import BaseConverter, failure, is_decompress
from aynthor.core.models import CompressionFormat, ConversionJob
from aynthor.core.nsz_runner import nsz_command, staged_keys
from aynthor.core.system import find_prod_keys, run_tool


class NszConverter(BaseConverter):
    format = CompressionFormat.NSZ

    def run(self, _tool: Path, job: ConversionJob) -> tuple[bool, str]:
        keys_setting = job.options.get("keys_path")
        keys_file = Path(keys_setting) if keys_setting else find_prod_keys()
        if not keys_file or not keys_file.is_file():
            return False, (
                "prod.keys not found. Put it next to the app or in .switch in your user "
                "folder, or choose it under Settings > NSZ.")

        command, workdir, extra_env = nsz_command()
        try:
            job.output_path.parent.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(
                prefix=".aynthor-nsz-", dir=job.output_path.parent))
        except OSError as exc:
            return False, f"Could not prepare the output folder: {exc}"

        try:
            args = (self._decompress_args(job, staging) if is_decompress(job)
                    else self._compress_args(job, staging))
            with staged_keys(keys_file, workdir):
                result = run_tool(
                    command[0], [*command[1:], *args],
                    cwd=workdir, env=extra_env, on_output=self.emit,
                )
            if result.returncode != 0:
                return failure(result)
            return self._collect(job, staging)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    @staticmethod
    def _collect(job: ConversionJob, staging: Path) -> tuple[bool, str]:
        """Move nsz's output to the path the job asked for.

        nsz only takes an output folder and picks the file name itself, so it writes into a
        private folder and the result is renamed.
        """
        produced = sorted(
            (path for path in staging.rglob("*") if path.is_file()),
            key=lambda path: path.stat().st_size,
            reverse=True,
        )
        if not produced:
            return False, "nsz finished without writing a file."
        wanted = job.output_path.suffix.lower()
        chosen = next(
            (path for path in produced if path.suffix.lower() == wanted), produced[0])
        try:
            if job.output_path.exists():
                job.output_path.unlink()
            os.replace(chosen, job.output_path)
        except OSError as exc:
            return False, f"Could not move the result into place: {exc}"
        return True, "Converted."

    @staticmethod
    def _decompress_args(job: ConversionJob, staging: Path) -> list[str]:
        args = ["-D"]
        if threads := job.options.get("threads", 0):
            args += ["-t", str(threads)]
        return [*args, "-o", str(staging), str(job.input_path)]

    @staticmethod
    def _compress_args(job: ConversionJob, staging: Path) -> list[str]:
        opts = job.options
        args = ["-C", "-l", str(opts.get("level", 18))]
        if opts.get("long"):
            args.append("-L")

        mode = opts.get("comp_mode", "auto")
        if mode == "block":
            # Block mode lets an emulator read the file without unpacking it.
            args.append("-B")
            if block_exponent := opts.get("bs_exp"):
                args += ["-s", str(block_exponent)]
        elif mode == "solid":
            args.append("-S")

        if threads := opts.get("threads", 0):
            args += ["-t", str(threads)]
        if parallel := opts.get("multi"):
            args += ["-m", str(parallel)]
        return [*args, "-o", str(staging), str(job.input_path)]
