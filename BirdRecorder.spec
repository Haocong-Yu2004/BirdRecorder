# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('F:\\YHC\\Codex\\bird\\中国观鸟年报-中国鸟类名录_v12.0.xls', '.'), ('F:\\YHC\\Codex\\bird\\resources\\exiftool.exe', '.')]
datas += collect_data_files('pypinyin')


a = Analysis(
    ['bird_app\\main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['xlrd', 'exifread'],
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
    name='BirdRecorder',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
