.PHONY: help setup sync test test-wheel lint fix-lint format format-check typecheck check all build publish publish-test clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: sync ## Create .venv, install dev deps, install pre-commit hooks
	uv run pre-commit install

sync: ## Sync .venv from uv.lock (create it if missing)
	uv sync

test: ## Run pytest with coverage (project .venv, editable install)
	uv run pytest

test-wheel: build ## Test the built wheel in a clean, separate venv (.venv-test)
	uv venv --clear .venv-test
	uv pip install --python .venv-test/bin/python dist/*.whl pytest
	.venv-test/bin/python -m pytest -q -o addopts='' tests/

lint: ## Ruff lint (no fixes)
	uv run ruff check .

fix-lint: ## Ruff format + safe lint auto-fixes (imports/isort, line wrapping, etc.)
	uv run ruff format .
	uv run ruff check --fix .

format: ## Ruff format + lint fixes
	uv run ruff format .
	uv run ruff check --fix .

format-check: ## Check formatting/lint without modifying files
	uv run ruff format --check .
	uv run ruff check .

typecheck: ## Pyright (strict)
	uv run pyright

check: format-check typecheck test ## Lint, typecheck, and test (no mutations)

all: fix-lint check build ## lint fixes + check + build sdist/wheel

build: ## Build sdist + wheel into dist/
	uv build

publish: build ## Upload dist/ to PyPI (UV_PUBLISH_TOKEN)
	uv publish

publish-test: build ## Upload dist/ to TestPyPI (UV_PUBLISH_TOKEN)
	uv publish --publish-url https://test.pypi.org/legacy/

clean: ## Remove build artifacts and caches
	rm -rf dist build .venv-test .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
