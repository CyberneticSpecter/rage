"""Index parsed Markdown files under ``parses/`` with ``zg``."""

import shutil
import subprocess
from pathlib import Path

import typer

from rage.cli.guard import rag_guard
from rage.constants import PARSE_DIR, SOURCE_DIR
from rage.mirror import get_mirror_parse_file


def _run_zg(args: list[str]) -> int:
    """Run ``zg`` with ``args``, forwarding its output via ``typer.echo``.

    Returns the ``zg`` exit code; callers decide how to propagate it.
    """
    if shutil.which("zg") is None:
        msg = "zg not found on PATH; install @zvec/zvec-grep to run `rag index`."
        raise RuntimeError(msg)
    result = subprocess.run(
        ["zg", *args], capture_output=True, text=True, errors="replace"
    )
    if result.stdout:
        typer.echo(result.stdout, nl=False)
    if result.stderr:
        typer.echo(result.stderr, err=True, nl=False)
    return result.returncode


def _prune_stale_parses() -> None:
    """Delete ``.md`` mirrors under ``parses/`` with no ``sources/`` counterpart.

    ``parse`` ensures every relevant ``sources/`` file has a mirror in
    ``parses/``; this ensures no stale mirror remains for a ``sources/``
    file that no longer exists. Only ``.md`` files are considered, so
    ``zg``'s own state (``parses/.zvec-grep/``) and any other files are
    left untouched.
    """
    allowed = {
        get_mirror_parse_file(str(source_file))
        for source_file in Path(SOURCE_DIR).rglob("*")
        if source_file.is_file()
    }
    for parsed_file in Path(PARSE_DIR).rglob("*.md"):
        if parsed_file not in allowed:
            parsed_file.unlink()


def index() -> None:
    """Prune stale parsed files, then build/update the ``zg`` index of ``parses/``.

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing ``.rag`` file).
        RuntimeError: if ``zg`` is missing from PATH.
        typer.Exit: with ``zg``'s exit code if indexing fails.

    """
    rag_guard()
    if not Path(PARSE_DIR).is_dir():
        typer.echo("No parsed files exist to index.")
        return
    _prune_stale_parses()
    returncode = _run_zg(["--index", PARSE_DIR])
    if returncode != 0:
        raise typer.Exit(code=returncode)


def index_status() -> None:
    """Show ``zg`` index status for ``parses/``, failing unless the index is ready.

    Forwards ``zg --status --check-ready`` output; exits with ``zg``'s
    exit code, so a non-ready index exits non-zero.

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing ``.rag`` file).
        RuntimeError: if ``zg`` is missing from PATH.
        typer.Exit: with ``zg``'s exit code if the index is not ready.

    """
    rag_guard()
    returncode = _run_zg(["--status", PARSE_DIR, "--check-ready"])
    if returncode != 0:
        raise typer.Exit(code=returncode)
