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

from rage.cli.common import get_mirror_parse_file, rag_guard
from rage.config import config
from rage.constants import SOURCE_DIR

_PDF_EXTENSION = ".pdf"

_conv: Converter | None = None


def _init_worker(model_dir: str, threads: int) -> None:
    from myna_ocr import Converter  # only workers ever need it

    global _conv
    _conv = Converter(model_dir, threads=threads)


def _pdf2md(file: str) -> None:
    assert _conv is not None
    out_md: list[str] = [f"SOURCE: {file}\n"]
    for index, page in _conv.convert(file):
        out_md.append(f"---Page: {index + 1}---\n")
        out_md.append(page.markdown)

    md_path = get_mirror_parse_file(file)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    # Write to a sibling temp file and rename atomically, so an interrupted
    # run never leaves a partial .md that the skip-if-parsed check would trust.
    tmp_path = md_path.with_name(md_path.name + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fp:
        fp.write("\n".join(out_md))
    os.replace(tmp_path, md_path)


def _relative_pattern(pattern: str) -> str:
    """Return `pattern` as a glob relative to `sources/`, e.g. `**/*.pdf`.

    The pattern must be rooted in `sources/` and contain no `..` component.
    """
    parts = Path(pattern).parts
    if not parts or parts[0] != Path(SOURCE_DIR).name or ".." in parts[1:]:
        msg = f"parse glob must begin with '{SOURCE_DIR}'."
        raise ValueError(msg)
    return "/".join(parts[1:]) or "*"


def _pdfs2mds(files: list[str]) -> list[str]:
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
        futures = {pool.submit(_pdf2md, f): f for f in files}
        for fut in tqdm(
            as_completed(futures), total=len(futures), desc="Markdownifying "
        ):
            try:
                fut.result()
            except Exception as e:  # one bad file must not stop the batch
                failed.append(f"{futures[fut]}: {e}")
    return failed


def parse(patterns: list[str]) -> None:
    """Parse PDFs matched by `patterns` (globs rooted in `sources/`).

    Example:
    * single pattern: `rag parse sources/*`
    * multi pattern: `rag parse sources/philosophy/* sources/science/*`

    Args:
        patterns: glob patterns rooted in sources/ defining

    Raises:
        ValueError: if working directory is not registered as a RAG directory
            (missing `.rag` file).
        ValueError: if `pattern` is not rooted in `sources/`.
        typer.Exit: with code 1 if any matched file failed to parse.

    """
    rag_guard()
    source_root = Path(SOURCE_DIR).resolve()
    # Globbing relative to the source root means matches are confined to
    # `sources/` by construction; only a symlink pointing out can escape.
    pdf_files: list[str] = []
    for pattern in patterns:
        for rel in glob.iglob(
            _relative_pattern(pattern), root_dir=source_root, recursive=True
        ):
            file = str(Path(SOURCE_DIR) / rel)
            if not Path(file).is_file() or not Path(file).resolve().is_relative_to(
                source_root
            ):
                continue
            is_pdf = file.lower().endswith(_PDF_EXTENSION)
            if (
                (not config.overwrite_parses)
                and not is_pdf
                and Path(file).with_suffix(_PDF_EXTENSION).is_file()
            ):
                # means this file is already converted as pdf and a pdf variant exist
                # We will parse that pdf variant, we can skip this file.
                continue
            if is_pdf:
                if (not config.overwrite_parses) and get_mirror_parse_file(
                    file
                ).is_file():
                    # already parsed
                    continue
                pdf_files.append(file)

    # Overlapping patterns can match the same file twice; parse it once.
    pdf_files = list(dict.fromkeys(pdf_files))
    if not pdf_files:
        typer.echo("No pattern matching files found to parse.")
        return

    fails = _pdfs2mds(pdf_files)
    if fails:
        typer.echo(f"Failures during parsing: {fails}", err=True)
        raise typer.Exit(code=1)
