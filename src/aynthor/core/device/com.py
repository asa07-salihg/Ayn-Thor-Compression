"""The part of COM that Windows Portable Devices needs, with ctypes.

A handheld on USB has no drive letter, so normal file functions can't reach it. Explorer
uses Windows Portable Devices for that, and that API is COM.

comtypes isn't used because it writes generated wrappers to disk and gets some of these
signatures wrong. The method lists are in vtable order, from Microsoft's win32metadata. The
tests have their own copy of them, since a wrong position would call the wrong function.
"""

from __future__ import annotations

import ctypes
import sys
import uuid
from collections.abc import Sequence
from ctypes import POINTER, byref, c_int32, c_ubyte, c_uint16, c_uint32, c_void_p
from dataclasses import dataclass
from typing import Any, Protocol

IS_WINDOWS = sys.platform == "win32"

# Only differs on 32-bit Windows. On Linux it lets the tests use fake objects.
FUNCTYPE = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE) if IS_WINDOWS else ctypes.CFUNCTYPE
HRESULT = c_int32

S_OK = 0
S_FALSE = 1
E_FAIL = -2147467259               # 0x80004005
RPC_E_CHANGED_MODE = -2147417850   # 0x80010106
CLSCTX_INPROC_SERVER = 0x1
COINIT_MULTITHREADED = 0x0
COINIT_APARTMENTTHREADED = 0x2


class ComError(OSError):
    """A COM call failed."""

    def __init__(self, hresult: int, where: str) -> None:
        self.hresult = hresult & 0xFFFFFFFF
        super().__init__(f"{where} failed (0x{self.hresult:08X})")


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", c_uint32),
        ("Data2", c_uint16),
        ("Data3", c_uint16),
        ("Data4", c_ubyte * 8),
    ]

    @classmethod
    def of(cls, text: str) -> GUID:
        value = cls()
        ctypes.memmove(byref(value), uuid.UUID(text).bytes_le, 16)
        return value

    def __str__(self) -> str:
        return "{" + str(uuid.UUID(bytes_le=ctypes.string_at(byref(self), 16))) + "}"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, GUID) and str(self) == str(other)

    def __hash__(self) -> int:
        return hash(str(self))


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", c_uint32)]

    @classmethod
    def of(cls, fmtid: str, pid: int) -> PROPERTYKEY:
        return cls(GUID.of(fmtid), pid)

    def same(self, other: PROPERTYKEY) -> bool:
        return self.pid == other.pid and self.fmtid == other.fmtid


class PROPVARIANT(ctypes.Structure):
    """Only what a string needs. The full union is 16 bytes on x64."""

    _fields_ = [
        ("vt", c_uint16),
        ("reserved1", c_uint16),
        ("reserved2", c_uint16),
        ("reserved3", c_uint16),
        ("pointer", c_void_p),
        ("padding", c_void_p),
    ]


VT_LPWSTR = 31


@dataclass(frozen=True)
class Interface:
    """A COM interface. `methods` starts after the three from IUnknown."""

    name: str
    iid: str
    methods: tuple[str, ...]
    base: Interface | None = None

    def table(self) -> tuple[str, ...]:
        inherited = self.base.table() if self.base else ("QueryInterface", "AddRef", "Release")
        return inherited + self.methods

    def index(self, method: str) -> int:
        return self.table().index(method)


IUnknown = Interface("IUnknown", "{00000000-0000-0000-C000-000000000046}", ())
ISequentialStream = Interface(
    "ISequentialStream", "{0C733A30-2A1C-11CE-ADE5-00AA0044773D}", ("Read", "Write"))
IStream = Interface(
    "IStream", "{0000000C-0000-0000-C000-000000000046}",
    ("Seek", "SetSize", "CopyTo", "Commit", "Revert", "LockRegion", "UnlockRegion",
     "Stat", "Clone"),
    base=ISequentialStream)


class Runtime(Protocol):
    """Creates objects and frees memory. The tests pass a fake one."""

    def create(self, clsid: str, iid: str) -> int: ...
    def free(self, address: int) -> None: ...


_PROTOTYPES: dict[tuple[Any, ...], Any] = {}


