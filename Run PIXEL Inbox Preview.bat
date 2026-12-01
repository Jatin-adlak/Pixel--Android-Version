@echo off
setlocal
title PIXEL - Local inbox preview
powershell.exe -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0scripts\run-inbox-preview.ps1"
if errorlevel 1 pause
endlocal
