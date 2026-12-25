@echo off
rem Puts a database backup back. Explained in scripts\restore_backup.py
setlocal
cd /d "%~dp0"
set "RUNTIME=%~dp0runtime"
if exist ".env" for /f "usebackq tokens=1,* delims==" %%a in (".env") do if /i "%%a"=="RUNTIME_DIR" if not "%%b"=="" set "RUNTIME=%%b"
"%RUNTIME%\venv\Scripts\python.exe" scripts\restore_backup.py %*
if not "%FORENSIC_NO_PAUSE%"=="1" pause
