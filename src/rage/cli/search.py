"""Search the ``zg`` index of ``parses/`` and enrich hits from the mirrors.

``zg`` has no machine-readable output mode, so search runs it with
``--preview short --trace --color never`` (the only mode that emits both a
per-hit header and a JSON trace with scores) and parses just that header
plus the ``score:``/``trace:`` lines. Everything else -- source file,
conversion file, page numbers, and the preview text -- is derived from
the ``.md`` mirror itself, which ``parse`` already wrote with a
``SOURCE:`` header and ``---Page: N---`` markers.
"""

from __future__ import annotations

import contextlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Annotated, Literal

import typer

from rage.config import config
from rage.constants import PARSE_DIR, SOURCE_DIR
from rage.zg_runner import run_zg_capture

SearchMode = Literal["hybrid", "vector", "fts"]

_HEADER_RE = re.compile(r"^#(\d+) (\S+):(\d+)-(\d+)\s*$", re.MULTILINE)
_PREVIEW_LINE_RE = re.compile(r"^\s*(\d+): (.*)$")
_PAGE_RE = re.compile(r"^---Page: (\d+)---$")
_SOURCE_PREFIX = "SOURCE: "
_PREVIEW_LINES = 2


@dataclass(frozen=True)
class RawHit:
    """One hit as emitted by ``zg --preview short --trace``."""

    rank: int
    parse_path: str  # relative to parses/, as emitted by zg
    line_start: int
    line_end: int
    heading: str | None = None
    scope: str | None = None
    score: float | None = None
    route_scores: dict[str, float] = field(default_factory=dict[str, float])
    matched_start: int | None = None  # first previewed line, if any


@dataclass(frozen=True)
class SearchHit:
    """A ``zg`` hit enriched from its ``parses/`` mirror."""

    rank: int
    mode: SearchMode
    parses_path: str  # e.g. parses/philosophy/a.md
    source_path: str | None  # e.g. sources/philosophy/a.pdf
    converted_path: str | None  # e.g. conversions/philosophy/a.pdf, if converted
    line_start: int
    line_end: int
    page_start: int  # falls back to 1 when the hit precedes any ---Page--- marker
    page_end: int  # never below page_start
    heading: str | None
    scope: str | None  # nearest enclosing parent heading, as reported by zg
    score: float | None
    route_scores: dict[str, float]
    preview: list[str]

    def to_dict(self) -> dict[str, object]:
        """Return a JSON-serializable representation of this hit."""
        return asdict(self)


def _relative_pattern(pattern: str) -> str:
    """Return `pattern` as a glob relative to `sources/`, e.g. `**/*.pdf`.

    The pattern must be rooted in `sources/` and contain no `..` component.
    The same relative glob applies under `parses/` (the mirror is 1:1).
    """
    parts = Path(pattern).parts
    if not parts or parts[0] != Path(SOURCE_DIR).name or ".." in parts[1:]:
        msg = f"search glob must begin with '{SOURCE_DIR}'."
        raise ValueError(msg)
    return "/".join(parts[1:]) or "*"


def _zg_search_args(
    query: str,
    mode: SearchMode,
    patterns: list[str] | None,
) -> list[str]:
    """Build the ``zg`` argv for one indexed search of ``parses/``."""
    args = [
        f"--{mode}",
        query,
        "--limit",
        str(config.top_k),
        "--preview",
        "short",
        "--trace",
        "--color",
        "never",
        "--refresh",
        "off",
    ]
    for pattern in patterns or []:
        negated = pattern.startswith("!")
        rel = _relative_pattern(pattern[1:] if negated else pattern)
        args += ["-g", f"!{rel}" if negated else rel]
    return args


def _parse_trace(trace_text: str) -> dict[str, float]:
    """Extract per-route scores (``fts``/``vector``) from a trace JSON blob."""
    try:
        trace = json.loads(trace_text)
    except json.JSONDecodeError:
        return {}
    scores: dict[str, float] = {}
    for entry in trace.get("recall", []):
        if isinstance(entry.get("score"), (int, float)):
            scores[str(entry["path"])] = float(entry["score"])
    return scores


def _parse_block(
    rank: int, parse_path: str, line_start: int, line_end: int, block: str
) -> RawHit:
    """Parse the metadata, preview, ``score:`` and ``trace:`` lines of one hit."""
    hit = RawHit(
        rank=rank, parse_path=parse_path, line_start=line_start, line_end=line_end
    )
    values: dict[str, str] = {}
    for line in block.splitlines():
        if line.startswith("score: "):
            with contextlib.suppress(ValueError):
                hit = _replace(hit, score=float(line[len("score: ") :]))
        elif line.startswith("trace: "):
            hit = _replace(hit, route_scores=_parse_trace(line[len("trace: ") :]))
        elif match := _PREVIEW_LINE_RE.match(line):
            if hit.matched_start is None:
                hit = _replace(hit, matched_start=int(match.group(1)))
        elif ": " in line and not line.startswith(" "):
            key, value = line.split(": ", 1)
            values[key] = value
    return _replace(
        hit,
        heading=values.get("heading"),
        scope=values.get("scope"),
    )


def _replace(hit: RawHit, **changes: object) -> RawHit:
    """Return ``hit`` with ``changes`` applied (RawHit is frozen)."""
    return RawHit(**{**asdict(hit), **changes})  # type: ignore[arg-type]


