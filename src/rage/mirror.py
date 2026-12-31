from pathlib import Path

from rage.constants import CONVERSION_DIR, PARSE_DIR, SOURCE_DIR


def get_mirror_parse_file(src_file: str) -> Path:
    return Path(PARSE_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(".md")


def get_mirror_conversion_file(src_file: str, suffix: str) -> Path:
    """Mirror of `src_file` under `conversions/`, with the given suffix."""
    return Path(CONVERSION_DIR) / Path(src_file).relative_to(SOURCE_DIR).with_suffix(
        suffix
    )