def _prototype(argtypes: Sequence[Any]) -> Any:
    key = tuple(argtypes)
    found = _PROTOTYPES.get(key)
    if found is None:
        found = FUNCTYPE(HRESULT, c_void_p, *argtypes)
        _PROTOTYPES[key] = found
    return found


class Com:
    """One reference to a COM object, released at the end of the `with` block."""

    def __init__(self, address: int, interface: Interface, runtime: Runtime) -> None:
        if not address:
            raise ComError(E_FAIL, f"{interface.name} (null pointer)")
        self.address = address
        self.interface = interface
        self.runtime = runtime

    def __enter__(self) -> Com:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.release()

    def call(self, method: str, argtypes: Sequence[Any], *args: Any) -> int:
        """Call a method by name. Raises ComError if it fails."""
        hr = self.raw(method, argtypes, *args)
        if hr < 0:
            raise ComError(hr, f"{self.interface.name}.{method}")
        return hr

    def raw(self, method: str, argtypes: Sequence[Any], *args: Any) -> int:
        if not self.address:
            raise ComError(E_FAIL, f"{self.interface.name}.{method} after release")
        table = ctypes.cast(self.address, POINTER(POINTER(c_void_p)))[0]
        function = _prototype(argtypes)(table[self.interface.index(method)])
        return int(function(self.address, *args))

    def get(self, method: str, interface: Interface, argtypes: Sequence[Any] = (),
            *args: Any) -> Com:
        """Call a method that returns an interface in its last argument."""
        out = c_void_p()
        self.call(method, (*argtypes, c_void_p), *args, byref(out))
        return Com(out.value or 0, interface, self.runtime)

    def cast(self, interface: Interface) -> Com:
        """QueryInterface. The result has to be released too."""
        out = c_void_p()
        iid = GUID.of(interface.iid)
        self.call("QueryInterface", (c_void_p, c_void_p), byref(iid), byref(out))
        return Com(out.value or 0, interface, self.runtime)

    def release(self) -> None:
        if self.address:
            address, self.address = self.address, 0
            table = ctypes.cast(address, POINTER(POINTER(c_void_p)))[0]
            FUNCTYPE(c_uint32, c_void_p)(table[2])(address)

    def take_string(self, address: int | None) -> str:
        """Read a string that COM allocated, and free it."""
        if not address:
            return ""
        try:
            return ctypes.wstring_at(address)
        finally:
            self.runtime.free(address)


def create(runtime: Runtime, clsid: str, interface: Interface) -> Com:
    return Com(runtime.create(clsid, interface.iid), interface, runtime)


class Ole32:
    """COM on Windows. Raises OSError anywhere else."""

    def __init__(self) -> None:
        if not IS_WINDOWS:
            raise OSError("This needs Windows.")
        ole32 = ctypes.WinDLL("ole32")  # type: ignore[attr-defined,unused-ignore]
        self._create_instance = ole32.CoCreateInstance
        self._create_instance.argtypes = [c_void_p, c_void_p, c_uint32, c_void_p, c_void_p]
        self._create_instance.restype = HRESULT
        self._free = ole32.CoTaskMemFree
        self._free.argtypes = [c_void_p]
        self._free.restype = None
        self._initialize = ole32.CoInitializeEx
        self._initialize.argtypes = [c_void_p, c_uint32]
        self._initialize.restype = HRESULT
        self._uninitialize = ole32.CoUninitialize
        self._uninitialize.argtypes = []
        self._uninitialize.restype = None
        self._initialized = False

    def initialize(self, model: int = COINIT_MULTITHREADED) -> None:
        """Start COM on this thread. It's fine if Qt already did."""
        hr = self._initialize(None, model)
        if hr in (S_OK, S_FALSE):
            self._initialized = True
        elif hr != RPC_E_CHANGED_MODE:
            raise ComError(hr, "CoInitializeEx")

    def uninitialize(self) -> None:
        if self._initialized:
            self._initialized = False
            self._uninitialize()

    def create(self, clsid: str, iid: str) -> int:
        out = c_void_p()
        hr = self._create_instance(
            byref(GUID.of(clsid)), None, CLSCTX_INPROC_SERVER, byref(GUID.of(iid)), byref(out))
        if hr < 0:
            raise ComError(hr, f"CoCreateInstance {clsid}")
        return out.value or 0

    def free(self, address: int) -> None:
        self._free(address)
