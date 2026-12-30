@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || goto error
if not exist ".\Nano-Code2video Studio.exe" goto error
start "" ".\Nano-Code2video Studio.exe" --stop
if errorlevel 1 goto error
popd
exit /b 0
:error
echo Nano-Code2video Studio could not start. Extract the complete ZIP to a writable folder.
pause
exit /b 1
