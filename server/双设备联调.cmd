@echo off
setlocal
pushd "%~dp0"
if exist "..\..\.pydeps\PIL" set "PYTHONPATH=%CD%\..\..\.pydeps"
py -3 -B simulator.py
if errorlevel 1 pause
popd
