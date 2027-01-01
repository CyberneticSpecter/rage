from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

from rage.searchable_pdf import SearchablePDF


class _Seg:
    def __init__(self, words: list[tuple[np.ndarray, str]]) -> None:
        self.quarter = 0
        self.words = words


class _Page:
    def __init__(self, width: int, height: int, segs: list[_Seg]) -> None:
        self.width = width
        self.height = height
        self.dpi = 200.0
        self.segs = segs


def _page() -> _Page:
    box = np.array([10.0, 10.0, 90.0, 30.0], dtype=np.float32)
    return _Page(100, 80, [_Seg([(box, "hello")])])


def test_searchable_pdf_grayscale(tmp_path: Path) -> None:
    image = np.full((80, 100), 200, dtype=np.uint8)
    out = tmp_path / "gray.pdf"
    writer = SearchablePDF()
    writer.add(image, _page())
    writer.save(str(out))
    data = out.read_bytes()
    assert b"/DeviceGray" in data
    assert b"/DeviceRGB" not in data
    pdf = pdfium.PdfDocument(str(out))
    assert len(pdf) == 1
    pdf.close()


def test_searchable_pdf_color(tmp_path: Path) -> None:
    image = np.full((80, 100, 3), [10, 20, 30], dtype=np.uint8)
    out = tmp_path / "color.pdf"
    writer = SearchablePDF()
    writer.add(image, _page())
    writer.save(str(out))
    data = out.read_bytes()
    assert b"/DeviceRGB" in data
    assert b"/DeviceGray" not in data
    pdf = pdfium.PdfDocument(str(out))
    assert len(pdf) == 1
    pdf.close()


def test_searchable_pdf_rgba_composited_over_white(tmp_path: Path) -> None:
    image = np.zeros((80, 100, 4), dtype=np.uint8)
    image[..., 3] = 0  # fully transparent
    out = tmp_path / "rgba.pdf"
    writer = SearchablePDF()
    writer.add(image, _page())
    writer.save(str(out))
    data = out.read_bytes()
    assert b"/DeviceRGB" in data
    pdf = pdfium.PdfDocument(str(out))
    assert len(pdf) == 1
    pdf.close()
