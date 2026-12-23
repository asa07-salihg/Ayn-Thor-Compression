"""Decrypt 3DS games, because encrypted data doesn't compress."""

from __future__ import annotations

from pathlib import Path

from aynthor.core.converters.base import BaseConverter, missing_tool
from aynthor.core.ctr import decrypt
from aynthor.core.models import CompressionFormat, ConversionJob
from aynthor.core.system import tools_dir

# The same container under two names.
_CART_EXTENSIONS = {".3ds", ".cci"}


class Decrypt3dsConverter(BaseConverter):
    format = CompressionFormat.DEC_3DS

    def run(self, _tool: Path, job: ConversionJob) -> tuple[bool, str]:
        missing = decrypt.missing_tools()
        if missing:
            return False, missing_tool(f"The 3DS Decryptor ({', '.join(missing)})", tools_dir())

        try:
            if job.input_path.suffix.lower() in _CART_EXTENSIONS:
                output = decrypt.decrypt_cart(job.input_path, job.output_path, self.emit)
            else:
                output = decrypt.decrypt_cia(
                    job.input_path,
                    job.output_path,
                    self.emit,
                    to_cci=bool(job.options.get("to_cci")),
                )
        except decrypt.DecryptError as exc:
            return False, str(exc)

        job.output_path = output
        return True, f"Decrypted as {output.name}."
