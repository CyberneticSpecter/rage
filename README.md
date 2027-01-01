# RAGE

Local-first CLI too for Retrieval Augmented Generation (for AI Agents and maybe humans).

## Why this?



## Setup

### Install

```sh
pip install rage
```

### Pre-requisites

Install `zg`. Mandatory for search (the "Retrieval" (R) in RAG) support.

#### For epub/mobi/azw and similar file support:
Install `calibre`. 

Make sure `ebook-convert` CLI is available in PATH.
The tool comes with `calibre`.

#### For office document (doc, docx, pptx etc.) support:
Install `LibreOffice`. 

#### For markdown/txt/rtf-like file support:
1. Install `pandoc`.
2. Install `typst`.

#### For support for HTML/HTM etc.
Install `blood-browser` CLI.

### Exact Versions Used in Test (Locally)


### Environmental Configurations


### Agent Integration
 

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
