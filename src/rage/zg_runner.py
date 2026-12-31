"""Thin wrappers around the ``zg`` CLI subprocess."""

import shutil
import subprocess

import typer


def run_zg(args: list[str]) -> int:
    """Run ``zg`` with ``args``, forwarding its output via ``typer.echo``.

    Returns the ``zg`` exit code; callers decide how to propagate it.
    """
    if shutil.which("zg") is None:
        msg = "zg not found on PATH; install @zvec/zvec-grep to run `rag index`."
        raise RuntimeError(msg)
    result = subprocess.run(
        ["zg", *args],
        capture_output=True,
        text=True,
    )
    if result.stdout:
        typer.echo(result.stdout, nl=False)
    if result.stderr:
        typer.echo(result.stderr, err=True, nl=False)
    return result.returncode
