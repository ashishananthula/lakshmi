@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 2: FEATURE ENGINEERING - 62 features built, validated, selected ===
%PY% review2\01_data_preprocessing_feature_engineering\feature_engineering.py
%PY% review2\showcase.py 1
