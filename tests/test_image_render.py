from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from rage import image_render


def _write_pdf(path: Path, pages: int = 2) -> None:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(612, 792)  # type: ignore[reportUnknownMemberType]
    doc.save(str(path))  # type: ignore[reportUnknownMemberType]
    doc.close()


def test_is_pdf(tmp_path: Path) -> None:
    pdf = tmp_path / "a.pdf"
    _write_pdf(pdf, pages=1)
    image = tmp_path / "a.png"
    Image.new("L", (4, 4), 255).save(image, format="PNG")
    assert image_render.is_pdf(str(pdf))
    assert not image_render.is_pdf(str(image))


def test_iter_page_images_pdf(tmp_path: Path) -> None:
    path = tmp_path / "a.pdf"
    _write_pdf(path, pages=2)
    images = list(image_render.iter_page_images(str(path)))
    assert len(images) == 2
    for image in images:
        assert image.dtype == np.uint8
        assert image.ndim == 3
        assert image.shape == (2200, 1700, 3)
    gray = list(image_render.iter_page_images(str(path), color=False))
    assert len(gray) == 2
    assert gray[0].ndim == 2
    assert gray[0].shape == (2200, 1700)


def test_iter_page_images_pdf_max_pages(tmp_path: Path) -> None:
    path = tmp_path / "a.pdf"
    _write_pdf(path, pages=2)
    assert len(list(image_render.iter_page_images(str(path), max_pages=1))) == 1


def test_iter_page_images_image(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    Image.new("RGB", (8, 6), (10, 20, 30)).save(path, format="PNG")
    images = list(image_render.iter_page_images(str(path)))
    assert len(images) == 1
    assert images[0].shape == (6, 8, 3)
    assert images[0].dtype == np.uint8
    assert images[0][0, 0].tolist() == [10, 20, 30]


def test_iter_page_images_transparent_png(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    image = Image.new("RGBA", (2, 1))
    image.putpixel((0, 0), (0, 0, 0, 0))
    image.putpixel((1, 0), (0, 0, 0, 255))
    image.save(path, format="PNG")
    images = list(image_render.iter_page_images(str(path)))
    assert images[0].tolist() == [[[255, 255, 255], [0, 0, 0]]]


def test_iter_page_images_multipage_tiff(tmp_path: Path) -> None:
    path = tmp_path / "a.tiff"
    first = Image.new("L", (4, 3), 10)
    second = Image.new("L", (4, 3), 20)
    first.save(path, format="TIFF", save_all=True, append_images=[second])
    images = list(image_render.iter_page_images(str(path)))
    assert len(images) == 2
    assert images[0].shape == (3, 4, 3)
    assert images[1][0, 0].tolist() == [20, 20, 20]


def test_render_page_image_pdf(tmp_path: Path) -> None:
    path = tmp_path / "a.pdf"
    _write_pdf(path, pages=2)
    image = image_render.render_page_image(str(path), 2)
    assert image.shape == (2200, 1700, 3)
    gray = image_render.render_page_image(str(path), 2, color=False)
    assert gray.shape == (2200, 1700)
    with pytest.raises(IndexError, match="page 3 not found"):
        image_render.render_page_image(str(path), 3)
    with pytest.raises(IndexError, match="page 0 not found"):
        image_render.render_page_image(str(path), 0)


def test_render_page_image_image(tmp_path: Path) -> None:
    path = tmp_path / "a.png"
    Image.new("L", (5, 4), 200).save(path, format="PNG")
    image = image_render.render_page_image(str(path), 1)
    assert image.shape == (4, 5, 3)
    with pytest.raises(IndexError, match="page 2 not found"):
        image_render.render_page_image(str(path), 2)
