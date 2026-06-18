# PyInstaller spec for Stream Voice Launcher (Windows)

import sys
from pathlib import Path

block_cipher = None
project_root = Path(SPECPATH)

datas = [
    (str(project_root / "config" / "defaults.json"), "config"),
    (str(project_root / "ui" / "templates"), "ui/templates"),
]

vosk_model = project_root / "models" / "vosk-model-small-en-us-0.15"
if vosk_model.is_dir():
    datas.append((str(vosk_model), f"models/{vosk_model.name}"))

hiddenimports = [
    "app_paths",
    "engineio.async_drivers.threading",
    "flask",
    "jinja2",
    "numpy",
    "onnxruntime",
    "openwakeword",
    "openwakeword.model",
    "openwakeword.utils",
    "PIL",
    "PIL._tkinter_finder",
    "playwright",
    "playwright.sync_api",
    "pycaw",
    "pycaw.pycaw",
    "pystray",
    "pystray._win32",
    "rapidfuzz",
    "sounddevice",
    "_sounddevice_data",
    "vosk",
    "comtypes",
    "comtypes.client",
    "comtypes.gen",
]

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "pandas", "scipy", "tkinter"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="StreamVoiceLauncher",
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
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="StreamVoiceLauncher",
)
