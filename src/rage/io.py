"""File I/O operations."""

from pathlib import Path


def atomic_write(file: str | Path, text: str):
    """Write text to a file path atomically."""
    filepath = Path(file)
    filepath.parent.mkdir(exist_ok=True, parents=True)
    tmp_path = filepath.with_name(filepath.name + ".tmp")
    tmp_path.write_text(text, encoding="utf-8")
    tmp_path.replace(filepath)
