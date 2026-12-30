@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONHOME="
set "PYTHONPATH="
set "QT_PLUGIN_PATH="
set "QT_QPA_PLATFORM_PLUGIN_PATH="
set "PATH=%CD%\runtime;%CD%\runtime\Lib\site-packages\PySide6;%SystemRoot%\System32;%SystemRoot%"
set "QTWEBENGINEPROCESS_PATH="
set "QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu --autoplay-policy=no-user-gesture-required"
set "QTWEBENGINE_REMOTE_DEBUGGING="
set "QTWEBENGINE_DISABLE_SANDBOX="
set "QT_QPA_PLATFORM="
echo Nano-Code2video Studio / private Python and offline diagnostics
"%CD%\runtime\python.exe" -B -u -X utf8 -V
echo Checking the editor, bundled video and render tools. GGUF is optional.
"%CD%\runtime\python.exe" -I -B -u -X utf8 "%CD%\app\start.py" --self-test
if errorlevel 1 (
  echo Self-test failed. Check that the package was completely extracted.
  pause
  exit /b 1
) else (
  echo Self-test passed. Starting Nano-Code2video Studio in compatibility mode.
  start "" "%CD%\Nano-Code2video Studio.exe" --software
)
endlocal
