@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 6: MODEL TRAINING - live walk-forward training of all 6 models ===
if /i "%1"=="full" (%PY% review2\05_model_training_testing_optimization\train_walkforward_live.py) else (%PY% review2\05_model_training_testing_optimization\train_walkforward_live.py --quick)
