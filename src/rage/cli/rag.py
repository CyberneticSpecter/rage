"""Typer CLI registry: the `rag` command and its subcommands."""

import typer

from rage.cli.guard import rag_guard
from rage.cli.index import index, index_status
from rage.cli.metadata import (
    get_retrieval_metadata,
    inject_url_source,
    read_page,
    screenshot_page,
)
from rage.cli.parse import parse, parse_status
from rage.cli.search import search

app = typer.Typer(help="RAG directory tools.")


@app.callback()
def _callback() -> None:
    """RAG directory tools."""  # forces multi-command mode (no single-command collapse)


# To add
# is_rag
# index
# index-status
# parse-status
# search mode hybrid, vector, fts, fff
app.command("inject-url")(inject_url_source)
app.command("retrieval-metadata")(get_retrieval_metadata)
app.command("read-page")(read_page)
app.command("screenshot-page")(screenshot_page)
app.command("parse")(parse)
app.command("parse-status")(parse_status)
app.command("index")(index)
app.command("index-status")(index_status)
app.command("search")(search)


def main() -> None:
    """Run the `rag` CLI."""
    rag_guard()
    app()


if __name__ == "__main__":
    main()
