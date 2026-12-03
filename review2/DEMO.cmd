@echo off
REM ==========================================================================================
REM  Lakshmi - Review 2 live demo menu (Command Prompt).  Double-click, or run:  review2\DEMO.cmd
REM ==========================================================================================
setlocal
cd /d "%~dp0.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul

:menu
cls
echo ==========================================================================================
echo   LAKSHMI  -  REVIEW 2 : AI / ML / DL MODEL DEVELOPMENT
echo ==========================================================================================
echo   SHOW SAVED RESULTS (instant)              RE-RUN LIVE, THEN SHOW
echo    1  Data preprocessing ^& features         11  Parse raw files + build features      ~20 s
echo    2  Math ^& statistical modelling          12  Regimes + cost/risk models            ~20 s
echo    3  AI / ML / DL models                   13  Model cards + TreeSHAP                ~20 s
echo    4  Trading signals                       14  Generate signals (30 unseen days)     ~20 s
echo    5  Training, testing, optimisation       15  Evaluate + tune + latency             ~5 min
echo    6  Code ^& functional progress            16  Inventory + end-to-end + 53 tests     ~4 min
echo    A  All six criteria
echo.
echo    T  LIVE TRAINING - train all 6 models walk-forward (quick: 2026 fold, ~1 min)
echo    F  LIVE TRAINING - all 4 folds 2023-2026 (~5 min)
echo    S  Statistical tests on all 450+ stocks (~3-6 min)
echo    W  Start the web trading terminal (http://localhost:8600)
echo    Q  Quit
echo ==========================================================================================
set "c="
set /p c=Choose:
if not defined c goto :eof
if /i "%c%"=="1"  ( %PY% review2\showcase.py 1 & goto pause )
if /i "%c%"=="2"  ( %PY% review2\showcase.py 2 & goto pause )
if /i "%c%"=="3"  ( %PY% review2\showcase.py 3 & goto pause )
if /i "%c%"=="4"  ( %PY% review2\showcase.py 4 & goto pause )
if /i "%c%"=="5"  ( %PY% review2\showcase.py 5 & goto pause )
if /i "%c%"=="6"  ( %PY% review2\showcase.py 6 & goto pause )
if /i "%c%"=="A"  ( %PY% review2\showcase.py all & goto pause )
if /i "%c%"=="11" ( %PY% review2\showcase.py 1 --run & goto pause )
if /i "%c%"=="12" ( %PY% review2\02_mathematical_statistical_modelling\regime_models.py & %PY% review2\02_mathematical_statistical_modelling\cost_and_risk_models.py & %PY% review2\showcase.py 2 & goto pause )
if /i "%c%"=="13" ( %PY% review2\showcase.py 3 --run & goto pause )
if /i "%c%"=="14" ( %PY% review2\showcase.py 4 --run & goto pause )
if /i "%c%"=="15" ( %PY% review2\showcase.py 5 --run & goto pause )
if /i "%c%"=="16" ( %PY% review2\showcase.py 6 --run & goto pause )
if /i "%c%"=="T"  ( %PY% review2\05_model_training_testing_optimization\train_walkforward_live.py --quick & goto pause )
if /i "%c%"=="F"  ( %PY% review2\05_model_training_testing_optimization\train_walkforward_live.py & goto pause )
if /i "%c%"=="S"  ( %PY% review2\02_mathematical_statistical_modelling\statistical_tests.py & goto pause )
if /i "%c%"=="W"  ( start "Lakshmi terminal" cmd /k start_terminal.cmd & timeout /t 12 >nul & start http://localhost:8600 & goto menu )
if /i "%c%"=="Q"  goto :eof
goto menu

:pause
echo.
pause
goto menu
