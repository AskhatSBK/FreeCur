#!/bin/bash

case "$1" in
  dev)
    # Run locally with Python (fastest)
    python main.py
    ;;
  docker-dev)
    # Run in Docker with live code reload
    docker compose -f docker-compose.dev.yml up --build
    ;;
  docker)
    # Run in production Docker
    docker compose up -d --build
    ;;
  test)
    # Run tests
    python -m pytest test_bot.py -v
    ;;
  logs)
    # View Docker logs
    docker compose logs -f
    ;;
  stop)
    # Stop Docker containers
    docker compose down
    ;;
  *)
    echo "Usage: ./run.sh {dev|docker-dev|docker|test|logs|stop}"
    echo ""
    echo "  dev        - Run locally with Python (fastest for development)"
    echo "  docker-dev - Run in Docker with live code updates"
    echo "  docker     - Run in production Docker"
    echo "  test       - Run unit tests"
    echo "  logs       - View Docker logs"
    echo "  stop       - Stop Docker containers"
    ;;
esac
