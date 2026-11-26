@echo off
cd /d "%~dp0"
python scripts\configure.py
if errorlevel 1 goto error
docker compose up -d --build
if errorlevel 1 goto error
docker compose ps
pause
exit /b 0
:error
echo Erreur. Verifiez Python et Docker Desktop, puis consultez README.md.
pause
exit /b 1
