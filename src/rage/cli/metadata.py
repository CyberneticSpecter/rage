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
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Annotated, NamedTuple

import typer

from rage.constants import PARSE_DIR
from rage.io import atomic_write
from rage.mirror import get_mirror_parse_file

_PAGE_RE = re.compile(r"^---Page: (\d+)---$")
_SOURCE_PREFIX = "SOURCE: "
_SCREENSHOT_DIRNAME = "rag-screenshots"


def _default_screenshot_dir() -> Path:
    """Return the default directory for page screenshots."""
    return Path(tempfile.gettempdir()) / _SCREENSHOT_DIRNAME


def _screenshot_path(source_file: str, page_no: int, output_dir: str | None) -> Path:
    """Return the PNG path for `page_no` of `source_file` under `output_dir`."""
    directory = Path(output_dir) if output_dir is not None else _default_screenshot_dir()
    return directory / f"{Path(source_file).stem}_p{page_no}.png"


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


def inject_url_source(
    source_file: Annotated[str, typer.Option("--source-file", help="The `sources/*` file whose mirror gets the url.")],
    url: Annotated[str, typer.Option("--url", help="Original web url to record for citation.")],
) -> None:
    r"""Inject ``url`` into the source metadata of `source_file`'s parsed counterpart.

    Use this for files downloaded from the web. Add the original web url for citation.

    Args:
        source_file: the `sources/*` file whose parsed counterpart is updated.
        url: the original web url for citation.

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


def get_retrieval_metadata(
    parse_file: Annotated[str, typer.Option("--parse-file", help="The `.parses/*` file to inspect.")],
    line_start: Annotated[int, typer.Option("--line-start", help="Starting line of the section (1-indexed).")],
    line_end: Annotated[int, typer.Option("--line-end", help="Ending line of the section (1-indexed).")],
) -> RetrievalMetadata:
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
    if original is None or converted is None:
        msg = f"SOURCE metadata in parse file ({parse_file}) is invalid."
        typer.echo(msg)
        raise typer.Exit(1)
    metadata = RetrievalMetadata(
        page_start=_page_at(lines, line_start),
        page_end=_page_at(lines, line_end),
        source_path=original,
        citation_path=converted,
        url=url,
    )
    typer.echo(json.dumps(asdict(metadata), indent=2))
    return metadata


def read_page(
    source_file: Annotated[str, typer.Option("--source-file", help="The `sources/*` file to read.")],
    page_no: Annotated[int, typer.Option("--page-no", help="Page number to read (1-indexed).")],
) -> None:
    """Echo the parsed text of source_file's page `page_no` (1-indexed).

    You can get page number metadata from `rag retrieval-metadata`
    Here, you can use the page number to read the text spanning that page.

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

    Uses the shared image renderer so screenshots match myna-ocr's rendering
    conventions without loading any OCR models -- a screenshot needs only the
    raster, not a read of it.

    Raises:
        typer.Exit: with code 1 if `input_file` is not a PDF, or if
            `page_no` is out of range.

    """
    from PIL import Image

    from rage.image_render import is_pdf, render_page_image

    if page_no < 1:
        typer.echo("page not found", err=True)
        raise typer.Exit(code=1)
    if not is_pdf(input_file):
        typer.echo(
            f"screenshot-page requires a PDF source or converted file: {input_file}",
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        gray = render_page_image(input_file, page_no)
    except IndexError:
        typer.echo("page not found", err=True)
        raise typer.Exit(code=1) from None
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(gray).save(output, format="PNG")


def screenshot_page(
    source_file: Annotated[str, typer.Option("--source-file", help="The `sources/*` file whose page to visualize.")],
    page_no: Annotated[int, typer.Option("--page-no", help="Page number to visualize (1-indexed).")],
    output_dir: Annotated[
        str | None,
        typer.Option("--output-dir", help="Directory for the PNG (default: <tempdir>/rag-screenshots, honours $TMPDIR)."),
    ] = None,
) -> None:
    """Save a PNG of page `page_no` of `source_file` and echo its absolute path.

    The saved file is `{stem}_p{page_no}.png` under `output_dir`, which defaults
    to `<tempdir>/rag-screenshots` (honouring `$TMPDIR`). For example,
    ``sources/philosophy/a.pdf`` page 3 -> ``<output_dir>/a_p3.png``.

    Any source with a pdf-converted representative can be visualized.

    Args:
        source_file: the `sources/*` file the page of which to visualize.
        page_no: the page to visualize (1-indexed).
        output_dir: the output directory to dump the png page image for visualization.
            Defaults to `<tempdir>/rag-screenshots`.

    Raises:
        typer.Exit: with code 1 if there is no pdf-converted file for the source file.

    """
    try:
        lines = _read_parse_lines(source_file)
    except FileNotFoundError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    _, converted, _ = _parse_source_header(lines[0] if lines else "")
    target = converted or str(get_mirror_parse_file(source_file))
    if not Path(target).is_file():
        typer.echo(f"pdf-converted representative file not found (screenshot not possible): {target}", err=True)
        raise typer.Exit(code=1)
    output_path = _screenshot_path(source_file, page_no, output_dir)
    _render_page_image(target, page_no, str(output_path))
    typer.echo(f"Image put in {output_path.resolve()!s}")
