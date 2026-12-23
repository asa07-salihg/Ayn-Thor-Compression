"""Tell from the header whether a 3DS ROM is encrypted.

This reads .cci, .3ds and .cxi. For a .cia the answer is unknown.

https://www.3dbrew.org/wiki/NCCH#NCCH_Header https://www.3dbrew.org/wiki/NCSD
"""

from __future__ import annotations

import struct
from pathlib import Path

NCSD_MAGIC = b"NCSD"
NCCH_MAGIC = b"NCCH"

_MEDIA_UNIT = 0x200
_READ_LEN = 0x200
_PARTITION_TABLE = 0x120

# Offsets from the start of the NCCH header, which begins with a signature.
_MAGIC_OFFSET = 0x100
_FLAGS_OFFSET = 0x188

# Bit in flags[7].
_NO_CRYPTO = 0x04
_FIXED_KEY = 0x01
_SEED_CRYPTO = 0x20


class NcchInfo:
    __slots__ = ("container", "encrypted", "fixed_key", "seed_crypto")

    def __init__(
        self,
        encrypted: bool | None,
        seed_crypto: bool = False,
        fixed_key: bool = False,
        container: str = "",
    ) -> None:
        self.encrypted = encrypted
        self.seed_crypto = seed_crypto
        self.fixed_key = fixed_key
        self.container = container

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"NcchInfo(encrypted={self.encrypted}, seed_crypto={self.seed_crypto}, "
            f"fixed_key={self.fixed_key}, container={self.container!r})"
        )


UNKNOWN = NcchInfo(None)


def read_info(path: Path) -> NcchInfo:
    """`encrypted` is None when the file can't be read as NCCH."""
    try:
        with path.open("rb") as handle:
            head = handle.read(_READ_LEN)
            if len(head) < _READ_LEN:
                return UNKNOWN

            magic = head[_MAGIC_OFFSET:_MAGIC_OFFSET + 4]
            if magic == NCCH_MAGIC:
                return _from_ncch(head, "NCCH")
            if magic != NCSD_MAGIC:
                return UNKNOWN

            # An NCSD holds several NCCH partitions. The first is the game.
            offset, length = struct.unpack_from("<II", head, _PARTITION_TABLE)
            if not offset or not length:
                return UNKNOWN
            handle.seek(offset * _MEDIA_UNIT)
            partition = handle.read(_READ_LEN)
            if len(partition) < _READ_LEN:
                return UNKNOWN
            if partition[_MAGIC_OFFSET:_MAGIC_OFFSET + 4] != NCCH_MAGIC:
                return UNKNOWN
            return _from_ncch(partition, "NCSD")
    except OSError:
        return UNKNOWN


def _from_ncch(header: bytes, container: str) -> NcchInfo:
    flags = header[_FLAGS_OFFSET:_FLAGS_OFFSET + 8]
    if len(flags) < 8:
        return UNKNOWN
    bits = flags[7]
    return NcchInfo(
        encrypted=not bool(bits & _NO_CRYPTO),
        seed_crypto=bool(bits & _SEED_CRYPTO),
        fixed_key=bool(bits & _FIXED_KEY),
        container=container,
    )


def is_encrypted(path: Path) -> bool | None:
    """True, False, or None if it isn't known."""
    return read_info(path).encrypted
