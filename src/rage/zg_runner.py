"""Thin wrappers around the ``zg`` CLI subprocess."""

import shutil
import subprocess


def run_zg(args: list[str]) -> int:
    """Run ``zg`` with ``args``, streaming its output directly.

    ``zg`` inherits stdout/stderr so progress and status stream to the
    terminal instead of being buffered until the process exits. Returns
    the ``zg`` exit code; callers decide how to propagate it.
    """
    if shutil.which("zg") is None:
        msg = "zg not found on PATH; install @zvec/zvec-grep to run `rag index`."
        raise RuntimeError(msg)
    result = subprocess.run(["zg", *args])
    return result.returncode
