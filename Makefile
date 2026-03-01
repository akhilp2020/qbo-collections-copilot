.PHONY: help dev test migrate docker-up docker-down lint format clean

help:
	@echo "QBO Collections Copilot - Development Commands"
	@echo ""
	@echo "  make dev         - Run local development server with auto-reload"
	@echo "  make test        - Run all tests"
	@echo "  make test-cov    - Run tests with coverage report"
	@echo "  make migrate     - Run database migrations"
	@echo "  make docker-up   - Build and start Docker containers"
	@echo "  make docker-down - Stop Docker containers"
	@echo "  make lint        - Run linting checks"
	@echo "  make format      - Auto-format code"
	@echo "  make clean       - Remove temporary files"
	@echo ""

dev:
	poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

test:
	poetry run pytest -v

test-cov:
	poetry run pytest --cov=app --cov-report=html --cov-report=term

migrate:
	poetry run alembic upgrade head

docker-up:
	docker compose up --build

docker-down:
	docker compose down

lint:
	poetry run ruff check app/ tests/

format:
	poetry run ruff format app/ tests/

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf htmlcov/
	rm -rf .coverage
	@echo "Cleanup complete"
