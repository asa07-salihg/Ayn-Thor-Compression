"""ZCCI and ZCIA for Azahar.

rom-converto is used when it's installed. Without it, z3ds_compressor compresses and
`core.ctr.z3ds` opens files. z3ds_compressor also accepts encrypted ROMs, which come out no
smaller, so that is checked first.

https://github.com/DevYukine/rom-converto https://github.com/energeticokay/z3ds_compress
"""

from __future__ import annotations

from pathlib import Path

from aynthor.core.converters.base import (
    BaseConverter,
    failure,
    is_decompress,
    missing_tool,
    size_progress,
)
from aynthor.core.ctr import ncch
from aynthor.core.ctr import z3ds as container
from aynthor.core.models import CompressionFormat, ConversionJob
from aynthor.core.system import run_tool, tool_path


def _compress_hint(tool_output: str) -> str:
    """What to do about rom-converto's two "cannot compress" errors, or ""."""
    lowered = (tool_output or "").lower()
    if "appears to be encrypted" in lowered:
        return "This game is still encrypted. Decrypt it with Decrypt 3DS first."
    if "whether the input rom is encrypted" in lowered:
        return "The game's header can't be read. Try Decrypt 3DS, or dump the game again."
    return ""


def _encryption_note(path) -> str:
    """A note for a file that is still encrypted after opening, or ""."""
    if ncch.is_encrypted(path):
        return " It's still encrypted, so decrypt it before compressing it again."
    return ""


class Z3dsConverter(BaseConverter):
    format = CompressionFormat.Z3DS

    def run(self, _tool: Path, job: ConversionJob) -> tuple[bool, str]:
        return self._open(job) if is_decompress(job) else self._compress(job)

    def _compress(self, job: ConversionJob) -> tuple[bool, str]:
        if container.is_z3ds_file(job.input_path):
            return False, "This is already a Z3DS file. It can only be opened."

        if not job.options.get("allow_encrypted") and ncch.is_encrypted(job.input_path):
            return False, (
                "This game is still encrypted and won't get smaller. Decrypt it with "
                "Decrypt 3DS first, or allow encrypted games under Settings > ZCCI.")

        converto = tool_path("rom-converto")
        if converto.is_file():
            return self._compress_with_converto(converto, job)

        fallback = tool_path("z3ds_compressor")
        if not fallback.is_file():
            return False, missing_tool(
                "rom-converto or z3ds_compressor", fallback.parent)

        args = [str(job.input_path), str(job.output_path)]
        if frame_size := job.options.get("frame_size", 0):
            args += ["--frame-size", str(frame_size)]
        return self.call(fallback, args)

    def _compress_with_converto(self, converto, job: ConversionJob) -> tuple[bool, str]:
        args = ["--no-update-check", "ctr", "compress",
                str(job.input_path), str(job.output_path), "--force"]
        if level := job.options.get("level", 0):
            args += ["--level", str(level)]
        if job.options.get("allow_encrypted"):
            args.append("--allow-encrypted")

        ok, message = self.call(converto, args)
        hint = "" if ok else _compress_hint(message)
        return ok, f"{hint}\n{message}" if hint else message

    def _open(self, job: ConversionJob) -> tuple[bool, str]:
        try:
            header = container.read_header(job.input_path)
        except container.Z3dsError as exc:
            return False, str(exc)

        output = job.output_path
        if job.input_path.suffix.lower() not in container.CONTAINER_EXTENSIONS:
            # A .z3ds only names its content in the header.
            output = output.with_suffix(container.original_extension(job.input_path, header))
        job.output_path = output

        converto = tool_path("rom-converto")
        if converto.is_file():
            args = ["--no-update-check", "ctr", "decompress",
                    str(job.input_path), str(output), "--force"]
            with size_progress(output, header.uncompressed_size, self.on_progress):
                result = run_tool(converto, args, on_output=self.emit)
            if result.returncode != 0:
                return failure(result)
            if self.on_progress:
                self.on_progress(100)
            return True, f"Opened as {output.name}.{_encryption_note(output)}"

        try:
            written = container.decompress(job.input_path, output, self.emit)
        except container.Z3dsError as exc:
            return False, str(exc)
        return True, f"Opened as {written.name}.{_encryption_note(written)}"
