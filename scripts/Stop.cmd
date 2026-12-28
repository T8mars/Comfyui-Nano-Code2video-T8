@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || goto error
if not exist ".\Nanolize Studio.exe" goto error
start "" ".\Nanolize Studio.exe" --stop
if errorlevel 1 goto error
popd
exit /b 0
:error
echo Nanolize Studio could not start. Extract the complete ZIP to a writable folder.
pause
exit /b 1
