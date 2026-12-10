@echo off
setlocal
cd /d "%~dp0"
call build_windows.bat --installer
if errorlevel 1 exit /b 1
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
 echo Install Inno Setup 6 from https://jrsoftware.org/isinfo.php and retry.
 exit /b 1
)
"%ISCC%" installer\setup.iss
if errorlevel 1 exit /b 1
echo Installer available in release folder.
