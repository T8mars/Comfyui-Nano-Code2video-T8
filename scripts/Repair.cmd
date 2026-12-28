@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || goto error
chcp 65001 >nul
echo Nanolize Studio / Runtime repair
if exist ".\docs\repair.txt" type ".\docs\repair.txt"
echo Close Studio first. Repair may download missing components.
echo Projects and models stay in place. Old folders are backed up in .setup.
"%SystemRoot%\System32\choice.exe" /c YN /n /m "Continue [Y/N] "
if errorlevel 3 goto error
if errorlevel 2 goto done
if errorlevel 1 goto repair
goto done
:repair
if not exist ".\Nanolize Studio.exe" goto error
echo Checking the installation. This may take several minutes.
start "" /wait ".\Nanolize Studio.exe" --install-only
if errorlevel 3 goto error
if errorlevel 2 goto running
if errorlevel 1 goto error
echo Runtime ready. Double-click Nanolize Studio.exe to start.
pause
:done
popd
exit /b 0
:running
echo Studio or setup is still running. Close it and try again.
pause
exit /b 2
:error
echo Repair failed. Check write access, network, disk space and .setup\install.log.
pause
exit /b 1
