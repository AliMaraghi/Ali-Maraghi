@echo off
rem Starts the whole local APEX stack (model server, backend, background factory, dashboard) with Docker Desktop.
rem NOT YET TESTED on a real Windows machine. The local copy has its own empty data: accounts connected on the server
rem are not copied here, and running the factory in both places with the same accounts would post everything twice.
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop is not running. Start Docker Desktop, wait until it says the engine is running, then run this file again.
  pause
  exit /b 1
)
docker compose -f docker-compose.local.yml up -d --build
if errorlevel 1 (
  echo The stack did not start. The lines above say why.
  pause
  exit /b 1
)
echo Fetching the local language models (several GB the first time)...
docker compose -f docker-compose.local.yml exec -T ollama ollama pull qwen3:4b
docker compose -f docker-compose.local.yml exec -T ollama ollama pull bge-m3
start "" http://localhost:5173
echo APEX is running in the background. You can close this window. Run stop_apex.bat to stop it.
pause
