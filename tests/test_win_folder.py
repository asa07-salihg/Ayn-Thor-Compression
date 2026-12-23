"""The Windows folder window, against a fake one with real function tables."""

from __future__ import annotations

import ctypes
from ctypes import c_uint32, c_void_p, c_wchar_p

import pytest

import fake_wpd
from aynthor.core import win_folder
from aynthor.core.device.com import FUNCTYPE, GUID, HRESULT, Com, ComError
from aynthor.core.win_folder import (
    FOS_FILEMUSTEXIST,
    FOS_FORCEFILESYSTEM,
    FOS_PATHMUSTEXIST,
    FOS_PICKFOLDERS,
    IShellItem,
    PickedFolder,
    folder_options,
    pick,
)
from fake_wpd import FakeCom, P, Server

CANCELLED = -2147023673       # HRESULT_FROM_WIN32(ERROR_CANCELLED)
THIS_PC = "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"

# From win32metadata and not from `win_folder`, so a method in the wrong slot fails.
FILE_DIALOG = (
    "Show",
    "SetFileTypes", "SetFileTypeIndex", "GetFileTypeIndex", "Advise", "Unadvise",
    "SetOptions", "GetOptions", "SetDefaultFolder", "SetFolder", "GetFolder",
    "GetCurrentSelection", "SetFileName", "GetFileName", "SetTitle", "SetOkButtonLabel",
    "SetFileNameLabel", "GetResult", "AddPlace", "SetDefaultExtension", "Close",
    "SetClientGuid", "ClearClientData", "SetFilter", "GetResults", "GetSelectedItems")
SHELL_ITEM = ("BindToHandler", "GetParent", "GetDisplayName", "GetAttributes", "Compare")
EVENTS = ("OnFileOk", "OnFolderChanging", "OnFolderChange", "OnSelectionChange",
          "OnShareViolation", "OnTypeChange", "OnOverwrite")


class Dialog(Server):
    """`script` is what the user does: a list of steps that ends in "ok" or "cancel"."""

    def __init__(self, script: list) -> None:
        super().__init__()
        self.script = script
        self.options = FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_FILEMUSTEXIST
        self.title = ""
        self.box = ""
        self.folder: tuple[str, ...] = ()
        self.selected: tuple[str, ...] = ()
        self.listener = 0
        self.unadvised = 0

    def create(self, clsid: str, iid: str) -> int:
        assert clsid == "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
        assert iid == "{D57C7288-D4AD-4768-BE02-9D969532D960}"
        self.dialog = FakeCom(self, "IFileOpenDialog", {
            "Show": self.show,
            "Advise": self.advise,
            "Unadvise": self.unadvise,
            "SetOptions": lambda value: self.put("options", value),
            "GetOptions": self.get_options,
            "SetFolder": lambda _item: 0,
            "GetFolder": lambda out: self.item(self.folder, out),
            "GetCurrentSelection": lambda out: self.item(self.selected, out),
            "SetFileName": lambda text: self.put("box", text),
            "SetTitle": lambda text: self.put("title", text),
            "GetResult": lambda out: self.item(self.selected or self.folder, out),
        })
        return self.dialog.address

    def put(self, name: str, value) -> int:
        setattr(self, name, value)
        return 0

    def get_options(self, out: int) -> int:
        c_uint32.from_address(out).value = self.options
        return 0

    def advise(self, listener: int, cookie: int) -> int:
        self.listener = listener
        c_uint32.from_address(cookie).value = 7
        return 0

    def unadvise(self, cookie: int) -> int:
        self.unadvised = cookie
        return 0

    def item(self, where: tuple[str, ...], out: int) -> int:
        """`where` starts with "C:\\" for a drive. Anything else is under This PC."""
        def parent(parent_out: int) -> int:
            return self.item(where[:-1], parent_out)

        def name(kind: int, name_out: int) -> int:
            if kind == 0x80058000:                 # file system path
                if not where or not where[0].endswith("\\"):
                    return -2147467259
                text = where[0] + "\\".join(where[1:])
            elif kind == 0x80028000:               # parsing name
                text = "\\".join((THIS_PC, *where))
            else:
                text = where[-1] if where else "This PC"
            self.put_pointer(name_out, self.string(text))
            return 0

        made = FakeCom(self, "IShellItem", {"GetParent": parent, "GetDisplayName": name})
        self.put_pointer(out, made.address)
        return 0

    def tell(self, method: str) -> None:
        """Call one of the app's event handlers."""
        slot = 3 + EVENTS.index(method)
        table = ctypes.cast(c_void_p.from_address(self.listener).value,
                            ctypes.POINTER(c_void_p))
        assert FUNCTYPE(HRESULT, P, P)(table[slot])(self.listener, self.dialog.address) == 0

    def show(self, _hwnd) -> int:
        for step in self.script:
            if step == "cancel":
                return CANCELLED
            if step == "ok":
                self.tell("OnFileOk")
                return 0
            action, where = step
            if action == "open":
                self.folder, self.selected, self.box = where, where, where[-1]
                self.tell("OnFolderChange")
            else:
                self.selected, self.box = where, where[-1]
                self.tell("OnSelectionChange")
        return -2147467259


