# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Windows exe. Run it with `python packaging/build_exe.py`.

A PySide6 app is about 90 MB by default. This one only uses QtCore, QtGui, QtWidgets and
QtSvg, so the other modules, their DLLs and Qt's translations are left out.
"""

from pathlib import Path

ROOT = Path(SPECPATH).parent
TOOLS = ROOT / "tools"
PACKAGE = ROOT / "src" / "aynthor"
ASSETS = PACKAGE / "ui" / "assets"

# The tools are copied next to the exe on first use. nsz is left out because it runs inside
# the app, and z3ds_compressor because rom-converto does the same job.
SKIP_TOOLS = {
    "nsz.exe",
    "z3ds_compressor.exe",
    "libgcc_s_seh-1.dll",
    "libstdc++-6.dll",
    "libwinpthread-1.dll",
    "libzstd.dll",
}

tool_files: list[tuple[str, str]] = []
for pattern in ("*.exe", "*.dll", "*.bin"):
    for path in sorted(TOOLS.glob(pattern)):
        if path.name.startswith("_download") or path.name in SKIP_TOOLS:
            continue
        tool_files.append((str(path), "tools"))

asset_files = [
    (str(p), str(Path("aynthor/ui/assets") / p.parent.relative_to(ASSETS)))
    for p in ASSETS.rglob("*") if p.is_file()
]

QT_EXCLUDES = [
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtConcurrent",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "PySide6.QtGraphs",
    "PySide6.QtGraphsWidgets",
    "PySide6.QtHelp",
    "PySide6.QtHttpServer",
    "PySide6.QtLocation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetwork",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
    "PySide6.QtPrintSupport",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickControls2",
    "PySide6.QtQuickWidgets",
    "PySide6.QtRemoteObjects",
    "PySide6.QtScxml",
    "PySide6.QtSensors",
    "PySide6.QtSerialBus",
    "PySide6.QtSerialPort",
    "PySide6.QtSpatialAudio",
    "PySide6.QtSql",
    "PySide6.QtStateMachine",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.QtWebView",
]

a = Analysis(
    [str(PACKAGE / "__main__.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=tool_files + asset_files,
    hiddenimports=["zstandard"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["kivy", "matplotlib", "numpy", "pandas", "tkinter", *QT_EXCLUDES],
    noarchive=False,
    optimize=2,
)

# DLLs that PyInstaller adds although nothing the app uses imports them.
_DROP_BINARIES = {
    "opengl32sw.dll", "d3dcompiler_47.dll",
    "qt6quick.dll", "qt6qml.dll", "qt6qmlmodels.dll",
    "qt6qmlmeta.dll", "qt6qmlworkerscript.dll",
    "qt6pdf.dll", "qt6network.dll", "qt6opengl.dll", "qt6virtualkeyboard.dll",
    "qdirect2d.dll",
    # the app only loads .ico and .svg images
    "qjpeg.dll", "qwebp.dll", "qtiff.dll", "qicns.dll",
    "qgif.dll", "qtga.dll", "qwbmp.dll", "qpdf.dll",
    "qtvirtualkeyboardplugin.dll", "qtuiotouchplugin.dll",
}
a.binaries = [b for b in a.binaries if Path(b[0]).name.lower() not in _DROP_BINARIES]
a.datas = [
    d for d in a.datas
    if not d[0].replace("\\", "/").lower().startswith("pyside6/translations")
]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AynThorCompression",
    icon=str(ASSETS / "app.ico") if (ASSETS / "app.ico").is_file() else None,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
