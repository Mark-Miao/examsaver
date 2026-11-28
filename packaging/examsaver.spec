# PyInstaller spec for the packaged Examsaver desktop app.
# Build from the repository root:
#   python -m PyInstaller packaging/examsaver.spec --noconfirm --clean

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

ROOT = Path(SPECPATH).resolve().parent
ASSETS = ROOT / "packaging" / "assets"
APP_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]

datas = [
    (str(ROOT / "web" / "dist"), "web/dist"),
    (str(ROOT / "LICENSE"), "licenses"),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "licenses"),
    (str(ASSETS / "examsaver.png"), "assets"),
]
binaries = []
hiddenimports = [
    "multipart",
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
]

for package in ("rdkit", "keyring", "uvicorn", "fsrs"):
    try:
        package_datas, package_binaries, package_hiddenimports = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

for distribution in ("fastapi", "rdkit", "keyring", "cryptography", "fsrs"):
    try:
        datas += copy_metadata(distribution)
    except Exception:
        pass

icon = None
if sys.platform == "win32":
    icon = str(ASSETS / "examsaver.ico")
elif sys.platform == "darwin":
    icon = str(ASSETS / "examsaver.icns")
else:
    icon = str(ASSETS / "examsaver.png")

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "IPython", "matplotlib", "notebook"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Examsaver",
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
    icon=icon,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Examsaver",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Examsaver.app",
        icon=str(ASSETS / "examsaver.icns"),
        bundle_identifier="org.examsaver.app",
        info_plist={
            "CFBundleName": "Examsaver",
            "CFBundleDisplayName": "Examsaver",
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": APP_VERSION,
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "AGPL-3.0-only. See bundled licenses.",
        },
    )
