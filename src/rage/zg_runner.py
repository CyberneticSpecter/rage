import typer
import shutil
import subprocess

def run_zg(args: list[str]) -> int:
    """Run ``zg`` with ``args``, forwarding its output via ``typer.echo``.

    Returns the ``zg`` exit code; callers decide how to propagate it.
    """
    if shutil.which("zg") is None:
        msg = "zg not found on PATH; install @zvec/zvec-grep to run `rag index`."
        raise RuntimeError(msg)
    result = subprocess.run(
        ["zg", *args],
    )
    return result.returncode
