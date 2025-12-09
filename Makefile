.PHONY: help install lint format typecheck test check-all clean

help:  ## Show this help message
	@echo "Available commands:"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

install:  ## Install dependencies including dev dependencies
	uv sync --extra dev

lint:  ## Run ruff linter (check only, no fixes)
	uv run ruff check src tests

lint-fix:  ## Run ruff linter and auto-fix issues
	uv run ruff check --fix src tests

format:  ## Format code with ruff
	uv run ruff format src tests

format-check:  ## Check if code is formatted (no changes)
	uv run ruff format --check src tests

typecheck:  ## Run pyright type checker
	uv run pyright src

test:  ## Run tests with coverage
	uv run pytest tests -v --cov=src/beer_data_collector --cov-report=term-missing

test-fast:  ## Run tests without coverage
	uv run pytest tests -v

check-all:  ## Run all quality checks (format, lint, typecheck, test)
	@echo "Running format check..."
	@uv run ruff format --check src tests
	@echo "\n✓ Format check passed\n"
	@echo "Running linter..."
	@uv run ruff check src tests
	@echo "\n✓ Lint check passed\n"
	@echo "Running type checker..."
	@uv run pyright src
	@echo "\n✓ Type check passed\n"
	@echo "Running tests..."
	@uv run pytest tests -v
	@echo "\n✓ All checks passed!\n"

fix-all:  ## Auto-fix linting issues and format code
	uv run ruff check --fix src tests
	uv run ruff format src tests

clean:  ## Clean up cache and temporary files
	rm -rf .pytest_cache .mypy_cache .ruff_cache __pycache__
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete
	rm -rf .coverage htmlcov
