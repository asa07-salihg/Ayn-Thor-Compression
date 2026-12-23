"""The Windows folder window, set up so a handheld on USB can be chosen.

Qt's own folder dialog only shows drives. A handheld is listed under This PC but has no
drive letter, so for that the Windows dialog has to be called directly.
"""

from __future__ import annotations

import ctypes
from collections.abc import Callable
from ctypes import POINTER, byref, c_uint32, c_void_p, c_wchar_p
from dataclasses import dataclass
from typing import Any

from aynthor.core.device.com import (
    COINIT_APARTMENTTHREADED,
    FUNCTYPE,
    GUID,
    HRESULT,
    Com,
    ComError,
    Interface,
    IUnknown,
    Ole32,
    Runtime,
    create,
)

FOS_NOCHANGEDIR = 0x00000008
FOS_PICKFOLDERS = 0x00000020
FOS_FORCEFILESYSTEM = 0x00000040
FOS_PATHMUSTEXIST = 0x00000800
FOS_FILEMUSTEXIST = 0x00001000

_SIGDN_NORMALDISPLAY = 0
_SIGDN_PARSING = 0x80028000
_SIGDN_FILESYSPATH = 0x80058000
_CANCELLED = 0x800704C7
_E_NOINTERFACE = -2147467262      # 0x80004002
_THIS_PC = "20D04FE0-3AEA-1069-A2D8-08002B30309D"

CLSID_FileOpenDialog = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"

# Only up to the last method used here.
IFileOpenDialog = Interface("IFileOpenDialog", "{D57C7288-D4AD-4768-BE02-9D969532D960}", (
    "Show", "SetFileTypes", "SetFileTypeIndex", "GetFileTypeIndex", "Advise", "Unadvise",
    "SetOptions", "GetOptions", "SetDefaultFolder", "SetFolder", "GetFolder",
    "GetCurrentSelection", "SetFileName", "GetFileName", "SetTitle", "SetOkButtonLabel",
    "SetFileNameLabel", "GetResult"))
IFileDialogEvents = Interface("IFileDialogEvents", "{973510DB-7D7F-452B-8975-74A85828D354}", (
    "OnFileOk", "OnFolderChanging", "OnFolderChange", "OnSelectionChange", "OnShareViolation",
    "OnTypeChange", "OnOverwrite"))
IShellItem = Interface("IShellItem", "{43826D1E-E718-42EE-BC55-A1E261C37BFE}", (
    "BindToHandler", "GetParent", "GetDisplayName", "GetAttributes", "Compare"))


@dataclass(frozen=True)
class PickedFolder:
    """A folder on this PC, or the names that lead to one on a device.

    For a device `path` is empty and `names` is something like ("AYN Thor", "disk", "ROMs").
    """

    path: str = ""
    names: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.path or self.names)


def folder_options(current: int) -> int:
    """Dialog options that allow a folder without a drive letter.

    FORCEFILESYSTEM hides the handheld and PATHMUSTEXIST refuses its folders. FILEMUSTEXIST
    makes the dialog look for ROMs/ROMs when ROMs is already open.
    """
    wanted = current | FOS_PICKFOLDERS | FOS_NOCHANGEDIR
    return wanted & ~(FOS_FORCEFILESYSTEM | FOS_FILEMUSTEXIST | FOS_PATHMUSTEXIST)


def win_pick_folder(hwnd: int, title: str) -> PickedFolder | None:
    """Show the dialog. None means it was cancelled.

    Raises OSError if Windows can't show it.
    """
    runtime = Ole32()
    runtime.initialize(COINIT_APARTMENTTHREADED)
    try:
        return pick(runtime, hwnd, title, _this_pc(runtime))
    finally:
        runtime.uninitialize()


def pick(runtime: Runtime, hwnd: int, title: str, start: Com | None) -> PickedFolder | None:
    with create(runtime, CLSID_FileOpenDialog, IFileOpenDialog) as dialog:
        options = c_uint32()
        dialog.call("GetOptions", (c_void_p,), byref(options))
        dialog.call("SetOptions", (c_uint32,), folder_options(options.value))
        dialog.raw("SetTitle", (c_wchar_p,), title)
        if start is not None:
            with start:
                dialog.raw("SetFolder", (c_void_p,), start.address)

        events = _Events(runtime)
        cookie = c_uint32()
        listening = dialog.raw("Advise", (c_void_p, c_void_p), events.address, byref(cookie)) >= 0
        try:
            shown = dialog.raw("Show", (c_void_p,), hwnd)
        finally:
            if listening:
                dialog.raw("Unadvise", (c_uint32,), cookie.value)
        if shown & 0xFFFFFFFF == _CANCELLED:
            return None
        if shown != 0:
            raise ComError(shown, "IFileOpenDialog.Show")

        with dialog.get("GetResult", IShellItem) as item:
            path = _display_name(item, _SIGDN_FILESYSPATH)
            return PickedFolder(path=path) if path else PickedFolder(names=_names(item))


