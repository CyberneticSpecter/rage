"""Minimal searchable PDF writer: page raster plus an invisible text layer.

Adapted from myna-ocr's ``export.SearchablePDF`` (Apache-2.0) to support both
grayscale and RGB page images without depending on myna-ocr's private helpers.
"""

from __future__ import annotations

import unicodedata
import zlib
from io import BytesIO
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

_ADV = 500  # every glyph's advance (1/1000 em); text is stretched per word (Tz)


def _norm(box: Any) -> list[float]:
    """Return [x0, y0, x1, y1] with x0 <= x1, y0 <= y1 (RTL words may have x0 > x1)."""
    x0, y0, x1, y1 = (float(v) for v in box[:4])
    return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]


def _visual(text: str) -> str:
    """Return the word as drawn, left to right, so PDF extractors read RTL text back."""
    if not any(unicodedata.bidirectional(c) in ("R", "AL") for c in text):
        return text
    runs: list[tuple[str, bool]] = []
    current = ""
    current_rtl: bool | None = None
    for char in text:
        bidi = unicodedata.bidirectional(char)
        rtl = bidi in ("R", "AL", "NSM") or (bidi in ("ON", "CS", "WS") and current_rtl is not False)
        if current and rtl != current_rtl:
            runs.append((current, bool(current_rtl)))
            current = ""
        current += char
        current_rtl = rtl
    if current:
        runs.append((current, bool(current_rtl)))
    return "".join(chunk[::-1] if rtl else chunk for chunk, rtl in reversed(runs))


def _tounicode(codes: dict[str, int]) -> bytes:
    """Build the ToUnicode CMap so copied/searchable text is returned as Unicode."""
    pairs = sorted((cid, char) for char, cid in codes.items())
    blocks: list[str] = []
    for index in range(0, len(pairs), 100):
        part = pairs[index : index + 100]
        body = "\n".join(f"<{cid:04X}> <{char.encode('utf-16-be').hex().upper()}>" for cid, char in part)
        blocks.append(f"{len(part)} beginbfchar\n{body}\nendbfchar")
    cmap = (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + "\n".join(blocks) + "\nendcmap\n"
        "CMapName currentdict /CMap defineresource pop\nend\nend\n"
    )
    return cmap.encode("ascii")


