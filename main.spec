# -*- mode: python ; coding: utf-8 -*-
import os
import sys

# 使用当前工作目录作为基础路径
pathex = ['.', './src']

# 简化资源文件路径配置
a = Analysis(
    ['main.py'],
    pathex=pathex,
    binaries=[],
    datas=[
        ('config.ini', '.'),
        ('data/icons/ftp_app_icon.png', 'data/icons'),
        ('data/images/default_background.png', 'data/images'),
        ('data/logs', 'data/logs')
    ],
    hiddenimports=['PyQt5.QtWidgets', 'PyQt5.QtCore', 'PyQt5.QtGui', 'socket', 'json', 'os', 'threading', 'time'],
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
    name='mini_ftp_lan',
    debug=True,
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
    icon=['data\\icons\\ftp_app_icon.png'],
)
