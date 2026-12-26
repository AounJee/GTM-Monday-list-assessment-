@echo off
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY=py -3
echo Running the whole weekly pipeline, this takes a few minutes...
%PY% -u pipeline\weekly.py > weekly_output.txt 2>&1
type weekly_output.txt
echo.
echo Done. You can close this window.
pause
