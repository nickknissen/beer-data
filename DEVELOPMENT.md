# Development Guide

## Setup

Install all dependencies including development tools:

```bash
make install
# or
uv sync --extra dev
```

## Code Quality Tools

This project uses strict code quality standards with the following tools:

- **Ruff**: Fast Python linter and formatter (strict configuration)
- **Pyright**: Static type checker in strict mode
- **Pytest**: Testing framework with coverage reporting

### Quick Commands

Run all quality checks before committing:

```bash
make check-all
```

### Individual Commands

**Linting:**
```bash
make lint              # Check for linting issues
make lint-fix          # Auto-fix linting issues
```

**Formatting:**
```bash
make format            # Format code
make format-check      # Check if code is formatted (CI mode)
```

**Type Checking:**
```bash
make typecheck         # Run pyright type checker
```

**Testing:**
```bash
make test              # Run tests with coverage report
make test-fast         # Run tests without coverage (faster)
```

**Auto-fix Everything:**
```bash
make fix-all           # Auto-fix linting and formatting issues
```

**Clean up:**
```bash
make clean             # Remove cache and temporary files
```

**Help:**
```bash
make help              # Show all available commands
```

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
2. Run `make fix-all` to auto-fix formatting and simple linting issues
3. Run `make check-all` to ensure all checks pass
4. Commit your changes

## CI/CD

If setting up CI, use these commands in your workflow:

```bash
make check-all  # Runs format check, lint, typecheck, and tests
```
