"""Classify source files by how they become a `.md` mirror."""

from enum import StrEnum, auto
from pathlib import Path

import filetype


class FileDecision(StrEnum):
    """How a source file becomes a `.md` mirror."""

    DIRECT = auto()  # PDF or image: myna-ocr reads it as-is
    PDF_COPY = auto()  # PDF content under a non-.pdf name: copy to a canonical .pdf
    OFFICE = auto()  # LibreOffice -> PDF
    CALIBRE = auto()  # ebook-convert -> PDF
    HTML = auto()  # blood-browser -> PDF (keeps a text layer)
    WEBP = auto()  # Pillow -> PNG
    TXT = auto()  # text: copy to the .md mirror directly
    UNSUPPORTED = auto()


_OFFICE_EXTENSIONS = {
    ".doc",
    ".docx",
    ".docm",
    ".dot",
    ".dotm",
    ".dotx",
    ".odt",
    ".ott",
    ".rtf",
    ".pages",
    ".ppt",
    ".pptx",
    ".pptm",
    ".pot",
    ".potm",
    ".potx",
    ".odp",
    ".otp",
    ".key",
    ".xls",
    ".xlsx",
    ".xlsm",
    ".xlsb",
    ".ods",
    ".ots",
}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp"}
_TEXT_EXTENSIONS = {".md", ".txt", ".rst", ".csv", ".tsv"}
_HTML_EXTENSIONS = {".html", ".htm"}
_CALIBRE_EXTENSIONS = {
    ".azw",
    ".azw1",
    ".azw3",
    ".cbr",
    ".cbz",
    ".cbc",
    ".chm",
    ".djvu",
    ".epub",
    ".fb2",
    ".kepub",
    ".lit",
    ".lrf",
    ".mobi",
    ".prc",
    ".pdb",
    ".pml",
    ".rb",
    ".snb",
    ".tcr",
}


def _ext_to_file_decision(ext: str) -> FileDecision | None:
    if ext in _TEXT_EXTENSIONS:
        return FileDecision.TXT
    if ext in _OFFICE_EXTENSIONS:
        return FileDecision.OFFICE
    if ext in _CALIBRE_EXTENSIONS:
        return FileDecision.CALIBRE
    if ext in _HTML_EXTENSIONS:
        return FileDecision.HTML
    if ext in _IMAGE_EXTENSIONS:
        return FileDecision.DIRECT
    if ext == ".webp":
        return FileDecision.WEBP
    return None


def file_classify(file: str) -> FileDecision:
    """Decide how `file` becomes a `.md` mirror.

    Precedence: `.pdf` extension (fast path, no content probe), then
    `filetype` content sniffing, then extension fallback.
    """
    suffix = Path(file).suffix.lower()
    if suffix == ".pdf":
        return FileDecision.DIRECT
    try:
        guess = filetype.guess(file)  # type: ignore[reportUnknownMemberType]
    except Exception:  # unreadable file: fall through to the extension
        guess = None
    if guess is not None:
        ext = f".{guess.extension}"
        if ext == ".pdf":
            return FileDecision.PDF_COPY
        if (decision := _ext_to_file_decision(ext)) is not None:
            return decision
        if guess.mime.startswith("image/"):  # type: ignore[reportUnknownMemberType]
            return FileDecision.DIRECT
        if guess.mime == "text/html":
            return FileDecision.HTML

    if (decision := _ext_to_file_decision(suffix)) is not None:
        return decision
    return FileDecision.UNSUPPORTED
