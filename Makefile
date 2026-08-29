.PHONY: help build up down restart logs test clean

help:
	@echo "Available commands:"
	@echo "  make build      - Build Docker containers"
	@echo "  make up         - Start all services (Kong, Redis, ChromaDB, FastAPI Backend)"
	@echo "  make down       - Stop and remove all containers"
	@echo "  make restart    - Restart all services"
	@echo "  make logs       - Tail logs from all containers"
	@echo "  make test       - Run Python unit tests"
	@echo "  make clean      - Clean up temporary files and caches"

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart

logs:
	docker compose logs -f

test:
	python3 -m unittest discover -s tests

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache
