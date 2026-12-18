@echo off
setlocal
title HomeLab - Local setup
python -I -B "%~dp0homelab_cli.py" start
set "result=%errorlevel%"
echo.
if not "%result%"=="0" echo Check Python 3.12+, Docker Desktop and docs\local-install.md before retrying.
pause
exit /b %result%
