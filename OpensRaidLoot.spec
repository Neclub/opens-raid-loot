# -*- mode: python ; coding: utf-8 -*-
"""Lean one-folder build for Opens Raid Loot (packaged by the Inno Setup installer).

Output (via build_exe.bat's --distpath): build/app/OpensRaidLoot/OpensRaidLoot.exe plus an _internal/ folder.
Keeps Qt Widgets/Gui/Core (and their required DLLs/plugins) plus requests.
Strips WebEngine, QML, Multimedia, 3D, and other unused Qt modules.
"""

from __future__ import annotations

import os

from PyInstaller.building.api import COLLECT, EXE, PYZ
from PyInstaller.building.build_main import Analysis
from PyInstaller.utils.hooks import collect_dynamic_libs

block_cipher = None
project_root = os.path.abspath(SPECPATH)

# Qt pieces this app never imports — exclude early so Analysis drops them.
EXCLUDES = [
    # Unused PySide6 / Qt modules
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DRender",
    "PySide6.QtAsyncio",
    "PySide6.QtBluetooth",
    "PySide6.QtCharts",
    "PySide6.QtConcurrent",
    "PySide6.QtDBus",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "PySide6.QtGraphs",
    "PySide6.QtGraphsWidgets",
    "PySide6.QtHelp",
    "PySide6.QtHttpServer",
    "PySide6.QtLocation",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtNetworkAuth",
    "PySide6.QtNfc",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtPositioning",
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
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
    "PySide6.QtTest",
    "PySide6.QtTextToSpeech",
    "PySide6.QtUiTools",
    "PySide6.QtWebChannel",
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebSockets",
    "PySide6.QtWebView",
    "PySide6.QtXml",
    "PySide6.scripts",
    # Heavy / irrelevant Python packages that sometimes get pulled in
    "tkinter",
    "turtle",
    "unittest",
    "pydoc",
    "doctest",
    "xmlrpc",
    "multiprocessing.dummy",
]

# DLL / plugin name fragments that are safe to drop for this app.
DROP_BINARY_FRAGMENTS = (
    "qt6webengine",
    "qt6webchannel",
    "qt6webview",
    "qt6websockets",
    "qt6qml",
    "qt6quick",
    "qt6quick3d",
    "qt6quickcontrols",
    "qt6quickwidgets",
    "qt6multimedia",
    "qt6spatialaudio",
    "qt6pdf",
    "qt6charts",
    "qt6datavisualization",
    "qt6graphs",
    "qt6bluetooth",
    "qt6nfc",
    "qt6sensors",
    "qt6positioning",
    "qt6location",
    "qt6serialport",
    "qt6serialbus",
    "qt6sql",
    "qt6test",
    "qt6designer",
    "qt6help",
    "qt6httpserver",
    "qt6remoteobjects",
    "qt6scxml",
    "qt6statemachine",
    "qt6texttospeech",
    "qt6svg",  # icons load via imageformats/qico; no QSvg usage
    "qt63d",
    "qt6opengl",
    "pyside6\\qml",
    "pyside6/qml",
    "translations\\qtwebengine",
    "translations/qtwebengine",
)

# Keep only plugins this GUI needs.
KEEP_PLUGIN_PREFIXES = (
    "platforms",
    "imageformats",
    "styles",
    "iconengines",
    "generic",
)


def _keep_binary(dest_name: str) -> bool:
    lower = dest_name.replace("\\", "/").lower()
    if any(frag in lower for frag in DROP_BINARY_FRAGMENTS):
        return False
    # Drop most Qt plugin categories we do not use.
    if "/plugins/" in lower or "\\plugins\\" in dest_name.lower():
        plugin_path = lower.split("plugins/", 1)[-1]
        top = plugin_path.split("/", 1)[0]
        if top not in KEEP_PLUGIN_PREFIXES:
            return False
        # Within imageformats, keep common icon/dialog formats only.
        if top == "imageformats":
            base = plugin_path.rsplit("/", 1)[-1]
            allowed = ("qico", "qjpeg", "qgif", "qpng", "qwebp", "qwbmp", "qtga")
            if not any(base.startswith(a) for a in allowed):
                return False
    # Drop Qt translation catalogs (UI is English custom QSS).
    if "/translations/" in lower or "\\translations\\" in dest_name.lower():
        return False
    return True


def _keep_data(dest_name: str) -> bool:
    lower = dest_name.replace("\\", "/").lower()
    if any(frag in lower for frag in DROP_BINARY_FRAGMENTS):
        return False
    if "/translations/" in lower:
        return False
    if "/qml/" in lower:
        return False
    if "/resources/qtwebengine" in lower:
        return False
    return True


# Ensure Windows Qt platform plugin / core libs are discoverable.
pyside_binaries = collect_dynamic_libs("PySide6")

a = Analysis(
    ["app/main.py"],
    pathex=[project_root],
    binaries=pyside_binaries,
    datas=[
        # Land next to resource_root() (== _MEIPASS) as gui/...
        ("app/gui/theme.qss", "gui"),
        ("app/gui/icon.ico", "gui"),
        ("app/gui/icon.png", "gui"),
    ],
    hiddenimports=[
        "app",
        "app.main",
        "app.paths",
        "app.gui.window",
        "app.core.config",
        "app.core.log_parser",
        "app.core.attendance",
        "app.core.discord_upload",
        "app.core.textio",
        "app.core.updater",
        "requests",
        "urllib3",
        "certifi",
        "charset_normalizer",
        "idna",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

a.binaries = [b for b in a.binaries if _keep_binary(str(b[0]))]
a.datas = [d for d in a.datas if _keep_data(str(d[0]))]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OpensRaidLoot",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(project_root, "assets", "opens_raid_loot_icon.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="OpensRaidLoot",
)
