@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 7: MODEL TESTING - walk-forward results on unseen years ===
%PY% review2\05_model_training_testing_optimization\evaluate_models.py
