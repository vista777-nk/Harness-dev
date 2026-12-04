# -*- mode: python ; coding: utf-8 -*-
r"""One-file Windows desktop build.

Build from the repository root:

    .\.venv\Scripts\pyinstaller.exe packaging\windows\Harness.spec --noconfirm --clean

The executable contains both roles: launcher by default, backend when spawned
with the internal ``--backend`` switch. Runtime state stays outside the bundle.
"""

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parents[1]

hiddenimports = []
for package in ("uvicorn", "keyring", "win32ctypes"):
    hiddenimports.extend(collect_submodules(package))

# This venv uses Anaconda's Python, whose extension modules link against
# DLLs in Library/bin. PyInstaller does not resolve that directory on its own.
BIN_DIR = Path(sys.base_prefix) / "Library" / "bin"
REQUIRED_DLLS = (
    "libcrypto-3-x64.dll",
    "libssl-3-x64.dll",
    "sqlite3.dll",
    "ffi.dll",
    "liblzma.dll",
    "libbz2.dll",
    "libmpdec-4.dll",
    "libexpat.dll",
    "tk86t.dll",
    "tcl86t.dll",
    "zlib.dll",
)
missing = [name for name in REQUIRED_DLLS if not (BIN_DIR / name).is_file()]
if missing:
    raise SystemExit(f"missing required DLLs in {BIN_DIR}: {', '.join(missing)}")
binaries = [(str(BIN_DIR / name), ".") for name in REQUIRED_DLLS]

datas = [(str(ROOT / "src" / "harness" / "web"), "harness/web")]
datas.extend(copy_metadata("keyring"))

a = Analysis(
    [str(Path(SPECPATH) / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Harness",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
