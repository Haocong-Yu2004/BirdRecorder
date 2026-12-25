# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

datas = [('F:\\YHC\\Codex\\bird\\中国观鸟年报-中国鸟类名录_v12.0.xls', '.'), ('F:\\YHC\\Codex\\bird\\resources\\exiftool.exe', '.'), ('F:\\YHC\\Codex\\bird\\resources\\fairy-pitta.ico', 'resources'), ('F:\\YHC\\Codex\\bird\\resources\\avilist-basic-33698-taxa.csv', 'resources'), ('F:\\YHC\\Codex\\bird\\bird_app\\frontend', 'bird_app/frontend')]
binaries = []
hiddenimports = ['pythonnet', 'clr_loader', 'proxy_tools', 'bottle', 'xlrd', 'exifread']
tmp_ret = collect_all('webview')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['bird_app\\desktop.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'PySide6'],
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
    name='BirdRecorderWeb',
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
    icon=['F:\\YHC\\Codex\\bird\\resources\\fairy-pitta.ico'],
)
