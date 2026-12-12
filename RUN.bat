
@echo off
title JANFAZA NETWORK
cd /d "%~dp0"

echo ================================
echo       JANFAZA NETWORK
echo ================================
echo.

if exist "main.py" (
    py main.py
) else (
    echo ERROR: main.py not found!
    pause
    exit /b
)

if errorlevel 1 (
    echo.
    echo Application closed with an error.
    pause
)
