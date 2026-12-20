@echo off
setlocal
cd /d "%~dp0"
py -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail
py -m unittest discover -s tests -v
if errorlevel 1 goto fail
py build_exe.py
if errorlevel 1 goto fail
py package_portable.py
if errorlevel 1 goto fail
call build_installer.bat
if errorlevel 1 (
  echo Portable ZIP and EXE built. Installer needs Inno Setup 6.
  pause
  exit /b 1
)
echo Windows release is ready in dist.
pause
exit /b 0
:fail
echo Build failed. See the error above.
pause
exit /b 1
