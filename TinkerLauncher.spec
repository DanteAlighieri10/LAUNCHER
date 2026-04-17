# -*- mode: python ; coding: utf-8 -*-
# TinkerLauncher.spec — ejecuta con:  pyinstaller TinkerLauncher.spec

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('gui',            'gui'),
        ('core',           'core'),
        ('logo.ico',       '.'),       # ícono dentro del exe
        ('background.png', '.'),       # imagen de fondo (si existe)
    ],
    hiddenimports=[
        'PIL._imaging',
        'PIL.Image',
        'PIL.ImageTk',
        'PIL.ImageEnhance',
        'minecraft_launcher_lib',
        'minecraft_launcher_lib.install',
        'minecraft_launcher_lib.command',
        'minecraft_launcher_lib.utils',
        'requests',
    ],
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
    [],
    exclude_binaries=True,
    name='TinkerLauncher',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,            # Sin ventana de consola negra
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='logo.ico',          # ← ícono del .exe
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='TinkerLauncher',
)
