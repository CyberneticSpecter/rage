"""Typer CLI registry: the `rag` command and its subcommands."""

import typer

from rage.cli.parse import parse, parse_status
from rage.cli.index import index, index_status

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
# read-page (line spec)
# screenshot-page
app.command("parse")(parse)
app.command("parse-status")(parse_status)
app.command("index")(index)
app.command("index-status")(index_status)


def main() -> None:
    """Run the `rag` CLI."""
    app()


if __name__ == "__main__":
    main()
