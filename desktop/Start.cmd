@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0Mochi.exe" (
    start "" "%~dp0Mochi.exe" %*
    exit /b
)
python -B -X utf8 -c "import PyQt5.QtWidgets, PyQt5.QtSvg, PIL, serial, bleak, cryptography" >nul 2>&1
if errorlevel 1 (
    echo Please install Python 3.10 or later, then run python -m pip install -r requirements.txt
    pause
    exit /b 1
)
start "" pythonw.exe -B -X utf8 "%~dp0mochi.py" %*
