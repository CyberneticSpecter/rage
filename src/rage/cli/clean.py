"""Clean RAG directory data."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer

from rage.constants import CONVERSION_DIR, PARSE_DIR, CITATION_DIR
from rage.zg_runner import run_zg

app = typer.Typer(help="Clean RAG directory data.")


@app.command("parse-data")
def parse_data() -> None:
    """Delete CONVERSION_DIR and PARSE_DIR completely."""
    for directory in (CONVERSION_DIR, CITATION_DIR, PARSE_DIR):
        path = Path(directory)
        if path.is_dir():
            shutil.rmtree(path)
            typer.echo(f"Removed {directory}")


@app.command("index-data")
def index_data() -> None:
    """Drop the zg index for PARSE_DIR."""
    returncode = run_zg(["--index", PARSE_DIR, "--drop"])
    if returncode != 0:
        raise typer.Exit(code=returncode)


def main() -> None:
    """Run the `rag-clean` CLI."""
    app()


if __name__ == "__main__":
    main()
