@echo off

if "%1"=="dev" (
    python main.py
) else if "%1"=="docker-dev" (
    docker compose -f docker-compose.dev.yml up --build
) else if "%1"=="docker" (
    docker compose up -d --build
) else if "%1"=="test" (
    python -m pytest test_bot.py -v
) else if "%1"=="logs" (
    docker compose logs -f
) else if "%1"=="stop" (
    docker compose down
) else (
    echo Usage: run.bat {dev^|docker-dev^|docker^|test^|logs^|stop}
    echo.
    echo   dev        - Run locally with Python (fastest for development)
    echo   docker-dev - Run in Docker with live code updates
    echo   docker     - Run in production Docker
    echo   test       - Run unit tests
    echo   logs       - View Docker logs
    echo   stop       - Stop Docker containers
)
