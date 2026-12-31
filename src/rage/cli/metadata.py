"""Metadata helpers derived from a ``parses/`` mirror.

Every mirror starts with a ``SOURCE:`` header (``original=...``,
optionally ``converted=...`` and ``url=...``) and marks its pages with
``---Page: N---`` lines, as written by :mod:`rage.cli.parse` and
:mod:`rage.convert`.  All helpers here read that mirror; none re-parse
the original file.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, cast

import typer

from rage.constants import PARSE_DIR
from rage.mirror import get_mirror_parse_file

_PAGE_RE = re.compile(r"^---Page: (\d+)---$")
_SOURCE_PREFIX = "SOURCE: "


@dataclass
class RetrievalMetadata:
    """Page range and citation info for a line range in a mirror."""

    page_start: int
    page_end: int
    source_path: str
    citation_path: str  # converted_path or source_path
    url: str | None  # url_path if injected in the first SOURCE: line


def _mirror_path(source_file: str) -> Path:
    """Resolve `source_file` (under ``sources/`` or already a mirror) to its mirror."""
    if source_file.startswith(PARSE_DIR):
        return Path(source_file)
    return get_mirror_parse_file(source_file)


def _read_mirror_lines(source_file: str) -> list[str]:
    """Return the mirror's lines, raising if the mirror does not exist."""
    mirror = _mirror_path(source_file)
    if not mirror.is_file():
        msg = f"no parsed mirror for {source_file}: {mirror}"
        raise FileNotFoundError(msg)
    return mirror.read_text(encoding="utf-8").splitlines()


def _parse_source_header(first_line: str) -> tuple[str | None, str | None, str | None]:
    """Parse a mirror's ``SOURCE: original=...; converted=...; url=...`` header."""
    if not first_line.startswith(_SOURCE_PREFIX):
        return None, None, None
    fields: dict[str, str] = {}
    for part in first_line[len(_SOURCE_PREFIX) :].split(";"):
        key, _, value = part.strip().partition("=")
        if value:
            fields[key] = value
    return fields.get("original"), fields.get("converted"), fields.get("url")


def _page_at(lines: list[str], line_number: int) -> int:
    """Page number of the last ``---Page: N---`` marker at or before `line_number`.

    Falls back to 1 when no marker precedes `line_number` (same rule as
    :func:`rage.cli.search._page_at`), so ``page_end`` never falls below
    ``page_start``.
    """
    page = 1
    for line in lines[:line_number]:
        if match := _PAGE_RE.match(line):
            page = int(match.group(1))
    return page


def inject_url_source(source_file: str, url: str) -> None:
    r"""Inject ``url`` into the first ``SOURCE:`` line of `source_file`'s mirror.

    Replaces the line's trailing newline with ``; url: {url}\n`` (or
    replaces an existing ``url=`` value, so re-injecting is idempotent).
    The rest of the mirror is left byte-for-byte unchanged.

    Raises:
        FileNotFoundError: if the mirror does not exist.
        ValueError: if the mirror has no ``SOURCE:`` line.

    """
    mirror = _mirror_path(source_file)
    if not mirror.is_file():
        msg = f"no parsed mirror for {source_file}: {mirror}"
        raise FileNotFoundError(msg)
    lines = mirror.read_text(encoding="utf-8").splitlines(keepends=True)
    for index, line in enumerate(lines):
        if not line.startswith(_SOURCE_PREFIX):
            continue
        body = line.rstrip("\n")
        if re.search(r";\s*url=", body):
            body = re.sub(r";\s*url=[^;]*", f"; url={url}", body, count=1)
        else:
            body = f"{body}; url={url}"
        lines[index] = body + "\n"
        break
    else:
        msg = f"mirror has no SOURCE: line: {mirror}"
        raise ValueError(msg)
    # Write via a sibling temp file and rename, as parse does, so an
    # interrupted run never leaves a half-written mirror.
    tmp_path = mirror.with_name(mirror.name + ".tmp")
    tmp_path.write_text("".join(lines), encoding="utf-8")
    tmp_path.replace(mirror)


