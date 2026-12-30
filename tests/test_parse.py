from pathlib import Path

import pytest
import typer

import rage.cli.parse as parse_mod


@pytest.fixture
def _rag_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    Path("sources").mkdir()
    monkeypatch.setattr(parse_mod, "rag_guard", lambda: None)
    return tmp_path


def _capture(monkeypatch, result=()):
    calls: list[list[str]] = []
    monkeypatch.setattr(
        parse_mod, "_pdfs2mds", lambda files: calls.append(list(files)) or list(result)
    )
    return calls


def test_init_worker_passes_initargs(monkeypatch):
    seen = {}

    class FakeConverter:
        def __init__(self, model_dir, threads):
            seen["model_dir"] = model_dir
            seen["threads"] = threads

    monkeypatch.setattr("myna_ocr.Converter", FakeConverter)
    parse_mod._init_worker("/models", 2)
    assert seen == {"model_dir": "/models", "threads": 2}


def test_parse_rejects_pattern_outside_sources(_rag_dir):
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["*.pdf"])
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["sources/../*.pdf"])
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["other/*.pdf"])
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["/tmp/sources/*.pdf"])
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["sources/sub/../*.pdf"])


def test_parse_collects_recursive_pdfs(_rag_dir, monkeypatch):
    Path("sources/sub").mkdir()
    Path("sources/sub/a.pdf").touch()
    Path("sources/b.pdf").touch()
    Path("sources/c.txt").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/**/*.pdf"])
    assert sorted(calls[0]) == ["sources/b.pdf", "sources/sub/a.pdf"]


def test_parse_skips_symlink_resolving_outside_sources(_rag_dir, monkeypatch, tmp_path):
    outside = tmp_path / "outside.pdf"
    outside.touch()
    Path("sources/real.pdf").touch()
    Path("sources/escape.pdf").symlink_to(outside)
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls[0] == ["sources/real.pdf"]


def test_parse_skips_already_parsed(_rag_dir, monkeypatch):
    Path("sources/a.pdf").touch()
    Path("parses").mkdir()
    Path("parses/a.md").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls == []


class _Page:
    def __init__(self, markdown):
        self.markdown = markdown


def test_pdf2md_writes_atomically(_rag_dir, monkeypatch):
    class FakeConverter:
        def convert(self, _file):
            yield 0, _Page("hello")

    monkeypatch.setattr(parse_mod, "_conv", FakeConverter())
    parse_mod._pdf2md("sources/a.pdf")
    assert Path("parses/a.md").read_text(encoding="utf-8") == (
        "SOURCE: sources/a.pdf\n\n---Page: 1---\n\nhello"
    )
    assert not list(Path("parses").glob("*.tmp"))


def test_pdf2md_leaves_no_partial_output_on_failure(_rag_dir, monkeypatch):
    class FailingConverter:
        def convert(self, _file):
            yield 0, _Page("first")
            raise RuntimeError("boom")

    monkeypatch.setattr(parse_mod, "_conv", FailingConverter())
    with pytest.raises(RuntimeError, match="boom"):
        parse_mod._pdf2md("sources/a.pdf")
    assert not Path("parses/a.md").exists()
    assert not list(Path("parses").glob("*.tmp"))


def test_parse_exits_nonzero_on_failures(_rag_dir, monkeypatch):
    Path("sources/a.pdf").touch()
    _capture(monkeypatch, result=["sources/a.pdf: boom"])
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*.pdf"])
    assert excinfo.value.exit_code == 1
