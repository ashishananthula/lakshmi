@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 8: OPTIMIZATION - hyperparameter tuning + latency ===
%PY% review2\05_model_training_testing_optimization\tune_lightgbm.py
%PY% review2\05_model_training_testing_optimization\latency_benchmark.py
%PY% review2\showcase.py 5
