# Development Guide

## Setup

Install all dependencies including development tools:

```bash
uv sync --extra dev
```

## Code Quality Tools

This project uses strict code quality standards with the following tools:

- **Ruff**: Fast Python linter and formatter (strict configuration)
- **Pyright**: Static type checker in strict mode
- **Pytest**: Testing framework with coverage reporting

All commands work cross-platform (Windows, macOS, Linux) via the `task` CLI.

### Quick Commands

Run all quality checks before committing:

```bash
uv run task check-all
```

### Individual Commands

**Linting:**
```bash
uv run task lint              # Check for linting issues
uv run task lint-fix          # Auto-fix linting issues
```

**Formatting:**
```bash
uv run task format            # Format code
uv run task format-check      # Check if code is formatted (CI mode)
```

**Type Checking:**
```bash
uv run task typecheck         # Run pyright type checker
```

**Testing:**
```bash
uv run task test              # Run tests with coverage report
uv run task test-fast         # Run tests without coverage (faster)
```

**Auto-fix Everything:**
```bash
uv run task fix-all           # Auto-fix linting and formatting issues
```

**Clean up:**
```bash
uv run task clean             # Remove cache and temporary files
```

**Help:**
```bash
uv run task help              # Show all available commands
```

> **Note:** You can also use `uv run tasks.py <command>` if you prefer.

## Code Quality Standards

### Ruff Configuration
- Line length: 100 characters
- Enabled rule sets: pycodestyle, pyflakes, isort, pep8-naming, pyupgrade, flake8-bugbear, and many more
- Auto-formatting with consistent style

### Pyright Configuration
- Strict type checking mode
- Python 3.13+ type hints required
- All functions should have type annotations

### Testing
- Minimum coverage target: TBD (will be set after initial test implementation)
- Tests must pass before merging
- Use pytest fixtures for common test data

## Workflow

1. Make your changes
2. Run `uv run task fix-all` to auto-fix formatting and simple linting issues
3. Run `uv run task check-all` to ensure all checks pass
4. Commit your changes

## CI/CD

If setting up CI, use these commands in your workflow:

```bash
uv run task check-all  # Runs format check, lint, typecheck, and tests
```
