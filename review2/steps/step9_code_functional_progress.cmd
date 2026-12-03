@echo off
cd /d "%~dp0..\.."
set PY=C:\Users\sreeu\venvs\astraquant\Scripts\python.exe
set PYTHONIOENCODING=utf-8
chcp 65001 >nul
echo === STEP 9: CODE IMPLEMENTATION and FUNCTIONAL PROGRESS ===
%PY% review2\06_code_implementation_functional_progress\code_inventory.py
%PY% review2\06_code_implementation_functional_progress\end_to_end_check.py
%PY% -m pytest -q -p no:cacheprovider
%PY% review2\showcase.py 6
