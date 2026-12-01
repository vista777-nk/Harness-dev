# -*- mode: python ; coding: utf-8 -*-
r"""One-file Linux desktop build for Ubuntu 26.04 x86_64.

Build from the repository root on Ubuntu 26.04:

    bash packaging/linux/build.sh

The executable contains both roles: launcher by default, backend when spawned
with the internal ``--backend`` switch. Runtime state stays outside the bundle.
Cross-compiling this binary from Windows is not supported.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parents[1]

hiddenimports = []
for package in ("uvicorn", "keyring", "secretstorage", "jeepney"):
    hiddenimports.extend(collect_submodules(package))

# keyring selects backends dynamically; make the Linux Secret Service backend
# explicit so a frozen build does not silently fall back to the fail backend.
hiddenimports.append("keyring.backends.SecretService")

datas = [(str(ROOT / "src" / "harness" / "web"), "harness/web")]
for distribution in ("keyring", "secretstorage", "jeepney"):
    datas.extend(copy_metadata(distribution))

a = Analysis(
    [str(Path(SPECPATH) / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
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
    target_arch=None,
)
