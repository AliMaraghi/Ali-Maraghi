@echo off
cd /d "%~dp0"
docker compose -f docker-compose.local.yml down
echo APEX is stopped. Your local data is kept.
pause
