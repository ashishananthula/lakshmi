@echo off
REM Lakshmi - live efficiency and latency test for the jury (Command Prompt).
REM   review3\LATENCY_TEST            full test, 1,000 timed runs per stage (about 1-2 minutes)
REM   review3\LATENCY_TEST --quick    200 timed runs per stage
REM   add --open to open the latency chart at the end
setlocal
cd /d "%~dp0.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
%PY% review3\latency_test.py %*