class SearchablePDF:
    """Build a searchable PDF page by page, then save it.

    ``add(image, page, dpi=...)`` accepts a 2D grayscale or 3D RGB/RGBA array.
    RGB/RGBA page images are embedded as ``/DeviceRGB`` JPEGs; grayscale ones
    as ``/DeviceGray``. The recognized words are written as invisible text
    (render mode 3) over each word's box.
    """

    def __init__(self) -> None:
        """Initialize the writer."""
        self.objs: list[bytes] = []
        self.pages: list[int] = []
        self.codes: dict[str, int] = {}
        self._pages_id = self._add(b"")
        self._tu_id = self._add(b"")
        self.font = self._font()

    def _hex(self, text: str) -> str:
        out: list[str] = []
        for char in text:
            cid = self.codes.get(char)
            if cid is None:
                if len(self.codes) >= 0xFFFF:
                    char = "\ufffd"
                cid = self.codes.setdefault(char, len(self.codes) + 1)
            out.append(f"{cid:04X}")
        return "".join(out)

    def _add(self, body: bytes) -> int:
        self.objs.append(body)
        return len(self.objs)

    def _stream(self, dict_: str, data: bytes, compress: bool = True) -> int:
        if compress:
            data = zlib.compress(data, 6)
            dict_ += " /Filter /FlateDecode"
        return self._add(f"<< {dict_} /Length {len(data)} >>\nstream\n".encode() + data + b"\nendstream")

    def _font(self) -> int:
        desc = self._add(
            b"<< /Type /FontDescriptor /FontName /MynaInvisible /Flags 4 /FontBBox [0 -200 1000 800] "
            b"/ItalicAngle 0 /Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 >>"
        )
        cid = self._add(
            f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /MynaInvisible "
            f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
            f"/FontDescriptor {desc} 0 R /DW {_ADV} /CIDToGIDMap /Identity >>".encode()
        )
        return self._add(
            f"<< /Type /Font /Subtype /Type0 /BaseFont /MynaInvisible /Encoding /Identity-H "
            f"/DescendantFonts [{cid} 0 R] /ToUnicode {self._tu_id} 0 R >>".encode()
        )

    def add(self, image: NDArray[np.uint8], page: Any, dpi: float | None = None, jpeg_quality: int = 80) -> None:
        """Append one page: ``image`` as JPEG with ``page``'s words as invisible text."""
        dpi = float(dpi or getattr(page, "dpi", 0) or 200.0)
        height, width = int(page.height), int(page.width)
        arr = np.asarray(image)
        if arr.ndim == 2:
            pil = Image.fromarray(arr.astype(np.uint8), mode="L")
            color_space = "/DeviceGray"
        elif arr.ndim == 3 and arr.shape[2] == 3:
            pil = Image.fromarray(arr.astype(np.uint8), mode="RGB")
            color_space = "/DeviceRGB"
        elif arr.ndim == 3 and arr.shape[2] == 4:
            rgba = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
            background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            pil = Image.alpha_composite(background, rgba).convert("RGB")
            color_space = "/DeviceRGB"
        else:
            msg = f"unsupported page image shape: {arr.shape}"
            raise ValueError(msg)

        if pil.size != (width, height):
            pil = pil.resize((width, height), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        pil.save(buffer, format="JPEG", quality=jpeg_quality)
        jpeg = buffer.getvalue()
        img = self._stream(
            f"/Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace {color_space} /BitsPerComponent 8 /Filter /DCTDecode",
            jpeg,
            compress=False,
        )

        scale = 72.0 / dpi
        page_width, page_height = width * scale, height * scale
        ops = [f"q {page_width:.3f} 0 0 {page_height:.3f} 0 0 cm /Im0 Do Q", "BT 3 Tr"]
        for seg in page.segs:
            for box, raw_text in seg.words:
                text = _visual(raw_text.strip())
                if not text:
                    continue
                x0, y0, x1, y1 = _norm(box)
                quarter = int(seg.quarter) % 4 if seg.quarter >= 0 else 0
                along, across = (x1 - x0, y1 - y0) if quarter % 2 == 0 else (y1 - y0, x1 - x0)
                if along <= 0 or across <= 0:
                    continue
                font_size = max(1.0, across * 0.85 * scale)
                stretch = 100.0 * along * scale / max(len(text) * _ADV / 1000.0 * font_size, 1e-3)
                if quarter == 0:
                    ox, oy, dx, dy = x0, y1 - 0.18 * across, 1, 0
                elif quarter == 1:
                    ox, oy, dx, dy = x0 + 0.18 * across, y0, 0, 1
                elif quarter == 2:
                    ox, oy, dx, dy = x1, y0 + 0.18 * across, -1, 0
                else:
                    ox, oy, dx, dy = x1 - 0.18 * across, y1, 0, -1
                a, b = dx, -dy
                ops.append(
                    f"/F0 {font_size:.2f} Tf {stretch:.2f} Tz {a} {b} {-b} {a} "
                    f"{ox * scale:.2f} {page_height - oy * scale:.2f} Tm <{self._hex(text)}> Tj"
                )
        ops.append("ET")
        content = self._stream("", "\n".join(ops).encode("ascii"))
        self.pages.append(
            self._add(
                f"<< /Type /Page /Parent {self._pages_id} 0 R /MediaBox [0 0 {page_width:.3f} {page_height:.3f}] "
                f"/Resources << /XObject << /Im0 {img} 0 R >> /Font << /F0 {self.font} 0 R >> >> "
                f"/Contents {content} 0 R >>".encode()
            )
        )

    def save(self, path: str) -> None:
        """Write the finished PDF to ``path``."""
        kids = " ".join(f"{page_id} 0 R" for page_id in self.pages)
        objs = list(self.objs)
        objs[self._pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(self.pages)} >>".encode()
        cmap = zlib.compress(_tounicode(self.codes), 6)
        objs[self._tu_id - 1] = f"<< /Filter /FlateDecode /Length {len(cmap)} >>\nstream\n".encode() + cmap + b"\nendstream"
        objs.append(f"<< /Type /Catalog /Pages {self._pages_id} 0 R >>".encode())
        root = len(objs)
        out = bytearray(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = []
        for obj_id, obj in enumerate(objs, 1):
            offsets.append(len(out))
            out += f"{obj_id} 0 obj\n".encode() + obj + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
        out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
        out += f"trailer\n<< /Size {len(objs) + 1} /Root {root} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        with open(path, "wb") as fp:
            fp.write(out)
