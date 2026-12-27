@echo off
setlocal
set PYTHONUTF8=1
set PYTHONDONTWRITEBYTECODE=1
"%~dp0..\..\bin\python.exe" "%~dp0wq_desktop" --library %*
