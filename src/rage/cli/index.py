"""Index parsed Markdown files under ``parses/`` with ``zg``."""

import shutil
from pathlib import Path

import typer

from rage.constants import CONVERSION_DIR, PARSE_DIR
from rage.mirror import prune_stale_files
from rage.zg_runner import run_zg


def index() -> None:
    """Clean stale parsed/converted/citation files and creates zvec index.

    Necessary to make the RAG directory search-ready.

    Raises:
        typer.Exit: if no file to index.
        RuntimeError: if ``zg`` is missing from PATH.
        typer.Exit: with ``zg``'s exit code if indexing fails.

    """
    # cleanup
    prune_stale_files()
    # index should be called after parse
    # after parse, conversion files are not needed.
    # citation files already act as a cache for future parse.
    if (convert_dir := Path(CONVERSION_DIR)).is_dir():
        shutil.rmtree(convert_dir)
    # check existence
    no_file_err = "No parsed files exist to index."
    if not Path(PARSE_DIR).is_dir():
        typer.echo(no_file_err)
        raise typer.Exit(1)
    if len(list(Path(PARSE_DIR).rglob("*.md"))) == 0:
        typer.echo(no_file_err)
        raise typer.Exit(1)
    # index
    returncode = run_zg(["--index", PARSE_DIR])
    if returncode != 0:
        raise typer.Exit(code=returncode)


def index_status() -> None:
    """Show the zvec-index status of the RAG directory.

    Raises:
        RuntimeError: if ``zg`` is missing from PATH.
        typer.Exit: with ``zg``'s exit code if the index is not ready.

    """
    returncode = run_zg(["--status", PARSE_DIR, "--check-ready"])
    if returncode != 0:
        raise typer.Exit(code=returncode)
