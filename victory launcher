@echo off
setlocal
cd /d "%~dp0"

set PY=python
where py >nul 2>nul
if %errorlevel%==0 set PY=py

echo Installing PyInstaller...
%PY% -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail

echo Building VictoryLauncher.exe...
%PY% -m PyInstaller --onefile --noconsole --name VictoryLauncher victory_launcher.pyw
if errorlevel 1 goto fail

copy /y "dist\VictoryLauncher.exe" "VictoryLauncher.exe" >nul
rmdir /s /q build dist >nul 2>nul
del /q VictoryLauncher.spec >nul 2>nul

echo.
echo Done: VictoryLauncher.exe is in this folder. Keep it next to victory.exe.
pause
exit /b 0

:fail
echo.
echo Build failed. Make sure Python 3 is installed and on PATH.
pause
exit /b 1
