@echo off
title AI Travel Planner Agent
cd /d "%~dp0"

echo ========================================
echo       AI Travel Planner Agent
echo ========================================

echo [1/6] Checking Python...
python --version
if errorlevel 1 goto python_error

echo [2/6] Checking virtual environment...
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
    if errorlevel 1 goto error
)

echo [3/6] Installing dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error

echo [4/6] Installing semantic dependencies...
if exist "requirements-semantic.txt" (
    ".venv\Scripts\python.exe" -m pip install -r requirements-semantic.txt
    if errorlevel 1 goto error
)

echo [5/6] Checking environment configuration...
if not exist ".env" (
    copy ".env.example" ".env"
    if errorlevel 1 goto error

    echo Add your API key for Live LLM mode.
    echo You can leave it blank for Offline Demo.
    notepad ".env"
    pause
)

echo [6/6] Starting AI Travel Planner...
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 goto error

pause
exit /b 0

:python_error
echo Python is not installed or not added to PATH.
echo Please install Python 3.10 and try again.
pause
exit /b 1

:error
echo An error occurred during setup or execution.
echo Please check the error message above.
pause
exit /b 1