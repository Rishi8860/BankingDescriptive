@echo off
REM Build the Windows installer end-to-end.
REM Requires: Inno Setup 6 (winget install JRSoftware.InnoSetup)

echo [1/2] Building application bundle with PyInstaller...
.venv\Scripts\python.exe -m PyInstaller banking_descriptive_coach.spec --noconfirm --clean
if errorlevel 1 (
    echo PyInstaller build failed.
    exit /b 1
)

echo [2/2] Compiling installer with Inno Setup...
set ISCC="%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
%ISCC% installer.iss
if errorlevel 1 (
    echo Inno Setup compile failed.
    exit /b 1
)

echo.
echo Done. Installer is in the installer_output folder.
