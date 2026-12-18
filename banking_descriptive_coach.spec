# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for RBI & Banking Descriptive Coach.

Builds a windowed (no console) one-dir application bundle that Inno Setup
then wraps into a Windows installer.
"""

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[('rbi_descriptive_coach/assets/fonts', 'rbi_descriptive_coach/assets/fonts')],
    hiddenimports=[
        'keyring.backends.Windows',
        'langchain_google_genai',
        'langgraph',
        'google.genai',
        'google.ai.generativelanguage',
        'pypdf',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='BankingDescriptiveCoach',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon='rbi_descriptive_coach/assets/icon.ico' if __import__('os').path.exists('rbi_descriptive_coach/assets/icon.ico') else None,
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
    upx=False,
    upx_exclude=[],
    name='BankingDescriptiveCoach',
)
