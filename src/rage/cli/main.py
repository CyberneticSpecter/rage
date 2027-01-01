"""Typer CLI registry: the `rag` command and its subcommands."""

from pathlib import Path

import typer

from rage.cli.index import index, index_status
from rage.cli.metadata import (
    get_retrieval_metadata,
    inject_url_source,
    read_page,
    screenshot_page,
)
from rage.cli.parse import parse, parse_status
from rage.constants import SOURCE_DIR


def is_rag_dir() -> None:
    """Check whether the current directory is a registered RAG directory."""
    typer.echo("true" if Path(SOURCE_DIR).is_file() else "false")


app = typer.Typer(help="RAG directory tools.")


@app.callback()
def _callback() -> None:
    """RAG directory tools."""  # forces multi-command mode (no single-command collapse)


app.command("is-rag-dir")(is_rag_dir)
app.command("inject-url")(inject_url_source)
app.command("retrieval-metadata")(get_retrieval_metadata)
app.command("read-page")(read_page)
app.command("screenshot-page")(screenshot_page)
app.command("parse")(parse)
app.command("parse-status")(parse_status)
app.command("index")(index)
app.command("index-status")(index_status)


def main() -> None:
    """Run the `rag` CLI."""
    app()


if __name__ == "__main__":
    main()
