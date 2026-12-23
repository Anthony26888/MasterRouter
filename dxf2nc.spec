# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for Master Router (Windows .exe, macOS .app, Linux binary)."""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = collect_data_files("matplotlib")
hiddenimports = collect_submodules("matplotlib.backends") + [
    "ezdxf.addons.odafc",
    "shapely",
    "numpy",
    "PIL.ImageTk",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas + [("ui/assets/logo_mr.png", "ui/assets")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["PyQt5", "PyQt6", "PySide2", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="masterrouter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="masterrouter",
)
