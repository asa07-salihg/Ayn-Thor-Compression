"""Which converter handles which format."""

from __future__ import annotations

from aynthor.core.converters.archive import SevenZipConverter
from aynthor.core.converters.base import BaseConverter
from aynthor.core.converters.chd import ChdmanConverter
from aynthor.core.converters.cso import MaxcsoConverter
from aynthor.core.converters.decrypt3ds import Decrypt3dsConverter
from aynthor.core.converters.nds import NdsTrimConverter
from aynthor.core.converters.nsz import NszConverter
from aynthor.core.converters.rvz import DolphinConverter
from aynthor.core.converters.wua import WuaConverter
from aynthor.core.converters.z3ds import Z3dsConverter
from aynthor.core.models import CompressionFormat

_CONVERTERS: dict[CompressionFormat, BaseConverter] = {
    converter.format: converter for converter in (
        ChdmanConverter(), DolphinConverter(), MaxcsoConverter(), Z3dsConverter(),
        NdsTrimConverter(), NszConverter(), SevenZipConverter(), WuaConverter(),
        Decrypt3dsConverter())
}


def get_converter(fmt: CompressionFormat) -> BaseConverter:
    return _CONVERTERS[fmt]
