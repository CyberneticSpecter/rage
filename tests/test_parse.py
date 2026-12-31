import glob
import shutil
import subprocess
from pathlib import Path

import pytest
import typer

import rage.cli.parse as parse_mod
import rage.convert as convert_mod
from rage.file_classify import FileDecision, file_classify

_REAL_ZG_FILE_LIST = parse_mod._zg_file_list


def _fake_zg_file_list(rel_patterns):
    """Glob-backed stand-in for `zg --rg --files` (simple patterns only).

    Applies include/negate rules in order, last-match-wins, like globset.
    """
    selected: dict[str, None] = {}
    for rel_pattern in rel_patterns:
        negated = rel_pattern.startswith("!")
        for hit in glob.iglob(
            rel_pattern[1:] if negated else rel_pattern,
            root_dir=Path("sources").resolve(),
            recursive=True,
        ):
            if negated:
                selected.pop(hit, None)
            else:
                selected[hit] = None
    return list(selected)


@pytest.fixture
def _rag_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    Path("sources").mkdir()
    monkeypatch.setattr(parse_mod, "rag_guard", lambda: None)
    monkeypatch.setattr(parse_mod, "_zg_file_list", _fake_zg_file_list)
    return tmp_path


def _capture(monkeypatch, result=()):
    calls: list[list[tuple[str, str]]] = []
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
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["!*.pdf"])
    with pytest.raises(ValueError, match="must begin with"):
        parse_mod.parse(["!sources/../*.pdf"])


def test_collect_empty_patterns(_rag_dir):
    assert parse_mod._collect([]) == []


def test_collect_passes_negation_through_to_zg(_rag_dir, monkeypatch):
    Path("sources/a.pdf").touch()
    seen = {}

    def fake(rel_patterns):
        seen["rel_patterns"] = rel_patterns
        return ["a.pdf"]

    monkeypatch.setattr(parse_mod, "_zg_file_list", fake)
    assert parse_mod._collect(["sources/**", "!sources/history/**"]) == [
        "sources/a.pdf"
    ]
    assert seen["rel_patterns"] == ["**", "!history/**"]


