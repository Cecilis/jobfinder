@echo off
cd /d "%~dp0"
echo Instalando/verificando dependencias...
python -m pip install -r requirements.txt
echo.
echo Abriendo JobFinder en http://127.0.0.1:8000
python run.py
pause
