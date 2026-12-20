@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo Install Python for Windows from python.org first.
  pause
  exit /b 1
)
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
py build_exe.py
if errorlevel 1 goto fail
echo.
echo Build complete: dist\NESVideoConverter-v1.0.exe
pause
exit /b 0
:fail
echo Build failed. See the error above.
pause
exit /b 1
