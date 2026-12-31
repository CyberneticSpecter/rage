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
from rage.constants import RAG_REGISTER


def is_rag_dir() -> None:
    """Echo whether the current directory is a registered RAG directory."""
    typer.echo("true" if Path(RAG_REGISTER).is_file() else "false")


def rag_guard() -> None:
    """Raise if the current directory is not a registered RAG directory."""
    if not Path(RAG_REGISTER).is_file():
        msg = (
            f"rage CLI is only supported for managed RAG directories which must have "
            f"a '{RAG_REGISTER}' file. If you want to register this as a RAG directory "
            f"use `touch {RAG_REGISTER}`."
        )
        raise ValueError(msg)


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
    rag_guard()
    app()


if __name__ == "__main__":
    main()