def _fake_run(monkeypatch, *, returncode=0, stdout=b"", stderr=b""):
    calls = {}

    def fake_run(cmd, **kwargs):
        calls["cmd"] = cmd
        calls["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    monkeypatch.setattr(parse_mod.shutil, "which", lambda _name: "/usr/bin/zg")
    monkeypatch.setattr(parse_mod.subprocess, "run", fake_run)
    return calls


def test_zg_file_list_builds_command_and_parses_nul(_rag_dir, monkeypatch):
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    calls = _fake_run(monkeypatch, stdout=b"./a.pdf\0sub/b.pdf\0")
    assert parse_mod._zg_file_list(["**/*.pdf", "!history/**"]) == [
        "a.pdf",
        "sub/b.pdf",
    ]
    assert calls["cmd"] == [
        "zg",
        "--rg",
        "--files",
        "-0",
        ".",
        "-g",
        "**/*.pdf",
        "-g",
        "!history/**",
    ]
    assert calls["kwargs"]["cwd"] == Path("sources").resolve()
    assert calls["kwargs"]["capture_output"] is True


def test_zg_file_list_no_matches_is_empty(_rag_dir, monkeypatch):
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    _fake_run(monkeypatch, returncode=1)
    assert parse_mod._zg_file_list(["nope/*"]) == []


def test_zg_file_list_discovery_error_raises(_rag_dir, monkeypatch):
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    _fake_run(monkeypatch, returncode=2, stderr=b"boom\n")
    with pytest.raises(RuntimeError, match=r"failed \(2\): boom"):
        parse_mod._zg_file_list(["**"])


def test_zg_file_list_missing_binary(_rag_dir, monkeypatch):
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    monkeypatch.setattr(parse_mod.shutil, "which", lambda _name: None)
    with pytest.raises(RuntimeError, match="zg not found"):
        parse_mod._zg_file_list(["**"])


@pytest.mark.skipif(shutil.which("zg") is None, reason="zg not installed")
def test_parse_braces_and_negation_with_real_zg(_rag_dir, monkeypatch):
    Path("sources/philosophy/sub").mkdir(parents=True)
    Path("sources/philosophy/a.pdf").touch()
    Path("sources/philosophy/sub/d.pdf").touch()
    Path("sources/science").mkdir()
    Path("sources/science/b.pdf").touch()
    Path("sources/history").mkdir()
    Path("sources/history/c.pdf").touch()
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/{philosophy,science}/**", "!sources/philosophy/sub/**"])
    assert sorted(calls[0]) == [
        ("sources/philosophy/a.pdf", "sources/philosophy/a.pdf"),
        ("sources/science/b.pdf", "sources/science/b.pdf"),
    ]


def test_parse_collects_recursive_pdfs(_rag_dir, monkeypatch):
    Path("sources/sub").mkdir()
    Path("sources/sub/a.pdf").touch()
    Path("sources/b.pdf").touch()
    Path("sources/c.txt").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/**/*.pdf"])
    assert sorted(calls[0]) == [
        ("sources/b.pdf", "sources/b.pdf"),
        ("sources/sub/a.pdf", "sources/sub/a.pdf"),
    ]


def test_parse_skips_symlink_resolving_outside_sources(_rag_dir, monkeypatch, tmp_path):
    outside = tmp_path / "outside.pdf"
    outside.touch()
    Path("sources/real.pdf").touch()
    Path("sources/escape.pdf").symlink_to(outside)
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls[0] == [("sources/real.pdf", "sources/real.pdf")]


def test_parse_collects_images_as_direct(_rag_dir, monkeypatch):
    Path("sources/pic.png").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*"])
    assert calls[0] == [("sources/pic.png", "sources/pic.png")]


def test_classify_precedence(_rag_dir):
    Path("sources/real.pdf").write_bytes(b"%PDF-1.7")
    Path("sources/disguised.bin").write_bytes(b"%PDF-1.7")
    Path("sources/pic.png").touch()
    Path("sources/doc.docx").touch()
    Path("sources/book.epub").touch()
    Path("sources/page.html").touch()
    Path("sources/notes.md").touch()
    Path("sources/blob.xyz").touch()
    assert file_classify("sources/real.pdf") == FileDecision.DIRECT
    assert file_classify("sources/disguised.bin") == FileDecision.PDF_COPY
    assert file_classify("sources/pic.png") == FileDecision.DIRECT
    assert file_classify("sources/doc.docx") == FileDecision.OFFICE
    assert file_classify("sources/book.epub") == FileDecision.EPUB
    assert file_classify("sources/page.html") == FileDecision.HTML
    assert file_classify("sources/notes.md") == FileDecision.TXT
    assert file_classify("sources/blob.xyz") == FileDecision.UNSUPPORTED


def test_parse_copies_text_to_md_mirror(_rag_dir, monkeypatch):
    Path("sources/notes.txt").write_text("hello text", encoding="utf-8")
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*"])
    assert Path("parses/notes.md").read_text(encoding="utf-8") == (
        "SOURCE: original=sources/notes.txt\n\n---Page: 1---\n\nhello text"
    )
    assert calls == []


def test_parse_reports_unsupported(_rag_dir, monkeypatch):
    Path("sources/blob.xyz").touch()
    _capture(monkeypatch)
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*"])
    assert excinfo.value.exit_code == 1


def test_conversion_cache_checked_independently(_rag_dir, monkeypatch):
    # parses/ mirror exists but conversions/ does not: conversion is still
    # regenerated, while the parse stage skips the file.
    Path("sources/doc.docx").touch()
    Path("parses").mkdir()
    Path("parses/doc.md").touch()
    converted = []

    def fake_office(jobs):
        converted.extend(jobs)
        for _input, output in jobs:
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            Path(output).touch()
        return []

    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fake_office)
    monkeypatch.setattr(parse_mod, "_pdfs2mds", lambda _files: [])
    parse_mod.parse(["sources/*"])
    assert converted == [("sources/doc.docx", "conversions/doc.pdf")]


def test_conversion_cache_reused(_rag_dir, monkeypatch):
    Path("sources/doc.docx").touch()
    Path("conversions").mkdir()
    Path("conversions/doc.pdf").touch()
    calls = _capture(monkeypatch)

    def fail_if_called(_jobs):
        raise AssertionError("office conversion should be cached")

    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fail_if_called)
    parse_mod.parse(["sources/*"])
    assert calls[0] == [("conversions/doc.pdf", "sources/doc.docx")]


