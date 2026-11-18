@echo off
cd /d "%~dp0"
if not exist .venv (
  echo Creando entorno virtual...
  py -3.12 -m venv .venv 2>nul || py -3 -m venv .venv 2>nul || python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip -q
pip install -r requirements.txt -q
set /p WH="Instalar Whisper para transcribir audio? (s/n): "
if /i "%WH%"=="s" pip install faster-whisper -q
if not exist .env copy .env.example .env >nul && echo Se creo .env: abrelo y pega tus claves.
python -m gta6agent check
pause
