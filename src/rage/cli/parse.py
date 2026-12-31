"""Batch PDF-to-Markdown parsing via myna-ocr."""

from __future__ import annotations

import glob
import multiprocessing as mp
import os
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


def _collect(patterns: list[str]) -> list[str]:
    """All files matched by `patterns`, confined to `sources/`, deduplicated."""
    source_root = Path(SOURCE_DIR).resolve()
    matched: list[str] = []
    for pattern in patterns:
        # Globbing relative to the source root means matches are confined to
        # `sources/` by construction; only a symlink pointing out can escape.
        for rel in glob.iglob(
            _relative_pattern(pattern), root_dir=source_root, recursive=True
        ):
            file = str(Path(SOURCE_DIR) / rel)
            if Path(file).is_file() and Path(file).resolve().is_relative_to(
                source_root
            ):
                matched.append(file)
    return list(dict.fromkeys(matched))


def parse(patterns: list[str]) -> None:
    """Parse files matched by `patterns` (globs rooted in `sources/`).

    Example:
    * single pattern: `rag parse "sources/*"`
    * multi pattern: `rag parse "sources/philosophy/*" "sources/science/*"`

    Args:
        patterns: glob patterns of the form "sources/<pattern>".
                  Only files inside sources/ will be considered.

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing `.rag` file).
        ValueError: if `pattern` is not rooted in `sources/`.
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
