"""Directory mirroring operations."""

from pathlib import Path

from rage.constants import CITATION_DIR, CONVERSION_DIR, PARSE_DIR, SOURCE_DIR


def get_mirror_parse_file(src_file: str) -> Path:
    """Get the mirror PARSE_DIR file of a SOURCE_DIR file.

    PARSE_DIR is designed to mirror the filepaths in SOURCE_DIR just in markdown form.
    """
    return Path(PARSE_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(".md")


def get_mirror_citation_file(src_file: str) -> Path:
    """Get the mirror CITATION file of a SOURCE_DIR file.

    PARSE_DIR is designed to mirror the filepaths in SOURCE_DIR just in markdown form.
    """
    return Path(CITATION_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(".pdf")


def get_mirror_conversion_file(src_file: str, suffix: str) -> Path:
    """Get the mirror CONVERSION_DIR file of a SOURCE_DIR file.

    Sometimes a raw file is converted into an intermediate format before parsing.
    For instance, html is converted to pdf, and webp to png.

    CONVESION_DIR keeps the converted file mirroring the relative path from SOURCE_DIR.
    """
    return Path(CONVERSION_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(suffix)


def prune_stale_files() -> None:
    """Delete mirrors under PARSE_DIR/CITATION_DIR with no SOURCE_DIR counterpart.

    Manual changes in the SOURCE_DIR can make some parse/citation dir data stale.
    This function deletes the stale files.
    """
    sources = [str(source_file) for source_file in Path(SOURCE_DIR).rglob("*") if source_file.is_file()]
    allowed_parses = {get_mirror_parse_file(source_file) for source_file in sources}
    allowed_citations = {get_mirror_citation_file(source_file) for source_file in sources}
    for parsed_file in Path(PARSE_DIR).rglob("*.md"):
        if parsed_file not in allowed_parses:
            parsed_file.unlink()
    for citation_file in Path(CITATION_DIR).rglob("*.pdf"):
        if citation_file not in allowed_citations:
            citation_file.unlink()