@pytest.fixture(autouse=True)
def tables(monkeypatch):
    monkeypatch.setitem(fake_wpd.TRUTH, "IFileOpenDialog", FILE_DIALOG)
    monkeypatch.setitem(fake_wpd.TRUTH, "IShellItem", SHELL_ITEM)
    for name, signature in {
        "Show": (HRESULT, P, P),
        "Advise": (HRESULT, P, P, P),
        "Unadvise": (HRESULT, P, c_uint32),
        "SetOptions": (HRESULT, P, c_uint32),
        "GetOptions": (HRESULT, P, P),
        "SetFolder": (HRESULT, P, P),
        "GetFolder": (HRESULT, P, P),
        "GetCurrentSelection": (HRESULT, P, P),
        "SetFileName": (HRESULT, P, c_wchar_p),
        "SetTitle": (HRESULT, P, c_wchar_p),
        "GetResult": (HRESULT, P, P),
        "GetParent": (HRESULT, P, P),
        "GetDisplayName": (HRESULT, P, c_uint32, P),
    }.items():
        monkeypatch.setitem(fake_wpd.SIGNATURES, name, signature)


def run(script: list) -> tuple[PickedFolder | None, Dialog]:
    dialog = Dialog(script)
    picked = pick(dialog, 1, "Choose your ROMs folder", None)
    assert dialog.errors == []
    assert dialog.live() == []
    assert dialog.strings == {}
    assert dialog.unadvised == 7
    return picked, dialog


def test_the_options_allow_a_folder_without_a_drive_letter():
    options = folder_options(FOS_FORCEFILESYSTEM | FOS_FILEMUSTEXIST | FOS_PATHMUSTEXIST | 0x2)
    assert options & FOS_PICKFOLDERS
    assert options & 0x2
    assert not options & (FOS_FORCEFILESYSTEM | FOS_FILEMUSTEXIST | FOS_PATHMUSTEXIST)


def test_a_folder_on_this_pc_comes_back_as_a_path():
    picked, dialog = run([("open", ("D:\\", "ROMs")), "ok"])
    assert picked == PickedFolder(path="D:\\ROMs")
    assert dialog.title == "Choose your ROMs folder"
    assert dialog.options == folder_options(dialog.options)


def test_a_folder_on_the_handheld_comes_back_as_names():
    picked, _dialog = run([("open", ("AYN Thor", "disk", "ROMs")), "ok"])
    assert picked == PickedFolder(names=("AYN Thor", "disk", "ROMs"))


def test_opening_a_folder_empties_the_name_box():
    """With "ROMs" left in the box, Select Folder looks for ROMs inside ROMs."""
    _picked, dialog = run([("open", ("AYN Thor", "disk", "ROMs")), "ok"])
    assert dialog.box == ""


def test_the_name_of_a_folder_that_was_clicked_stays_in_the_box():
    picked, dialog = run([("open", ("AYN Thor", "disk")),
                          ("click", ("AYN Thor", "disk", "ROMs")), "ok"])
    assert dialog.box == "ROMs"
    assert picked == PickedFolder(names=("AYN Thor", "disk", "ROMs"))


def test_cancel_is_not_an_error():
    picked, _dialog = run(["cancel"])
    assert picked is None


def test_any_other_failure_is():
    dialog = Dialog([])
    with pytest.raises(ComError):
        pick(dialog, 1, "", None)
    assert dialog.live() == []


def test_the_start_folder_is_released():
    dialog = Dialog(["cancel"])
    out = c_void_p()
    dialog.item((), ctypes.addressof(out))
    pick(dialog, 1, "", Com(out.value or 0, IShellItem, dialog))
    assert dialog.live() == []


def test_the_events_object_only_answers_for_its_own_interfaces():
    events = win_folder._Events(Dialog([]))
    table = ctypes.cast(c_void_p.from_address(events.address).value, ctypes.POINTER(c_void_p))
    query = FUNCTYPE(HRESULT, P, P, P)(table[0])
    for iid, found in ((win_folder.IFileDialogEvents.iid, True), (IShellItem.iid, False)):
        guid, out = GUID.of(iid), c_void_p(1)
        result = query(events.address, ctypes.byref(guid), ctypes.byref(out))
        assert (result == 0) is found
        assert out.value == (events.address if found else None)
