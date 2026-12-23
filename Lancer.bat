@echo off
cd /d "%~dp0"
python -c "import PySide6, pynetdicom" 2>nul || python -m pip install PySide6 pynetdicom
python app_qt.py
if errorlevel 1 pause