def parse_zg_output(text: str) -> list[RawHit]:
    """Parse ``zg --preview short --trace`` stdout into raw hits.

    ``No matches.`` (and any other header-less output) yields an empty list;
    ``zg`` exits 0 in that case, so the caller must not rely on exit codes.
    """
    headers = list(_HEADER_RE.finditer(text))
    hits: list[RawHit] = []
    for index, header in enumerate(headers):
        end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        hits.append(
            _parse_block(
                int(header.group(1)),
                header.group(2),
                int(header.group(3)),
                int(header.group(4)),
                text[header.end() : end],
            )
        )
    return hits


def _parse_source_header(first_line: str) -> tuple[str | None, str | None]:
    """Parse a mirror's ``SOURCE: original=...; converted=...`` header."""
    if not first_line.startswith(_SOURCE_PREFIX):
        return None, None
    fields: dict[str, str] = {}
    for part in first_line[len(_SOURCE_PREFIX) :].split(";"):
        key, _, value = part.strip().partition("=")
        if value:
            fields[key] = value
    return fields.get("original"), fields.get("converted")


def _page_at(lines: list[str], line_number: int) -> int:
    """Page number of the last ``---Page: N---`` marker at or before `line_number`.

    Falls back to 1 when no marker precedes `line_number`, so a hit always
    has a page; ``page_end`` therefore never falls below ``page_start``.
    """
    page = 1
    for line in lines[:line_number]:
        if match := _PAGE_RE.match(line):
            page = int(match.group(1))
    return page


def _preview(lines: list[str], raw: RawHit) -> list[str]:
    """First non-empty, non-marker lines of the hit's entity.

    Starts at the matched window when known, else at the entity start.
    """
    start = raw.matched_start or raw.line_start
    preview: list[str] = []
    for line in lines[start - 1 : raw.line_end]:
        stripped = line.strip()
        if (
            stripped
            and not _PAGE_RE.match(stripped)
            and not stripped.startswith("SOURCE:")
        ):
            preview.append(stripped)
            if len(preview) >= _PREVIEW_LINES:
                break
    return preview


def _enrich(raw: RawHit, mode: SearchMode, lines: list[str]) -> SearchHit:
    """Build a :class:`SearchHit` from a raw hit and its mirror's lines."""
    source_path, converted_path = _parse_source_header(lines[0] if lines else "")
    return SearchHit(
        rank=raw.rank,
        mode=mode,
        parses_path=f"{PARSE_DIR}{raw.parse_path}",
        source_path=source_path,
        converted_path=converted_path,
        line_start=raw.line_start,
        line_end=raw.line_end,
        page_start=_page_at(lines, raw.line_start),
        page_end=_page_at(lines, raw.line_end),
        heading=raw.heading,
        scope=raw.scope,
        score=raw.score,
        route_scores=raw.route_scores,
        preview=_preview(lines, raw),
    )


def run_search(
    query: str,
    mode: SearchMode = "hybrid",
    patterns: list[str] | None = None,
) -> list[SearchHit]:
    """Search the ``zg`` index of ``parses/`` and return enriched hits.

    The result count is always ``config.top_k`` (``RAGE_TOP_K``).

    Raises:
        ValueError: if a pattern is not rooted in ``sources/``.
        RuntimeError: if ``zg`` is missing from PATH, fails, or a hit's
            mirror is missing.

    """
    result = run_zg_capture(
        _zg_search_args(query, mode, patterns),
        cwd=Path(PARSE_DIR).resolve(),
    )
    if result.returncode != 0:
        msg = f"zg search failed ({result.returncode}): {result.stderr.strip()}"
        raise RuntimeError(msg)
    cache: dict[str, list[str]] = {}
    hits: list[SearchHit] = []
    for raw in parse_zg_output(result.stdout):
        if raw.parse_path not in cache:
            mirror = Path(PARSE_DIR) / raw.parse_path
            if not mirror.is_file():
                msg = f"search hit references missing mirror: {mirror}"
                raise RuntimeError(msg)
            cache[raw.parse_path] = mirror.read_text(encoding="utf-8").splitlines()
        hits.append(_enrich(raw, mode, cache[raw.parse_path]))
    return hits


def search(
    query: str,
    mode: Annotated[SearchMode, typer.Option(help="Search mode.")] = "hybrid",
    patterns: Annotated[
        list[str] | None,
        typer.Option(
            "--pattern",
            "-g",
            help="Glob rooted in 'sources/' restricting the search "
            "(repeatable; '!' negates).",
        ),
    ] = None,
) -> list[SearchHit]:
    """Search ``parses/`` for `query` using ``zg``.

    Globs are rooted in ``sources/`` and translated 1:1 to ``parses/``.
    Each hit reports its source (and conversion, if any), page and line
    range, relevance score, and a preview, all derived from the mirror.
    The hits are echoed as a JSON array and also returned.

    Raises:
        ValueError: if working directory is not a RAG directory, or a
            pattern is not rooted in ``sources/``.
        RuntimeError: if ``zg`` is missing from PATH or the search fails.

    """
    hits = run_search(query, mode, patterns)
    typer.echo(json.dumps([hit.to_dict() for hit in hits], indent=2))
    return hits
