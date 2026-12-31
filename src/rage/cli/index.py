

from rage.cli.guard import rag_guard
import glob

from pathlib import Path

from rage.constants import PARSE_DIR, SOURCE_DIR
from rage.mirror import get_mirror_parse_file
import typer

def index() -> None:
    rag_guard()
    if not Path(PARSE_DIR).is_dir():
        typer.echo("No parsed files exist to index.")

    # parse ensures that every relevant sources/ file have a mirror counterpart in parses/
    # this step, on the other hand, ensures that no stale file exists in parses/ that is no longer mirroring any real sources/ file.
    allowed_parsed_files = {get_mirror_parse_file(file) for file in glob.iglob(str(Path(SOURCE_DIR) / "**"), recursive=True)}
    parsed_files = {file for file in glob.iglob(str(Path(PARSE_DIR) / "**"), recursive=True)}
    excess_parsed_files = parsed_files - allowed_parsed_files
    if excess_parsed_files:
        for file in excess_parsed_files:
            Path(file).unlink()

    # call zg --index on parses/ -- forward feedback in typer.echo

def index_status() -> None:
    rag_guard()
    # call zg --status --check-ready on parses/ -- forward feedback in typer.echo
