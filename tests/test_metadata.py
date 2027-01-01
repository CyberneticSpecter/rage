# pyright: reportPrivateUsage=false
import json
from pathlib import Path

import pytest
import typer
from PIL import Image
from typer.testing import CliRunner

import rage.cli.metadata as metadata_mod
from rage.cli.main import app

runner = CliRunner()

MIRROR = "\n".join(
    [
        "SOURCE: original=sources/philosophy/a.pdf; converted=.citations/philosophy/a.pdf",
        "",
        "---Page: 1---",
        "",
        "first page line",
        "",
        "---Page: 2---",
        "second page line",
        "tail",
        "",
    ]
)


@pytest.fixture
def _rag_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    mirror = Path(".parses/philosophy")
    mirror.mkdir(parents=True)
    (mirror / "a.md").write_text(MIRROR, encoding="utf-8")
    return tmp_path


def test_page_at_scans_backwards() -> None:
    lines = [
        "SOURCE: original=sources/a.pdf",
        "",
        "---Page: 1---",
        "page one",
        "---Page: 2---",
        "page two",
        "---Page: 3---",
        "page three",
    ]
    assert metadata_mod._page_at(lines, 1) == 1  # no marker yet: fallback
    assert metadata_mod._page_at(lines, 3) == 1
    assert metadata_mod._page_at(lines, 4) == 1
    assert metadata_mod._page_at(lines, 5) == 2
    assert metadata_mod._page_at(lines, 8) == 3
    assert metadata_mod._page_at(lines, 999) == 3
    assert metadata_mod._page_at([], 1) == 1


def test_inject_url_source(_rag_dir: Path) -> None:
    metadata_mod.inject_url_source("sources/philosophy/a.pdf", "https://example.org/a")
    lines = Path(".parses/philosophy/a.md").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ("SOURCE: original=sources/philosophy/a.pdf; converted=.citations/philosophy/a.pdf; url=https://example.org/a")
    assert lines[1:] == MIRROR.splitlines()[1:]
    # Re-injecting replaces the value instead of duplicating the field.
    metadata_mod.inject_url_source("sources/philosophy/a.pdf", "https://example.org/b")
    assert Path(".parses/philosophy/a.md").read_text(encoding="utf-8").splitlines()[0].endswith("; url=https://example.org/b")


def test_inject_url_source_missing_mirror(_rag_dir: Path) -> None:
    with pytest.raises(FileNotFoundError):
        metadata_mod.inject_url_source("sources/nope.pdf", "https://example.org")


def test_get_retrieval_metadata(_rag_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    metadata_mod.inject_url_source("sources/philosophy/a.pdf", "https://example.org/a")
    meta = metadata_mod.get_retrieval_metadata("sources/philosophy/a.pdf", 3, 8)
    assert (meta.page_start, meta.page_end) == (1, 2)
    assert meta.source_path == "sources/philosophy/a.pdf"
    assert meta.citation_path == ".citations/philosophy/a.pdf"
    assert meta.url == "https://example.org/a"
    assert json.loads(capsys.readouterr().out)["page_end"] == 2


def test_get_retrieval_metadata_no_url(_rag_dir: Path) -> None:
    Path(".parses/philosophy/a.md").write_text(
        "SOURCE: original=sources/philosophy/a.pdf; converted=.citations/philosophy/a.pdf\n\n---Page: 1---\n\nx",
        encoding="utf-8",
    )
    meta = metadata_mod.get_retrieval_metadata("sources/philosophy/a.pdf", 1, 4)
    assert meta.citation_path == ".citations/philosophy/a.pdf"
    assert meta.url is None


def test_read_page(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["read-page", "sources/philosophy/a.pdf", "2"])
    assert result.exit_code == 0, result.output
    assert result.output == "second page line\ntail\n"


def test_read_page_not_found(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["read-page", "sources/philosophy/a.pdf", "3"])
    assert result.exit_code == 1
    assert "page not found" in result.output


def test_read_page_no_markers(_rag_dir: Path) -> None:
    Path(".parses/philosophy/a.md").write_text(
        "SOURCE: original=sources/philosophy/a.txt\n\nplain text\nmore",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["read-page", "sources/philosophy/a.pdf", "1"])
    assert result.exit_code == 0, result.output
    assert result.output == "plain text\nmore\n"
    result = runner.invoke(app, ["read-page", "sources/philosophy/a.pdf", "2"])
    assert result.exit_code == 1


def _write_pdf(path: Path, pages: int = 1) -> None:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(612, 792)  # type: ignore[reportUnknownMemberType]
    doc.save(str(path))  # type: ignore[reportUnknownMemberType]
    doc.close()


def test_screenshot_page_pdf(_rag_dir: Path) -> None:
    source = Path("sources/philosophy/a.pdf")
    source.parent.mkdir(parents=True, exist_ok=True)
    _write_pdf(source, pages=2)
    citation = Path(".citations/philosophy/a.pdf")
    citation.parent.mkdir(parents=True, exist_ok=True)
    citation.write_bytes(source.read_bytes())
    Path(".parses/philosophy/a.md").write_text(
        "SOURCE: original=sources/philosophy/a.pdf; converted=.citations/philosophy/a.pdf\n\n---Page: 1---\n\nx",
        encoding="utf-8",
    )
    metadata_mod.screenshot_page("sources/philosophy/a.pdf", 2, "shots")
    out = Path("shots/a.png")  # source basename, .png extension
    assert out.is_file()
    with Image.open(out) as image:
        assert image.format == "PNG"
    with pytest.raises(typer.Exit) as excinfo:
        metadata_mod.screenshot_page("sources/philosophy/a.pdf", 3, "shots")
    assert excinfo.value.exit_code == 1


def test_screenshot_page_rejects_non_pdf(_rag_dir: Path) -> None:
    source = Path("sources/philosophy/a.pdf")
    source.parent.mkdir(parents=True, exist_ok=True)
    Image.new("L", (8, 6), 200).save(source, format="PNG")  # bytes are an image
    citation = Path(".citations/philosophy/a.pdf")
    citation.parent.mkdir(parents=True, exist_ok=True)
    citation.write_bytes(source.read_bytes())
    Path(".parses/philosophy/a.md").write_text(
        "SOURCE: original=sources/philosophy/a.pdf; converted=.citations/philosophy/a.pdf\n\n---Page: 1---\n\nx",
        encoding="utf-8",
    )
    with pytest.raises(typer.Exit) as excinfo:
        metadata_mod.screenshot_page("sources/philosophy/a.pdf", 1, "shots")
    assert excinfo.value.exit_code == 1
    assert not Path("shots/a.png").exists()