def test_conversion_failure_does_not_abort(_rag_dir, monkeypatch):
    Path("sources/doc.docx").touch()
    Path("sources/ok.pdf").touch()
    calls = _capture(monkeypatch)
    monkeypatch.setattr(
        "rage.convert.office_batch_to_pdf",
        lambda _jobs: ["sources/doc.docx: soffice exploded"],
    )
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*"])
    assert excinfo.value.exit_code == 1
    assert calls[0] == [("sources/ok.pdf", "sources/ok.pdf")]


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
    parse_mod._pdf2md("sources/a.pdf", "sources/a.pdf")
    assert Path("parses/a.md").read_text(encoding="utf-8") == (
        "SOURCE: original=sources/a.pdf\n\n---Page: 1---\n\nhello"
    )
    assert not list(Path("parses").glob("*.tmp"))


def test_pdf2md_leaves_no_partial_output_on_failure(_rag_dir, monkeypatch):
    class FailingConverter:
        def convert(self, _file):
            yield 0, _Page("first")
            raise RuntimeError("boom")

    monkeypatch.setattr(parse_mod, "_conv", FailingConverter())
    with pytest.raises(RuntimeError, match="boom"):
        parse_mod._pdf2md("sources/a.pdf", "sources/a.pdf")
    assert not Path("parses/a.md").exists()
    assert not list(Path("parses").glob("*.tmp"))


def test_epubs_to_pdf_is_serial_and_collects_failures(monkeypatch):
    seen: list[tuple[str, str]] = []

    def fake_epub_one(job):
        seen.append(job)
        if job[0] == "b.epub":
            raise RuntimeError("segfault")

    monkeypatch.setattr(convert_mod, "_epub_one", fake_epub_one)
    jobs = [("a.epub", "a.pdf"), ("b.epub", "b.pdf"), ("c.epub", "c.pdf")]
    assert convert_mod.epubs_to_pdf(jobs) == ["b.epub: segfault"]
    assert seen == jobs  # in order, and the batch continued past the failure


class _FakeTqdm:
    """Records tqdm calls and yields the iterable unchanged."""

    def __init__(self):
        self.calls: list[dict] = []

    def __call__(self, iterable, **kwargs):
        self.calls.append(kwargs)
        return iter(iterable)


def test_epubs_to_pdf_shows_progress(monkeypatch):
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)
    monkeypatch.setattr(convert_mod, "_epub_one", lambda _job: None)
    convert_mod.epubs_to_pdf([("a.epub", "a.pdf")])
    assert fake.calls == [{"desc": "EPUB converting ", "disable": False}]


def test_office_batch_to_pdf_shows_progress(tmp_path, monkeypatch):
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)

    def fake_office_one(input_files, outdir):
        for input_file in input_files:
            Path(outdir, Path(input_file).stem + ".pdf").touch()

    monkeypatch.setattr(convert_mod, "_office_one", fake_office_one)
    jobs = [
        ("a.docx", str(tmp_path / "a.pdf")),
        ("b.docx", str(tmp_path / "b.pdf")),
    ]
    assert convert_mod.office_batch_to_pdf(jobs) == []
    assert fake.calls == [{"desc": "Office converting ", "disable": False}]


def test_convert_html_shows_progress(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)
    monkeypatch.setattr("shutil.which", lambda _tool: "/bin/true")

    def fake_html_to_pdf(_input, output):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).touch()

    monkeypatch.setattr(convert_mod, "html_to_pdf", fake_html_to_pdf)
    Path("sources").mkdir()
    Path("sources/page.html").touch()
    result = convert_mod._convert(
        ["sources/page.html"], {"sources/page.html": FileDecision.HTML}
    )
    assert result.converts == [("conversions/page.pdf", "sources/page.html")]
    assert fake.calls == [{"desc": "HTML converting ", "disable": False}]


def test_parse_exits_nonzero_on_failures(_rag_dir, monkeypatch):
    Path("sources/a.pdf").touch()
    _capture(monkeypatch, result=["sources/a.pdf: boom"])
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*.pdf"])
    assert excinfo.value.exit_code == 1
