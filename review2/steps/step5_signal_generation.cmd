@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 5: TRADING STRATEGY and SIGNAL GENERATION ===
%PY% review2\04_trading_signal_generation\generate_signals.py
%PY% review2\showcase.py 4
