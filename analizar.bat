@echo off
cd /d "%~dp0"
python -m bpm_analyzer %*
echo.
pause
