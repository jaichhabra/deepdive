@echo off
cd /d "%~dp0"
rem A short path: the window library fails to load from very long ones.
set "VENV=%USERPROFILE%\.deepdive\venv"
if not exist "%VENV%\Scripts\python.exe" python -m venv "%VENV%" || goto :fail
"%VENV%\Scripts\python" -c "import anthropic, PIL, sounddevice, webview, keyring, comtypes, websockets, faster_whisper" 2>nul || "%VENV%\Scripts\python" -m pip install -r requirements.txt || goto :fail
"%VENV%\Scripts\python" -m deepdive || goto :fail
exit /b 0
:fail
pause
exit /b 1
