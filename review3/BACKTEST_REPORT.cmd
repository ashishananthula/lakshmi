@echo off
REM Lakshmi - 4-year backtest report for the jury (Command Prompt).
REM   review3\BACKTEST_REPORT                     full report: whole period, every year, every month, day snapshots, PDF
REM   review3\BACKTEST_REPORT --year 2024         ... plus every trading day of 2024
REM   review3\BACKTEST_REPORT --day 2025-03-12    ... plus all trades of one day
REM   add --open to open the PDF at the end, --no-run to skip re-running the backtest
setlocal
cd /d "%~dp0.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
%PY% review3\backtest_report.py %*
