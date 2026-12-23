@echo off
cd /d "%~dp0"
python -c "import PySide6" 2>nul || python -m pip install PySide6
python app_qt.py
if errorlevel 1 pause
