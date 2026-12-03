@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 3b: FULL STATISTICAL TESTS on 450+ stocks (3-6 min) ===
%PY% review2\02_mathematical_statistical_modelling\statistical_tests.py
