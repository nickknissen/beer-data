#!/usr/bin/env python3
"""Cross-platform task runner for development commands."""

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"


def run_command(cmd: list[str], description: str) -> int:
    """Run a command and return its exit code."""
    print(f"→ {description}...")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    return result.returncode


def install() -> int:
    """Install dependencies including dev dependencies."""
    return run_command(["uv", "sync", "--extra", "dev"], "Installing dependencies")


def lint() -> int:
    """Run ruff linter (check only, no fixes)."""
    return run_command(
        ["uv", "run", "ruff", "check", "src", "tests"],
        "Running linter",
    )


def lint_fix() -> int:
    """Run ruff linter and auto-fix issues."""
    return run_command(
        ["uv", "run", "ruff", "check", "--fix", "src", "tests"],
        "Running linter with auto-fix",
    )


def format_code() -> int:
    """Format code with ruff."""
    return run_command(
        ["uv", "run", "ruff", "format", "src", "tests"],
        "Formatting code",
    )


def format_check() -> int:
    """Check if code is formatted (no changes)."""
    return run_command(
        ["uv", "run", "ruff", "format", "--check", "src", "tests"],
        "Checking code formatting",
    )


def typecheck() -> int:
    """Run pyright type checker."""
    return run_command(
        ["uv", "run", "pyright", "src"],
        "Running type checker",
    )


def test() -> int:
    """Run tests with coverage."""
    return run_command(
        [
            "uv",
            "run",
            "pytest",
            "tests",
            "-v",
            "--cov=src/beer_data_collector",
            "--cov-report=term-missing",
        ],
        "Running tests with coverage",
    )


def test_fast() -> int:
    """Run tests without coverage."""
    return run_command(
        ["uv", "run", "pytest", "tests", "-v"],
        "Running tests",
    )


def check_all() -> int:
    """Run all quality checks (format, lint, typecheck, test)."""
    checks = [
        (format_check, "Format check"),
        (lint, "Lint check"),
        (typecheck, "Type check"),
        (test_fast, "Tests"),
    ]

    print("=" * 60)
    print("Running all quality checks...")
    print("=" * 60)

    for check_func, name in checks:
        print(f"\n{'=' * 60}")
        print(f"{name}")
        print("=" * 60)
        exit_code = check_func()
        if exit_code != 0:
            print(f"\n✗ {name} failed!")
            return exit_code
        print(f"✓ {name} passed")

    print("\n" + "=" * 60)
    print("✓ All checks passed!")
    print("=" * 60)
    return 0


def fix_all() -> int:
    """Auto-fix linting issues and format code."""
    print("=" * 60)
    print("Auto-fixing all issues...")
    print("=" * 60)

    exit_code = lint_fix()
    if exit_code != 0:
        return exit_code

    exit_code = format_code()
    if exit_code != 0:
        return exit_code

    print("\n✓ All auto-fixes applied!")
    return 0


def clean() -> int:
    """Clean up cache and temporary files."""
    import shutil

    dirs_to_remove = [
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "__pycache__",
        "htmlcov",
    ]

    files_to_remove = [".coverage"]

    print("Cleaning up cache and temporary files...")

    for dir_name in dirs_to_remove:
        for path in PROJECT_ROOT.rglob(dir_name):
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                print(f"  Removed {path}")

    for file_name in files_to_remove:
        path = PROJECT_ROOT / file_name
        if path.exists():
            path.unlink()
            print(f"  Removed {path}")

    # Remove all .pyc files
    for pyc_file in PROJECT_ROOT.rglob("*.pyc"):
        pyc_file.unlink()

    print("✓ Cleanup complete!")
    return 0


def show_help() -> int:
    """Show available commands."""
    commands = {
        "install": "Install dependencies including dev dependencies",
        "lint": "Run ruff linter (check only, no fixes)",
        "lint-fix": "Run ruff linter and auto-fix issues",
        "format": "Format code with ruff",
        "format-check": "Check if code is formatted (no changes)",
        "typecheck": "Run pyright type checker",
        "test": "Run tests with coverage",
        "test-fast": "Run tests without coverage",
        "check-all": "Run all quality checks (format, lint, typecheck, test)",
        "fix-all": "Auto-fix linting issues and format code",
        "clean": "Clean up cache and temporary files",
        "help": "Show this help message",
    }

    print("\nAvailable commands:")
    print("  Usage: uv run task <command>\n")

    max_cmd_len = max(len(cmd) for cmd in commands.keys())
    for cmd, desc in commands.items():
        print(f"  {cmd:<{max_cmd_len + 2}} {desc}")

    print("\nExamples:")
    print("  uv run task check-all")
    print("  uv run task fix-all")
    print("  uv run task test")
    print("\nNote: You can also use 'uv run tasks.py <command>' if you prefer.")
    print()
    return 0


def main() -> int:
    """Main entry point."""
    commands = {
        "install": install,
        "lint": lint,
        "lint-fix": lint_fix,
        "format": format_code,
        "format-check": format_check,
        "typecheck": typecheck,
        "test": test,
        "test-fast": test_fast,
        "check-all": check_all,
        "fix-all": fix_all,
        "clean": clean,
        "help": show_help,
    }

    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        show_help()
        return 1 if len(sys.argv) >= 2 else 0

    command = sys.argv[1]
    return commands[command]()


if __name__ == "__main__":
    sys.exit(main())
