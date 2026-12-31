"""Batch PDF-to-Markdown parsing via myna-ocr."""

from __future__ import annotations

import multiprocessing as mp
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from tqdm import tqdm

if TYPE_CHECKING:
    from myna_ocr import Converter

from rage.cli.guard import (
    rag_guard,
)
from rage.config import config
from rage.constants import SOURCE_DIR
from rage.convert import convert
from rage.mirror import (
    get_mirror_parse_file,
)

_conv: Converter | None = None


def _init_worker(model_dir: str, threads: int) -> None:
    from myna_ocr import Converter  # only workers ever need it

    global _conv
    _conv = Converter(model_dir, threads=threads)


def _pdf2md(convert_file: str, source_file: str) -> None:
    """Convert `convert_file` (a PDF/image path) to the .md mirror of `source_file`.

    The SOURCE line cites both paths when they differ (`converted=` always
    ends in `.pdf` or an image extension); `source_file` (the original under
    `sources/`) names the mirror.
    """
    assert _conv is not None
    if source_file != convert_file:
        source_data = f"SOURCE: original={source_file}; converted={convert_file}\n"
    else:
        source_data = f"SOURCE: original={source_file}\n"
    out_md: list[str] = [source_data]
    for index, page in _conv.convert(convert_file):
        out_md.append(f"---Page: {index + 1}---\n")
        out_md.append(page.markdown)

    md_path = get_mirror_parse_file(source_file)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a sibling temp file and rename atomically, so an interrupted
    # run never leaves a partial .md that the skip-if-parsed check would trust.
    tmp_path = md_path.with_name(md_path.name + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fp:
        fp.write("\n".join(out_md))
    os.replace(tmp_path, md_path)


def _pdfs2mds(files: list[tuple[str, str]]) -> list[str]:
    """Parse `(convert_file, source_file)` pairs; return failure strings."""
    model_dir = str(Path(config.ocr_model).expanduser())
    if not (Path(model_dir) / "det.onnx").is_file():
        msg = f"{model_dir}: not a model folder (no det.onnx)"
        raise ValueError(msg)
    failed: list[str] = []
    with ProcessPoolExecutor(
        max_workers=config.cores,
        mp_context=mp.get_context("spawn"),
        initializer=_init_worker,
        initargs=(model_dir, config.threads),
    ) as pool:
        futures = {
            pool.submit(_pdf2md, convert_file, source_file): (convert_file, source_file)
            for convert_file, source_file in files
        }
        for fut in tqdm(
            as_completed(futures), total=len(futures), desc="Markdownifying "
        ):
            try:
                fut.result()
            except Exception as e:  # one bad file must not stop the batch
                failed.append(f"{futures[fut][1]}: {e}")
    return failed


def _relative_pattern(pattern: str) -> str:
    """Return `pattern` as a glob relative to `sources/`, e.g. `**/*.pdf`.

    The pattern must be rooted in `sources/` and contain no `..` component.
    """
    parts = Path(pattern).parts
    if not parts or parts[0] != Path(SOURCE_DIR).name or ".." in parts[1:]:
        msg = f"parse glob must begin with '{SOURCE_DIR}'."
        raise ValueError(msg)
    return "/".join(parts[1:]) or "*"


def _zg_file_list(rel_patterns: list[str]) -> list[str]:
    """Paths (relative to `sources/`) matched by `zg --rg --files`.

    Glob semantics are exactly `zg`'s (ripgrep/globset): braces `{a,b}`,
    `**` matching zero or more directories, a leading `!` negating a glob
    with last-match-wins precedence, and slash-less globs matching a
    basename at any depth. One call carries every `-g`, so negation and
    re-inclusion compose the way they do in `zg` itself.
    """
    if shutil.which("zg") is None:
        msg = "zg not found on PATH; install @zvec/zvec-grep to run `rag parse`."
        raise RuntimeError(msg)
    cmd = ["zg", "--rg", "--files", "-0", "."]
    for rel_pattern in rel_patterns:
        cmd += ["-g", rel_pattern]
    # `cwd` makes the relative globs match against paths under `sources/`,
    # and `.` scopes discovery to it; results come back as `./<rel>`.
    result = subprocess.run(cmd, cwd=Path(SOURCE_DIR).resolve(), capture_output=True)
    if result.returncode == 1:  # zg: no files matched
        return []
    if result.returncode != 0:  # zg: 2 = discovery error
        msg = (
            f"zg --rg --files failed ({result.returncode}): "
            f"{result.stderr.decode(errors='replace').strip()}"
        )
        raise RuntimeError(msg)
    return [
        entry[2:] if entry.startswith("./") else entry
        for entry in result.stdout.decode().split("\0")
        if entry
    ]


def _collect(patterns: list[str]) -> list[str]:
    """All files matched by `patterns`, confined to `sources/`, deduplicated.

    A leading `!` negates a pattern (as in `zg -g '!...'`) and is passed
    through to `zg`, whose last-match-wins ordering decides the result.
    """
    if not patterns:
        return []
    rel_patterns: list[str] = []
    for pattern in patterns:
        negated = pattern.startswith("!")
        rel = _relative_pattern(pattern[1:] if negated else pattern)
        rel_patterns.append(f"!{rel}" if negated else rel)
    source_root = Path(SOURCE_DIR).resolve()
    matched: list[str] = []
    for rel in _zg_file_list(rel_patterns):
        file = str(Path(SOURCE_DIR) / rel)
        # ignore hidden files.
        if Path(file).name.startswith("."):
            continue
        # Only a symlink pointing out of `sources/` can escape; drop it.
        if Path(file).is_file() and Path(file).resolve().is_relative_to(source_root):
            matched.append(file)
    return list(dict.fromkeys(matched))


def parse(patterns: list[str]) -> None:
    """Parse files matched by `patterns` (globs rooted in `sources/`).

    Glob semantics are `zg`'s (ripgrep/globset): braces `{a,b}`, `**`,
    and `!`-prefixed negations with last-match-wins precedence. A slash-less
    glob such as `sources/*.pdf` matches a basename at any depth.

    Example:
    * single pattern: `rag parse "sources/*"`
    * multi pattern: `rag parse "sources/philosophy/*" "sources/science/*"`
    * braces: `rag parse "sources/{philosophy,science}/*"`
    * negation: `rag parse "sources/**" "!sources/history/**"`

    Args:
        patterns: glob patterns of the form "sources/<pattern>" (optionally
                  prefixed with `!` to negate). Only files inside sources/
                  will be considered.

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing `.rag` file).
        ValueError: if `pattern` is not rooted in `sources/`.
        RuntimeError: if `zg` is missing from PATH or `zg --rg --files` fails.
        typer.Exit: with code 1 if any file was unsupported or failed to
            convert or parse.

    """
    rag_guard()
    matched = _collect(patterns)
    if not matched:
        typer.echo("No pattern matching files found to parse.")
        return

    # convert raw files to be parse ready
    conversions = convert(matched)

    # Parse stage: the parses cache is checked here, and only here.
    to_parse = [
        (convert_file, source_file)
        for convert_file, source_file in conversions.converts
        if config.overwrite_parses or not get_mirror_parse_file(source_file).is_file()
    ]
    parse_failures = _pdfs2mds(to_parse) if to_parse else []

    error_flag = False
    if conversions.unsupported:
        typer.echo(f"Unsupported files: {conversions.unsupported}", err=True)
        error_flag = True
    if conversions.errors:
        typer.echo(f"Conversion errors: {conversions.errors}", err=True)
        error_flag = True
    if parse_failures:
        typer.echo(f"Failures during parsing: {parse_failures}", err=True)
        error_flag = True
    if error_flag:
        raise typer.Exit(code=1)


def parse_status(patterns: list[str]) -> None:
    """Check status of parsing of files matched by `patterns` (globs rooted in `sources/`).

    Glob semantics are `zg`'s (ripgrep/globset): braces `{a,b}`, `**`,
    and `!`-prefixed negations with last-match-wins precedence. A slash-less
    glob such as `sources/*.pdf` matches a basename at any depth.

    Example:
    * single pattern: `rag parse-status "sources/*"`
    * multi pattern: `rag parse-status "sources/philosophy/*" "sources/science/*"`
    * braces: `rag parse-status "sources/{philosophy,science}/*"`
    * negation: `rag parse-status "sources/**" "!sources/history/**"`

    Args:
        patterns: glob patterns of the form "sources/<pattern>" (optionally
                  prefixed with `!` to negate). Only files inside sources/
                  will be considered.

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing `.rag` file).
        ValueError: if `pattern` is not rooted in `sources/`.
        RuntimeError: if `zg` is missing from PATH or `zg --rg --files` fails.

    """
    rag_guard()
    matched = _collect(patterns)
    if not matched:
        typer.echo("No pattern matching files found to parse.")
        return
    unmirrored_files = [file for file in matched if not Path(get_mirror_parse_file(file)).is_file()]
    if unmirrored_files:
        typer.echo(f"Followed {len(unmirrored_files)}/{len(matched)} matching files are still unparsed: {unmirrored_files}.")
    else:
        typer.echo("All matching files are parsed.")
