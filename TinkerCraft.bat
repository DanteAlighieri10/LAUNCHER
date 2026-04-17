@echo off
title TinkerCraft Launcher
echo ================================================
echo   TINKERCRAFT LAUNCHER
echo ================================================
echo.

REM Buscar Python
where python >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set PYTHON=python
) else (
    where python3 >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        set PYTHON=python3
    ) else (
        echo [ERROR] Python no encontrado.
        echo         Descarga Python desde https://python.org
        echo         Asegurate de marcar "Add Python to PATH" al instalar.
        pause
        exit /b 1
    )
)

echo [OK] Python encontrado: %PYTHON%
echo [*]  Iniciando TinkerCraft Launcher...
echo.

%PYTHON% "%~dp0install_and_run.py"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] El launcher cerro con un error.
    pause
)
