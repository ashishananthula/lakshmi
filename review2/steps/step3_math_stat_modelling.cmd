@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 3: MATHEMATICAL and STATISTICAL MODELLING ===
%PY% review2\02_mathematical_statistical_modelling\regime_models.py
%PY% review2\02_mathematical_statistical_modelling\cost_and_risk_models.py
%PY% review2\showcase.py 2
