@echo off
rem Starts Forensic AI. Options are explained in scripts\start.py
setlocal
cd /d "%~dp0"
title Forensic AI
set "RUNTIME=%~dp0runtime"
if exist ".env" for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="RUNTIME_DIR" if not "%%b"=="" set "RUNTIME=%%b"
if not exist "%RUNTIME%\venv\Scripts\python.exe" (
  echo Forensic AI is not installed yet. Run setup.bat first.
  pause
  exit /b 1
)
"%RUNTIME%\venv\Scripts\python.exe" scripts\start.py %*
if errorlevel 1 pause
