# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all
from pathlib import Path

ROOT = Path.cwd()
SRC = ROOT / 'src'

datas = [
    (str(ROOT / 'THIRD_PARTY_LICENSES.txt'), '.'),
    (str(ROOT / 'docs/cli/README.txt'), '.'),
]
binaries = []
hiddenimports = []
tmp_ret = collect_all('shapely')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    [str(SRC / 'pottery_volume_cli.py')],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # DOSSOK does not use Pillow's expression engine (GHSA-rr9w-vmjp-9cg9).
    excludes=['pytest', 'PIL.ImageMath', 'PIL._imagingmath'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PotteryVolume',
    icon=str(SRC / 'doki' / 'gui' / 'doki.ico'),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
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
    name='PotteryVolume',
)
