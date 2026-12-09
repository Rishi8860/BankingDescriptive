@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Virtual environment not found. Run: python -m venv .venv
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m rbi_descriptive_coach.main
