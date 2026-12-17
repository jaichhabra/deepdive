@echo off
setlocal
cd /d "%~dp0"
title Deepdive
rem A short path: the window library fails to load from very long ones.
set "VENV=%USERPROFILE%\.deepdive\venv"
rem A copy of requirements.txt from the last good install: setup runs again only when it changes.
set "DONE=%VENV%\installed-requirements.txt"

if exist "%VENV%\Scripts\pythonw.exe" goto :check
where python >nul 2>nul || goto :nopython
python -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>nul || goto :nopython
echo Setting up Deepdive. The first time takes a few minutes.
python -m venv "%VENV%" || goto :fail

:check
fc /b requirements.txt "%DONE%" >nul 2>nul && goto :start
echo Installing what Deepdive needs...
"%VENV%\Scripts\python" -m pip install --disable-pip-version-check -q -r requirements.txt || goto :fail
copy /y requirements.txt "%DONE%" >nul

:start
rem pythonw: no console window. Deepdive keeps running after this window closes.
start "" "%VENV%\Scripts\pythonw.exe" -m deepdive
exit /b 0

:nopython
echo Deepdive needs Python 3.10 or later.
echo Get it from python.org, tick "Add python.exe to PATH" while installing, then open run.bat again.
:fail
echo.
echo Deepdive could not start. If it stopped with an error, details are in %USERPROFILE%\.deepdive\deepdive.log
pause
exit /b 1
