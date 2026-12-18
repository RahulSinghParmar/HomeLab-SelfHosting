@echo off
setlocal
echo Keep an Ubuntu-24.04 terminal open while using the apps. You can minimize it.
title HomeLab - Ubuntu on WSL 2
echo Interactive setup for Ubuntu-24.04. For options use Start-HomeLab-WSL.ps1.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0Start-HomeLab-WSL.ps1"
set "result=%errorlevel%"
echo.
if not "%result%"=="0" echo Check docs\windows-wsl.md before retrying.
pause
exit /b %result%
