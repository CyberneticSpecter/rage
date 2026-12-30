# rage

TODO: describe what `rage` does.

## Install

```sh
pip install rage
```

## Development

Requires [uv](https://docs.astral.sh/uv/) (it manages the `.venv`,
dependencies, and lockfile — no separate `venv`/`pip` setup needed).

```sh
make setup    # uv sync + pre-commit hooks
make test     # pytest with coverage
make lint     # ruff check
make typecheck # pyright (strict)
make all      # lint + typecheck + test
make build    # sdist + wheel into dist/
```

## Publishing

```sh
UV_PUBLISH_TOKEN=<pypi-token> make publish       # PyPI
UV_PUBLISH_TOKEN=<testpypi-token> make publish-test  # TestPyPI
```

Bump `__version__` in `src/rage/__init__.py` (the single source of truth;
`pyproject.toml` reads it via hatchling) before releasing.
