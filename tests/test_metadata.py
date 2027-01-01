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


@pytest.mark.parametrize(
    ("command", "flags"),
    [
        ("inject-url", ["--source-file", "--url"]),
        ("retrieval-metadata", ["--parse-file", "--line-start", "--line-end"]),
        ("read-page", ["--source-file", "--page-no"]),
        ("screenshot-page", ["--source-file", "--page-no", "--output-dir"]),
    ],
)
def test_metadata_commands_expose_options(command: str, flags: list[str]) -> None:
    result = runner.invoke(app, [command, "--help"])
    assert result.exit_code == 0, result.output
    for flag in flags:
        assert flag in result.output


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


def test_inject_url_cli(_rag_dir: Path) -> None:
    result = runner.invoke(
        app,
        ["inject-url", "--source-file", "sources/philosophy/a.pdf", "--url", "https://example.org/a"],
    )
    assert result.exit_code == 0, result.output
    header = Path(".parses/philosophy/a.md").read_text(encoding="utf-8").splitlines()[0]
    assert header.endswith("; url=https://example.org/a")


def test_get_retrieval_metadata_cli(_rag_dir: Path) -> None:
    result = runner.invoke(
        app,
        ["retrieval-metadata", "--parse-file", ".parses/philosophy/a.md", "--line-start", "3", "--line-end", "8"],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {
        "page_start": 1,
        "page_end": 2,
        "source_path": "sources/philosophy/a.pdf",
        "citation_path": ".citations/philosophy/a.pdf",
        "url": None,
    }


def test_read_page(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["read-page", "--source-file", "sources/philosophy/a.pdf", "--page-no", "2"])
    assert result.exit_code == 0, result.output
    assert result.output == "second page line\ntail\n"


def test_read_page_not_found(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["read-page", "--source-file", "sources/philosophy/a.pdf", "--page-no", "3"])
    assert result.exit_code == 1
    assert "page not found" in result.output


def test_read_page_no_markers(_rag_dir: Path) -> None:
    Path(".parses/philosophy/a.md").write_text(
        "SOURCE: original=sources/philosophy/a.txt\n\nplain text\nmore",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["read-page", "--source-file", "sources/philosophy/a.pdf", "--page-no", "1"])
    assert result.exit_code == 0, result.output
    assert result.output == "plain text\nmore\n"
    result = runner.invoke(app, ["read-page", "--source-file", "sources/philosophy/a.pdf", "--page-no", "2"])
    assert result.exit_code == 1


def test_metadata_command_rejects_positional_args(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["read-page", "sources/philosophy/a.pdf", "2"])
    assert result.exit_code == 2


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
    out = Path("shots/a_p2.png")  # source stem + page number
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
    assert not Path("shots/a_p1.png").exists()


def _setup_pdf_source(source: Path, pages: int = 2) -> None:
    source.parent.mkdir(parents=True, exist_ok=True)
    _write_pdf(source, pages=pages)
    citation = Path(".citations") / source.relative_to("sources")
    citation.parent.mkdir(parents=True, exist_ok=True)
    citation.write_bytes(source.read_bytes())
    Path(".parses/philosophy/a.md").write_text(
        f"SOURCE: original={source}; converted={citation}\n\n---Page: 1---\n\nx",
        encoding="utf-8",
    )


def test_screenshot_page_cli_echoes_path(_rag_dir: Path) -> None:
    source = Path("sources/philosophy/a.pdf")
    _setup_pdf_source(source, pages=2)
    result = runner.invoke(
        app,
        ["screenshot-page", "--source-file", str(source), "--page-no", "2", "--output-dir", "shots"],
    )
    assert result.exit_code == 0, result.output
    expected = _rag_dir / "shots" / "a_p2.png"
    assert result.output.strip() == f"Image put in {expected.resolve()}"
    assert expected.is_file()


def test_screenshot_page_default_output_dir(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    tmp_root = _rag_dir / "tmp"
    tmp_root.mkdir()
    monkeypatch.setattr(metadata_mod.tempfile, "gettempdir", lambda: str(tmp_root))
    source = Path("sources/philosophy/a.pdf")
    _setup_pdf_source(source, pages=2)
    result = runner.invoke(app, ["screenshot-page", "--source-file", str(source), "--page-no", "1"])
    assert result.exit_code == 0, result.output
    expected = tmp_root / "rag-screenshots" / "a_p1.png"
    assert result.output.strip() == f"Image put in {expected.resolve()}"
    assert expected.is_file()


def test_screenshot_page_filenames_include_page_no(_rag_dir: Path) -> None:
    source = Path("sources/philosophy/a.pdf")
    _setup_pdf_source(source, pages=2)
    metadata_mod.screenshot_page(str(source), 1, "shots")
    metadata_mod.screenshot_page(str(source), 2, "shots")
    assert Path("shots/a_p1.png").is_file()
    assert Path("shots/a_p2.png").is_file()
