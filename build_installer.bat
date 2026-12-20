@echo off
setlocal
cd /d "%~dp0"
if not exist "dist\NESVideoConverter-v1.0.exe" (
  echo Run build_windows.bat first. Include ffmpeg.exe and ffprobe.exe before building for a standalone app.
  exit /b 1
)
set "ISCC="
where ISCC.exe >nul 2>&1 && set "ISCC=ISCC.exe"
if not defined ISCC if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not defined ISCC if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not defined ISCC (
  echo Install Inno Setup 6 to build the installer.
  exit /b 1
)
"%ISCC%" installer.iss
exit /b %errorlevel%
