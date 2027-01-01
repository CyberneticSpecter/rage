"""Render PDF/image pages to grayscale or RGB rasters.

This mirrors myna-ocr's rendering conventions (200 DPI, capped at 40 MP,
annotations drawn) but keeps the implementation in rage instead of relying
on myna-ocr's private ``_page_images`` helper.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Any, cast

import numpy as np
import pypdfium2 as pdfium
from numpy.typing import NDArray
from PIL import Image, ImageSequence

DPI = 200.0
MAX_PIXELS = 40_000_000.0


def is_pdf(path: str) -> bool:
    """Return whether `path` starts with the PDF signature."""
    with open(path, "rb") as fp:
        return fp.read(5) == b"%PDF-"


def _to_gray(frame: Image.Image) -> NDArray[np.uint8]:
    """Convert a Pillow image to grayscale, compositing transparency over white."""
    if frame.mode in ("RGBA", "LA", "PA") or "transparency" in frame.info:
        rgba = frame.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        gray = Image.alpha_composite(background, rgba).convert("L")
    else:
        gray = frame.convert("L")
    return np.asarray(gray, dtype=np.uint8)


def _to_color(frame: Image.Image) -> NDArray[np.uint8]:
    """Convert a Pillow image to RGB, compositing transparency over white."""
    if frame.mode in ("RGBA", "LA", "PA") or "transparency" in frame.info:
        rgba = frame.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        rgb = Image.alpha_composite(background, rgba).convert("RGB")
    else:
        rgb = frame.convert("RGB")
    return np.asarray(rgb, dtype=np.uint8)


def _image_frames(path: str, color: bool) -> Iterator[NDArray[np.uint8]]:
    """Yield grayscale or RGB frames of an image file (multi-page TIFF included)."""
    with Image.open(path) as image:
        convert = _to_color if color else _to_gray
        if getattr(image, "n_frames", 1) > 1:
            for frame in ImageSequence.Iterator(image):
                yield convert(frame)
        else:
            yield convert(image)


def _render_pdf_page(page: Any, dpi: float, color: bool) -> NDArray[np.uint8]:
    """Render one pdfium page to grayscale or RGB at `dpi`, capped by `MAX_PIXELS`."""
    size = cast(tuple[float, float], page.get_size())
    width_pt, height_pt = size
    scale = min(dpi / 72.0, math.sqrt(MAX_PIXELS / max(width_pt * height_pt, 1.0)))
    bitmap: Any = page.render(scale=scale, grayscale=not color, draw_annots=True)
    try:
        if color:
            pil = bitmap.to_pil().convert("RGB")
            arr = np.array(pil, dtype=np.uint8, copy=True)
        else:
            arr = np.array(bitmap.to_numpy(), copy=True)
            if arr.ndim == 3:
                arr = arr[..., 0]
    finally:
        bitmap.close()
    return np.ascontiguousarray(arr, dtype=np.uint8)


def _pdf_page_images(path: str, dpi: float, max_pages: int, color: bool) -> Iterator[NDArray[np.uint8]]:
    """Yield grayscale or RGB images for pages of the PDF `path`."""
    pdf = pdfium.PdfDocument(path)
    try:
        limit = min(len(pdf), max_pages) if max_pages else len(pdf)
        for index in range(limit):
            page: Any = pdf[index]
            try:
                yield _render_pdf_page(page, dpi, color)
            finally:
                page.close()
    finally:
        pdf.close()


def iter_page_images(path: str, dpi: float = DPI, max_pages: int = 0, *, color: bool = True) -> Iterator[NDArray[np.uint8]]:
    """Yield uint8 page images of `path` (PDF or image), in order.

    `max_pages` limits the number of pages (0 means all pages). With `color`
    (default), pages are RGB; with `color=False`, they are grayscale.
    """
    if is_pdf(path):
        yield from _pdf_page_images(path, dpi, max_pages, color)
        return
    frames = list(_image_frames(path, color))
    yield from frames[:max_pages] if max_pages else frames


def render_page_image(path: str, page_no: int, dpi: float = DPI, *, color: bool = True) -> NDArray[np.uint8]:
    """Return the uint8 image of the 1-indexed page `page_no`.

    Pages are RGB by default; pass `color=False` for grayscale.

    Raises:
        IndexError: if `page_no` is out of range.

    """
    if page_no < 1:
        msg = f"page {page_no} not found"
        raise IndexError(msg)
    if is_pdf(path):
        pdf = pdfium.PdfDocument(path)
        try:
            if page_no > len(pdf):
                msg = f"page {page_no} not found"
                raise IndexError(msg)
            page: Any = pdf[page_no - 1]
            try:
                return _render_pdf_page(page, dpi, color)
            finally:
                page.close()
        finally:
            pdf.close()
    frames = list(_image_frames(path, color))
    if page_no > len(frames):
        msg = f"page {page_no} not found"
        raise IndexError(msg)
    return frames[page_no - 1]
