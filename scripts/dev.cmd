@echo off
setlocal

rem Hyperion dev stack launcher (Windows).
rem Brings up Postgres + Redis in Docker, then points the dev at the next steps.
rem Deliberately does NOT start backend + frontend -- run those in their own
rem terminals so reload, logs, and Ctrl+C stay sane on both OSes.

set "repo_root=%~dp0.."
set "compose_file=%repo_root%\infra\docker-compose.yml"
set "env_file=%repo_root%\infra\.env"
set "env_example=%repo_root%\infra\.env.example"

where docker >nul 2>nul
if errorlevel 1 (
  echo error: docker is not installed or not on PATH.
  echo install Docker Desktop and re-run this script.
  exit /b 1
)

if not exist "%env_file%" (
  echo infra\.env not found -- copying from .env.example
  copy /y "%env_example%" "%env_file%" >nul
)

docker compose --env-file "%env_file%" -f "%compose_file%" up -d
if errorlevel 1 exit /b 1

echo.
echo Services up. Next steps (each in its own terminal):
echo.
echo   backend:
echo     cd backend ^&^& uv sync ^&^& uv run uvicorn hyperion.main:create_app --factory --port 8000 --reload
echo.
echo   frontend:
echo     cd frontend ^&^& pnpm install ^&^& pnpm dev
echo.
echo When you're done:
echo.
echo   cd infra ^&^& docker compose down
echo.
endlocal