def _this_pc(runtime: Runtime) -> Com | None:
    shell32 = ctypes.WinDLL("shell32")  # type: ignore[attr-defined,unused-ignore]
    parse = shell32.SHCreateItemFromParsingName
    parse.argtypes = [c_wchar_p, c_void_p, c_void_p, c_void_p]
    parse.restype = HRESULT
    out = c_void_p()
    iid = GUID.of(IShellItem.iid)
    if parse(f"::{{{_THIS_PC}}}", None, byref(iid), byref(out)) < 0 or not out.value:
        return None
    return Com(out.value, IShellItem, runtime)


def _display_name(item: Com, kind: int) -> str:
    out = c_void_p()
    if item.raw("GetDisplayName", (c_uint32, c_void_p), kind, byref(out)) != 0:
        return ""
    return item.take_string(out.value)


def _item(owner: Com, method: str) -> Com | None:
    try:
        return owner.get(method, IShellItem)
    except ComError:
        return None


def _names(item: Com) -> tuple[str, ...]:
    """Names from the device down to `item`, without This PC."""
    names: list[str] = []
    parents: list[Com] = []
    current: Com | None = item
    while current is not None and len(names) < 16:
        # A device's own parsing name starts with This PC as well, so look at the end.
        if _display_name(current, _SIGDN_PARSING).upper().endswith(_THIS_PC + "}"):
            break
        name = _display_name(current, _SIGDN_NORMALDISPLAY)
        if name:
            names.append(name)
        current = _item(current, "GetParent")
        if current is not None:
            parents.append(current)
    for parent in parents:
        parent.release()
    return tuple(reversed(names))


class _Object(ctypes.Structure):
    _fields_ = [("table", c_void_p), ("refs", c_uint32)]


class _Events:
    """Our IFileDialogEvents, which keeps the name box empty for the open folder.

    After opening ROMs the box says "ROMs", and Select Folder would then look for a ROMs folder
    inside it. The name of another folder that was clicked is left alone.

    This object has to stay referenced until Unadvise.
    """

    def __init__(self, runtime: Runtime) -> None:
        self._runtime = runtime
        pointer = c_void_p
        handlers: tuple[tuple[Callable[..., int], tuple[Any, ...]], ...] = (
            (self._query_interface, (HRESULT, pointer, pointer, pointer)),
            (self._add_ref, (c_uint32, pointer)),
            (self._release, (c_uint32, pointer)),
            (self._clear_open_folder, (HRESULT, pointer, pointer)),       # OnFileOk
            (_ignore, (HRESULT, pointer, pointer, pointer)),              # OnFolderChanging
            (self._clear, (HRESULT, pointer, pointer)),                   # OnFolderChange
            (self._clear_open_folder, (HRESULT, pointer, pointer)),       # OnSelectionChange
            (_default, (HRESULT, pointer, pointer, pointer, pointer)),    # OnShareViolation
            (_ignore, (HRESULT, pointer, pointer)),                       # OnTypeChange
            (_default, (HRESULT, pointer, pointer, pointer, pointer)),    # OnOverwrite
        )
        self._callbacks = [FUNCTYPE(*types)(handler) for handler, types in handlers]
        self._table = (c_void_p * len(self._callbacks))(
            *(ctypes.cast(callback, c_void_p).value for callback in self._callbacks))
        self._object = _Object(ctypes.addressof(self._table), 1)
        self.address = ctypes.addressof(self._object)

    def _query_interface(self, this: int, iid: int, out: int) -> int:
        known = GUID.from_address(iid) in (GUID.of(IUnknown.iid), GUID.of(IFileDialogEvents.iid))
        c_void_p.from_address(out).value = this if known else None
        if not known:
            return _E_NOINTERFACE
        self._add_ref(this)
        return 0

    def _add_ref(self, _this: int) -> int:
        self._object.refs += 1
        return self._object.refs

    def _release(self, _this: int) -> int:
        self._object.refs -= 1
        return self._object.refs

    def _clear(self, _this: int, dialog: int) -> int:
        Com(dialog, IFileOpenDialog, self._runtime).raw("SetFileName", (c_wchar_p,), "")
        return 0

    def _clear_open_folder(self, this: int, address: int) -> int:
        dialog = Com(address, IFileOpenDialog, self._runtime)
        names = []
        for method in ("GetFolder", "GetCurrentSelection"):
            item = _item(dialog, method)
            if item is None:
                return 0
            with item:
                names.append(_display_name(item, _SIGDN_NORMALDISPLAY).casefold())
        if names[0] and names[0] == names[1]:
            self._clear(this, address)
        return 0


def _ignore(*_args: int) -> int:
    return 0


def _default(_this: int, _dialog: int, _item: int, response: int | None) -> int:
    if response:
        ctypes.cast(response, POINTER(c_uint32))[0] = 0
    return 0
