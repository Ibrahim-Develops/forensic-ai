@echo off
rem Installs Forensic AI. Options are explained in scripts\setup.py
cd /d "%~dp0"
set "PYTHON="
for %%v in (3.11 3.12 3.13) do if not defined PYTHON py -%%v -c "" >nul 2>&1 && set "PYTHON=py -%%v"
if not defined PYTHON python -c "" >nul 2>&1 && set "PYTHON=python"
if not defined PYTHON (
  echo Python 3.11 is needed. Install it from https://www.python.org/downloads/ and run setup.bat again.
  pause
  exit /b 1
)
%PYTHON% scripts\setup.py %*
set "RESULT=%errorlevel%"
if not "%FORENSIC_NO_PAUSE%"=="1" pause
exit /b %RESULT%
