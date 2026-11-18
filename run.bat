@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m gta6agent run %*
pause
