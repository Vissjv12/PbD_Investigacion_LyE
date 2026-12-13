@echo off
cd /d "%~dp0"
docker compose stop
set "resultado=%errorlevel%"
if not "%resultado%"=="0" pause
exit /b %resultado%
