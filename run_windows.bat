@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python virtual environment...
  python -m venv .venv
)
echo Installing or updating project dependencies...
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency installation failed. Check the terminal output above.
  pause
  exit /b 1
)
echo Launching Inventory Management Expert System with AI Integration...
.venv\Scripts\python.exe -m streamlit run dashboard\app.py
pause
