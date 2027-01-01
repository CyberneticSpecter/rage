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
from typing import Any, NamedTuple, cast

import typer

from rage.constants import PARSE_DIR
from rage.io import atomic_write
from rage.mirror import get_mirror_parse_file

_PAGE_RE = re.compile(r"^---Page: (\d+)---$")
_SOURCE_PREFIX = "SOURCE: "


@dataclass(frozen=True, slots=True)
class RetrievalMetadata:
    """Retrieval Metadata."""

    page_start: int
    page_end: int
    source_path: str
    citation_path: str  # converted_path or source_path
    url: str | None  # url_path if injected in the first SOURCE: line


class SourceMetadata(NamedTuple):
    """Source Metadata."""

    source_file: str | None
    converted_file: str | None
    url: str | None


def _parse_path(source_or_parse_file: str) -> Path:
    """Resolve `source_or_parse_file` into the parse file path."""
    if source_or_parse_file.startswith(PARSE_DIR):
        return Path(source_or_parse_file)
    return get_mirror_parse_file(source_or_parse_file)


def _read_parse_lines(source_or_parse_file: str) -> list[str]:
    """Return parsed file lines."""
    parse_file = _parse_path(source_or_parse_file)
    if not parse_file.is_file():
        msg = f"no parsed file ({parse_file}) found for {source_or_parse_file}."
        raise FileNotFoundError(msg)
    return parse_file.read_text(encoding="utf-8").splitlines()


def _parse_source_header(first_line: str) -> SourceMetadata:
    """Parse a parsed file's ``SOURCE: original=...; converted=...; url=...`` header."""
    if not first_line.startswith(_SOURCE_PREFIX):
        return SourceMetadata(None, None, None)
    fields: dict[str, str] = {}
    for part in first_line[len(_SOURCE_PREFIX) :].split(";"):
        key, _, value = part.strip().partition("=")
        if value:
            fields[key.strip()] = value.strip()
    return SourceMetadata(fields.get("original"), fields.get("converted"), fields.get("url"))


def _page_at(lines: list[str], line_number: int) -> int:
    """Page number of the last ``---Page: N---`` marker at or before `line_number`."""
    for index in range(min(line_number, len(lines)) - 1, -1, -1):
        if match := _PAGE_RE.match(lines[index]):
            return int(match.group(1))
    return 1


def inject_url_source(source_file: str, url: str) -> None:
    r"""Inject ``url`` into the source metadata of `source_file`'s  parsed counterpart.

    Use this for files downloaded from the web. Add the original web url for citation.

    Raises:
        FileNotFoundError: if the parsed file counterpart does not exist.
        ValueError: if the parsed file has no ``SOURCE:`` line.

    """
    parse_file = _parse_path(source_file)
    if not parse_file.is_file():
        msg = f"no parsed file ({parse_file}) found for {source_file}."
        raise FileNotFoundError(msg)
    lines = parse_file.read_text(encoding="utf-8").splitlines(keepends=True)

    if lines and (line := lines[0]).startswith(_SOURCE_PREFIX):
        body = line.rstrip("\n")
        body = re.sub(r";\s*url=[^;]*", f"; url={url}", body, count=1) if re.search(r";\s*url=", body) else f"{body}; url={url}"
        lines[0] = f"{body}\n"
    else:
        msg = f"parse file ({parse_file}) has no SOURCE metadata to inject url."
        raise ValueError(msg)
    atomic_write(parse_file, "".join(lines))


def get_retrieval_metadata(parse_file: str, line_start: int, line_end: int) -> RetrievalMetadata:
    """Return (and echo as JSON) the metadata for `line_start`-`line_end`.

    Metadata includes:

    - page_start: the first page number where the line range begins.
    - page_end: the last page number where the line range ends.
    - source_path: the original source file to use for citation.
    - citation_path: the path for creating citation link.
    - url: the web url for citation (could be null if not download from web).

    zg search should return parsed filepath and line range for retrieved
    candidates - but that does not provide other metadata like page numbers, source data etc.

    This tools fill the gap.

    Args:
        parse_file: the .parses/* file the metadata of which is being sought after.
        line_start: the starting line of the relevant section of the parse_file.
        line_end: the ending line of the relevant section of the parse_file.

    Raises:
        ValueError: if the line range is empty or reversed.
        FileNotFoundError: if the parse file does not exist.

    """
    if line_start < 1 or line_end < line_start:
        msg = f"invalid line range: {line_start}-{line_end}"
        raise ValueError(msg)
    lines = _read_parse_lines(parse_file)
    original, converted, url = _parse_source_header(lines[0] if lines else "")
    if original is None:
        msg = f"SOURCE metadata in parse file ({parse_file}) is invalid."
        typer.echo(msg)
        raise typer.Exit(1)
    metadata = RetrievalMetadata(
        page_start=_page_at(lines, line_start),
        page_end=_page_at(lines, line_end),
        source_path=original,
        citation_path=converted or original,
        url=url,
    )
    typer.echo(json.dumps(asdict(metadata), indent=2))
    return metadata


def read_page(source_file: str, page_no: int) -> None:
    """Echo the parsed text of source_file's page `page_no` (1-indexed).

    You can get page number metadata from `rag retrieval-metadata`
    Here, you can use the page number to read the text spaning that page.

    Args:
        source_file: the `sources/*` file name to read.
        page_no: the page number to read.

    Raises:
        typer.Exit: with code 1 (and ``page not found`` on stderr) if
            `page_no` has no marker, or the parsed file does not exist.

    """
    try:
        lines = _read_parse_lines(source_file)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    marker = f"---Page: {page_no}---"
    try:
        start = lines.index(marker)
    except ValueError:
        if page_no == 1 and not any(_PAGE_RE.match(line) for line in lines):
            body = lines[1:] if lines and lines[0].startswith(_SOURCE_PREFIX) else lines
            typer.echo("\n".join(body).strip("\n"))
            return
        typer.echo("page not found", err=True)
        raise typer.Exit(code=1) from None

    end = len(lines)
    for index in range(start + 1, len(lines)):
        if _PAGE_RE.match(lines[index]):
            end = index
            break
    typer.echo("\n".join(lines[start + 1 : end]).strip("\n"))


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

    The saved output path is of the form:
    `{output_dir}/{Path(source_file).with_suffix(".png").name}`

    (e.g. ``sources/philosophy/a.pdf`` -> ``<output_dir>/a.png``).

    NOTE: if the source file is an image visualzie that file directly.
    This tool will not work for them.

    NOTE: if the source file is txt/md file, there is no image available for them
    to screenshot.

    Anything else (pdf, office files, html, epub, mobi etc.) can be visualized.

    Args:
        source_file: the `sources/*` file the page of which to visualize.
        page_no: the page to visualize (1-indexed).
        output_dir: the output directory to dump the png page image for visualization.

    Raises:
        typer.Exit: with code 1 if there is no pdf-converted file for the source file.

    """
    try:
        lines = _read_parse_lines(source_file)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    original, converted, _ = _parse_source_header(lines[0] if lines else "")
    target = converted or original or source_file
    if not Path(target).is_file():
        typer.echo(f"pdf-converted representative file not found (screenshot not possible): {target}", err=True)
        raise typer.Exit(code=1)
    output_path = Path(output_dir) / Path(source_file).with_suffix(".png").name
    _render_page_image(target, page_no, str(output_path))
