@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 10: LIVE WEB TERMINAL - opening http://localhost:8600 ===
start "" cmd /c "timeout /t 12 >nul & start http://localhost:8600"
call start_terminal.cmd
