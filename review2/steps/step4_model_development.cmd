@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 4: AI / ML / DL MODEL DEVELOPMENT ===
%PY% review2\03_ai_ml_dl_model_development\model_cards.py
%PY% review2\03_ai_ml_dl_model_development\explain_and_compare.py
%PY% review2\showcase.py 3
