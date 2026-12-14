@echo off
title JANFAZA NETWORK
cd /d "%~dp0"

py -c "import PySide6" >nul 2>&1
if errorlevel 1 (
    echo Installing requirements...
    py -m pip install -r requirements.txt
)

py main.py
if errorlevel 1 (
    echo.
    echo Application closed with an error.
    pause
)