def get_retrieval_metadata(
    source_file: str, line_start: int, line_end: int
) -> RetrievalMetadata:
    """Return (and echo as JSON) the metadata for `line_start`-`line_end`.

    Pages are read from the ``---Page: N---`` markers in the mirror;
    ``source_path``/``url`` come from its ``SOURCE:`` header, and
    ``citation_path`` is the ``converted=`` path when present, else the
    source path.

    Raises:
        ValueError: if the line range is empty or reversed.
        FileNotFoundError: if the mirror does not exist.

    """
    if line_start < 1 or line_end < line_start:
        msg = f"invalid line range: {line_start}-{line_end}"
        raise ValueError(msg)
    lines = _read_mirror_lines(source_file)
    original, converted, url = _parse_source_header(lines[0] if lines else "")
    source_path = original or source_file
    metadata = RetrievalMetadata(
        page_start=_page_at(lines, line_start),
        page_end=_page_at(lines, line_end),
        source_path=source_path,
        citation_path=converted or source_path,
        url=url,
    )
    typer.echo(json.dumps(asdict(metadata), indent=2))
    return metadata


def read_page(source_file: str, page_no: int) -> None:
    """Echo the text of page `page_no` (1-indexed) from the mirror.

    A page runs from its ``---Page: N---`` marker to the next marker
    (or to end of file for the last page).  A mirror with no markers
    is treated as a single page: all content except the initial
    ``SOURCE:`` line.

    Raises:
        typer.Exit: with code 1 (and ``page not found`` on stderr) if
            `page_no` has no marker, or the mirror does not exist.

    """
    try:
        lines = _read_mirror_lines(source_file)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    markers = [
        (index, int(match.group(1)))
        for index, line in enumerate(lines)
        if (match := _PAGE_RE.match(line))
    ]
    if not markers:
        if page_no == 1:
            body = lines[1:] if lines and lines[0].startswith(_SOURCE_PREFIX) else lines
            typer.echo("\n".join(body).strip("\n"))
            return
    else:
        for position, (index, number) in enumerate(markers):
            if number != page_no:
                continue
            end = (
                markers[position + 1][0] if position + 1 < len(markers) else len(lines)
            )
            typer.echo("\n".join(lines[index + 1 : end]).strip("\n"))
            return
    typer.echo("page not found", err=True)
    raise typer.Exit(code=1)


def _render_page_image(input_file: str, page_no: int, output_path: str) -> None:
    """Render page `page_no` of the PDF `input_file` to a PNG at `output_path`.

    Uses myna-ocr's own rendering conventions (``pipeline.DPI``,
    capped at ``pdfpage.MAX_PIXELS``) without loading any OCR models
    -- a screenshot needs only the raster, not a read of it.

    Raises:
        typer.Exit: with code 1 if `input_file` is not a PDF, or if
            `page_no` is out of range.

    """
    from myna_ocr import pipeline
    from myna_ocr.pdfpage import MAX_PIXELS
    from PIL import Image

    if page_no < 1:
        typer.echo("page not found", err=True)
        raise typer.Exit(code=1)
    if not pipeline.is_pdf(input_file):
        typer.echo(
            f"screenshot-page requires a PDF source or converted file: {input_file}",
            err=True,
        )
        raise typer.Exit(code=1)
    import math

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(input_file)
    try:
        if page_no > len(pdf):
            typer.echo("page not found", err=True)
            raise typer.Exit(code=1)
        page: Any = pdf[page_no - 1]
        try:
            size = cast(tuple[float, float], page.get_size())
            width_pt, height_pt = size
            scale: float = min(
                float(pipeline.DPI) / 72.0,
                math.sqrt(float(MAX_PIXELS) / max(width_pt * height_pt, 1.0)),
            )
            bitmap: Any = page.render(scale=scale, grayscale=True, draw_annots=True)
            try:
                gray = cast(Image.Image, bitmap.to_pil())
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        pdf.close()
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    gray.convert("L").save(output, format="PNG")


def screenshot_page(source_file: str, page_no: int, output_dir: str) -> None:
    """Save a PNG of page `page_no` of `source_file` under `output_dir`.

    The page is rendered from the parse-ready file named in the
    mirror's ``SOURCE:`` header (``converted=`` when present, else
    ``original=``); either file must be a PDF.  The output file is
    named after the source file's basename with a ``.png`` extension
    (e.g. ``sources/philosophy/a.pdf`` -> ``<output_dir>/a.png``).

    Raises:
        typer.Exit: with code 1 if the mirror, the parse-ready file,
            or the requested page does not exist, or the parse-ready
            file is not a PDF.

    """
    try:
        lines = _read_mirror_lines(source_file)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    original, converted, _ = _parse_source_header(lines[0] if lines else "")
    target = converted or original or source_file
    if not Path(target).is_file():
        typer.echo(f"parse-ready file not found: {target}", err=True)
        raise typer.Exit(code=1)
    output_path = Path(output_dir) / Path(source_file).with_suffix(".png").name
    _render_page_image(target, page_no, str(output_path))
