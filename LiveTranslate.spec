# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for single-file standalone Windows LiveTranslate.exe (--onefile)."""

import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

binaries = collect_dynamic_libs("ctranslate2")
datas = collect_data_files("faster_whisper") + collect_data_files("certifi")

hiddenimports = [
    "pyaudiowpatch",
    "sentencepiece",
    "ctranslate2",
    "faster_whisper",
    "huggingface_hub",
    "tokenizers",
]

excludes = [
    "av",
    "hf_xet",
    "onnxruntime",
    "PyQt6.QtNetwork",
    "PyQt6.QtOpenGL",
    "PyQt6.QtOpenGLWidgets",
    "PyQt6.QtPdf",
    "PyQt6.QtPdfWidgets",
    "PyQt6.QtQml",
    "PyQt6.QtQuick",
    "PyQt6.QtQuickWidgets",
    "PyQt6.QtSql",
    "PyQt6.QtSvg",
    "PyQt6.QtSvgWidgets",
    "PyQt6.QtTest",
    "PyQt6.QtXml",
    "PyQt6.QtDBus",
    "torch",
    "tensorflow",
    "scipy",
    "matplotlib",
    "pandas",
    "transformers",
    "datasets",
    "diffusers",
    "accelerate",
    "tkinter",
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["assets/rthook_slim.py"],
    excludes=excludes,
    noarchive=False,
)

# Trim large unused software OpenGL DLL (~20 MB)
a.binaries = [b for b in a.binaries if os.path.basename(b[0]).lower() != "opengl32sw.dll"]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="LiveTranslate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon="assets/app.ico",
)
