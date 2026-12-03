@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 1: DATA PREPROCESSING - parsing and cleaning raw NSE files ===
%PY% review2\01_data_preprocessing_feature_engineering\parse_raw_data.py
