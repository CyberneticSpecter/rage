# pyright: reportPrivateUsage=false
import glob
import shutil
import subprocess
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any, TypeVar

import pytest
import typer

import rage.cli.parse as parse_mod
import rage.convert as convert_mod
from rage.file_classify import FileDecision, file_classify

_REAL_ZG_FILE_LIST = parse_mod._zg_file_list
_T = TypeVar("_T")


def _fake_zg_file_list(rel_patterns: list[str]) -> list[str]:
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
def _rag_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    Path("sources").mkdir()
    monkeypatch.setattr(parse_mod, "_zg_file_list", _fake_zg_file_list)
    return tmp_path


def _capture(monkeypatch: pytest.MonkeyPatch, result: Sequence[str] = ()) -> list[list[tuple[str, str]]]:
    calls: list[list[tuple[str, str]]] = []

    def fake_pdfs2mds(files: list[tuple[str, str]]) -> list[str]:
        calls.append(list(files))
        return list(result)

    monkeypatch.setattr(parse_mod, "_pdfs2mds", fake_pdfs2mds)
    return calls


def test_init_worker_passes_initargs(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeConverter:
        def __init__(self, model_dir: str, threads: int) -> None:
            seen["model_dir"] = model_dir
            seen["threads"] = threads

    monkeypatch.setattr("myna_ocr.Converter", FakeConverter)
    parse_mod._init_worker("/models", 2)
    assert seen == {"model_dir": "/models", "threads": 2}


def test_parse_rejects_pattern_outside_sources(_rag_dir: Path) -> None:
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


def test_collect_empty_patterns(_rag_dir: Path) -> None:
    assert parse_mod._collect([]) == []


def test_collect_passes_negation_through_to_zg(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()
    seen: dict[str, list[str]] = {}

    def fake(rel_patterns: list[str]) -> list[str]:
        seen["rel_patterns"] = rel_patterns
        return ["a.pdf"]

    monkeypatch.setattr(parse_mod, "_zg_file_list", fake)
    assert parse_mod._collect(["sources/**", "!sources/history/**"]) == ["sources/a.pdf"]
    assert seen["rel_patterns"] == ["**", "!history/**"]


def _fake_run(
    monkeypatch: pytest.MonkeyPatch,
    *,
    returncode: int = 0,
    stdout: bytes = b"",
    stderr: bytes = b"",
) -> dict[str, Any]:
    calls: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        calls["cmd"] = cmd
        calls["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    def fake_which(_name: str) -> str:
        return "/usr/bin/zg"

    monkeypatch.setattr(parse_mod.shutil, "which", fake_which)
    monkeypatch.setattr(parse_mod.subprocess, "run", fake_run)
    return calls


def test_zg_file_list_builds_command_and_parses_nul(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_zg_file_list_no_matches_is_empty(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    _fake_run(monkeypatch, returncode=1)
    assert parse_mod._zg_file_list(["nope/*"]) == []


def test_zg_file_list_discovery_error_raises(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)
    _fake_run(monkeypatch, returncode=2, stderr=b"boom\n")
    with pytest.raises(RuntimeError, match=r"failed \(2\): boom"):
        parse_mod._zg_file_list(["**"])


def test_zg_file_list_missing_binary(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parse_mod, "_zg_file_list", _REAL_ZG_FILE_LIST)

    def fake_which(_name: str) -> None:
        return None

    monkeypatch.setattr(parse_mod.shutil, "which", fake_which)
    with pytest.raises(RuntimeError, match="zg not found"):
        parse_mod._zg_file_list(["**"])


@pytest.mark.skipif(shutil.which("zg") is None, reason="zg not installed")
def test_parse_braces_and_negation_with_real_zg(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_parse_collects_recursive_pdfs(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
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


def test_parse_skips_symlink_resolving_outside_sources(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    outside = tmp_path / "outside.pdf"
    outside.touch()
    Path("sources/real.pdf").touch()
    Path("sources/escape.pdf").symlink_to(outside)
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls[0] == [("sources/real.pdf", "sources/real.pdf")]


def test_parse_collects_images_as_direct(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/pic.png").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*"])
    assert calls[0] == [("sources/pic.png", "sources/pic.png")]


def test_classify_precedence(_rag_dir: Path) -> None:
    Path("sources/real.pdf").write_bytes(b"%PDF-1.7")
    Path("sources/disguised.bin").write_bytes(b"%PDF-1.7")
    Path("sources/pic.png").touch()
    Path("sources/doc.docx").touch()
    Path("sources/book.epub").touch()
    Path("sources/page.html").touch()
    Path("sources/notes.md").touch()
    Path("sources/notes.txt").touch()
    Path("sources/notes.rst").touch()
    Path("sources/blob.xyz").touch()
    assert file_classify("sources/real.pdf") == FileDecision.DIRECT
    assert file_classify("sources/disguised.bin") == FileDecision.DIRECT
    assert file_classify("sources/pic.png") == FileDecision.DIRECT
    assert file_classify("sources/doc.docx") == FileDecision.OFFICE
    assert file_classify("sources/book.epub") == FileDecision.CALIBRE
    assert file_classify("sources/page.html") == FileDecision.HTML
    assert file_classify("sources/notes.md") == FileDecision.PANDOC
    assert file_classify("sources/notes.txt") == FileDecision.PANDOC
    assert file_classify("sources/notes.rst") == FileDecision.PANDOC
    assert file_classify("sources/blob.xyz") == FileDecision.UNSUPPORTED


def test_parse_converts_text_with_pandoc(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/notes.txt").write_text("hello text", encoding="utf-8")
    converted_jobs: list[tuple[str, str]] = []

    def fake_pandoc(jobs: list[tuple[str, str]]) -> list[str]:
        converted_jobs.extend(jobs)
        for _input, output in jobs:
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            Path(output).touch()
        return []

    def fake_which(_tool: str) -> str:
        return "/bin/true"

    monkeypatch.setattr("shutil.which", fake_which)
    monkeypatch.setattr(convert_mod, "pandoc_to_pdf", fake_pandoc)
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*"])
    assert converted_jobs == [("sources/notes.txt", ".conversions/notes.pdf")]
    assert calls[0] == [(".conversions/notes.pdf", "sources/notes.txt")]


def test_parse_reports_unsupported(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/blob.xyz").touch()
    _capture(monkeypatch)
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*"])
    assert excinfo.value.exit_code == 1


def test_conversion_cache_checked_independently(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # .parses/ mirror exists but .conversions/ does not: conversion is still
    # regenerated, while the parse stage skips the file.
    Path("sources/doc.docx").touch()
    Path(".parses").mkdir()
    Path(".parses/doc.md").touch()
    converted: list[tuple[str, str]] = []

    def fake_office(jobs: list[tuple[str, str]]) -> list[str]:
        converted.extend(jobs)
        for _input, output in jobs:
            Path(output).parent.mkdir(parents=True, exist_ok=True)
            Path(output).touch()
        return []

    def fake_pdfs2mds(_files: list[tuple[str, str]]) -> list[str]:
        return []

    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fake_office)
    monkeypatch.setattr(parse_mod, "_pdfs2mds", fake_pdfs2mds)
    parse_mod.parse(["sources/*"])
    assert converted == [("sources/doc.docx", ".conversions/doc.pdf")]


def test_conversion_cache_reused(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/doc.docx").touch()
    Path(".conversions").mkdir()
    Path(".conversions/doc.pdf").touch()
    calls = _capture(monkeypatch)

    def fail_if_called(_jobs: list[tuple[str, str]]) -> list[str]:
        raise AssertionError("office conversion should be cached")

    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fail_if_called)
    parse_mod.parse(["sources/*"])
    assert calls[0] == [(".conversions/doc.pdf", "sources/doc.docx")]


def test_citation_cache_reused(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/doc.docx").touch()
    Path(".citations").mkdir()
    Path(".citations/doc.pdf").touch()
    calls = _capture(monkeypatch)

    def fail_if_called(_jobs: list[tuple[str, str]]) -> list[str]:
        raise AssertionError("office conversion should be cached")

    def fake_which(_tool: str) -> str:
        return "/bin/true"

    monkeypatch.setattr("shutil.which", fake_which)
    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fail_if_called)
    parse_mod.parse(["sources/*"])
    assert calls[0] == [(".citations/doc.pdf", "sources/doc.docx")]


def test_conversion_failure_does_not_abort(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/doc.docx").touch()
    Path("sources/ok.pdf").touch()
    calls = _capture(monkeypatch)

    def fake_office(_jobs: list[tuple[str, str]]) -> list[str]:
        return ["sources/doc.docx: soffice exploded"]

    monkeypatch.setattr("rage.convert.office_batch_to_pdf", fake_office)
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*"])
    assert excinfo.value.exit_code == 1
    assert calls[0] == [("sources/ok.pdf", "sources/ok.pdf")]


def test_parse_skips_already_parsed(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()
    Path(".parses").mkdir()
    Path(".parses/a.md").touch()
    Path(".citations").mkdir()
    Path(".citations/a.pdf").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls == []


def test_parse_reparses_when_citation_missing(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()
    Path(".parses").mkdir()
    Path(".parses/a.md").touch()
    calls = _capture(monkeypatch)
    parse_mod.parse(["sources/*.pdf"])
    assert calls[0] == [("sources/a.pdf", "sources/a.pdf")]


class _Page:
    def __init__(self, markdown: str) -> None:
        self.markdown = markdown


def test_pdf2md_writes_atomically(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeConverter:
        def convert(self, _file: str) -> Iterator[tuple[int, _Page]]:
            yield 0, _Page("hello")

    called: list[tuple[str, Path, list[tuple[int, _Page]]]] = []

    def fake_write(convert_file: str, citation_file: Path, pages: list[tuple[int, _Page]]) -> None:
        called.append((convert_file, citation_file, pages))
        citation_file.parent.mkdir(parents=True, exist_ok=True)
        citation_file.write_bytes(b"%PDF-1.7")

    monkeypatch.setattr(parse_mod, "_conv", FakeConverter())
    monkeypatch.setattr(parse_mod, "_write_searchable_pdf", fake_write)
    parse_mod._pdf2md("sources/a.pdf", "sources/a.pdf")
    assert Path(".parses/a.md").read_text(encoding="utf-8") == (
        "SOURCE: original=sources/a.pdf; converted=.citations/a.pdf\n\n---Page: 1---\n\nhello"
    )
    assert Path(".citations/a.pdf").read_bytes() == b"%PDF-1.7"
    assert called[0][0] == "sources/a.pdf"
    assert called[0][1] == Path(".citations/a.pdf")
    assert not list(Path(".parses").glob("*.tmp"))


def test_write_searchable_pdf_atomic(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    added: list[tuple[object, _Page]] = []
    saved_paths: list[str] = []

    class FakeSearchablePDF:
        def add(self, gray: object, page: _Page) -> None:
            added.append((gray, page))

        def save(self, path: str) -> None:
            saved_paths.append(path)
            Path(path).write_bytes(b"%PDF-1.7")

    def fake_images(_path: str) -> Iterator[object]:
        yield "img0"
        yield "img1"

    monkeypatch.setattr(parse_mod, "SearchablePDF", FakeSearchablePDF)
    monkeypatch.setattr(parse_mod, "iter_page_images", fake_images)
    pages = [(0, _Page("a")), (1, _Page("b"))]
    citation = Path(".citations/a.pdf")
    parse_mod._write_searchable_pdf("sources/a.pdf", citation, pages)
    assert citation.read_bytes() == b"%PDF-1.7"
    assert added == [("img0", pages[0][1]), ("img1", pages[1][1])]
    assert len(saved_paths) == 1
    assert saved_paths[0].endswith(".tmp")
    assert not list(Path(".citations").glob("*.tmp"))


def test_write_searchable_pdf_rejects_page_count_mismatch(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeSearchablePDF:
        def add(self, gray: object, page: object) -> None:
            pass

        def save(self, path: str) -> None:
            Path(path).write_bytes(b"%PDF-1.7")

    def fake_images(_path: str) -> Iterator[object]:
        yield "img0"

    monkeypatch.setattr(parse_mod, "SearchablePDF", FakeSearchablePDF)
    monkeypatch.setattr(parse_mod, "iter_page_images", fake_images)
    pages = [(0, _Page("a")), (1, _Page("b"))]
    with pytest.raises(ValueError, match="shorter"):
        parse_mod._write_searchable_pdf("sources/a.pdf", Path(".citations/a.pdf"), pages)
    assert not Path(".citations/a.pdf").exists()


def test_pdf2md_leaves_no_partial_output_on_failure(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FailingConverter:
        def convert(self, _file: str) -> Iterator[tuple[int, _Page]]:
            yield 0, _Page("first")
            raise RuntimeError("boom")

    monkeypatch.setattr(parse_mod, "_conv", FailingConverter())
    with pytest.raises(RuntimeError, match="boom"):
        parse_mod._pdf2md("sources/a.pdf", "sources/a.pdf")
    assert not Path(".parses/a.md").exists()
    assert not Path(".citations/a.pdf").exists()
    assert not list(Path(".parses").glob("*.tmp"))


def test_calibre_to_pdf_is_serial_and_collects_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str]] = []

    def fake_calibre_one(job: tuple[str, str]) -> None:
        seen.append(job)
        if job[0] == "b.epub":
            raise RuntimeError("segfault")

    monkeypatch.setattr(convert_mod, "_calibre_one", fake_calibre_one)
    jobs = [("a.epub", "a.pdf"), ("b.epub", "b.pdf"), ("c.epub", "c.pdf")]
    assert convert_mod.calibre_to_pdf(jobs) == ["b.epub: segfault"]
    assert seen == jobs  # in order, and the batch continued past the failure


class _FakeTqdm:
    """Records tqdm calls and yields the iterable unchanged."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def __call__(self, iterable: Iterable[_T], **kwargs: Any) -> Iterator[_T]:
        self.calls.append(kwargs)
        return iter(iterable)


def test_calibre_to_pdf_shows_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)

    def fake_calibre_one(_job: tuple[str, str]) -> None:
        pass

    monkeypatch.setattr(convert_mod, "_calibre_one", fake_calibre_one)
    convert_mod.calibre_to_pdf([("a.epub", "a.pdf")])
    assert fake.calls == [{"desc": "CALIBRE converting ", "disable": False}]


def test_pandoc_to_pdf_is_serial_and_collects_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str]] = []

    def fake_pandoc_one(job: tuple[str, str]) -> None:
        seen.append(job)
        if job[0] == "b.md":
            raise RuntimeError("typst failed")

    monkeypatch.setattr(convert_mod, "_pandoc_one", fake_pandoc_one)
    jobs = [("a.md", "a.pdf"), ("b.md", "b.pdf"), ("c.md", "c.pdf")]
    assert convert_mod.pandoc_to_pdf(jobs) == ["b.md: typst failed"]
    assert seen == jobs


def test_pandoc_to_pdf_shows_progress(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)

    def fake_pandoc_one(_job: tuple[str, str]) -> None:
        pass

    monkeypatch.setattr(convert_mod, "_pandoc_one", fake_pandoc_one)
    convert_mod.pandoc_to_pdf([("a.md", "a.pdf")])
    assert fake.calls == [{"desc": "PANDOC converting ", "disable": False}]


def test_office_batch_to_pdf_shows_progress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)

    def fake_office_one(input_files: list[str], outdir: str) -> None:
        for input_file in input_files:
            Path(outdir, Path(input_file).stem + ".pdf").touch()

    monkeypatch.setattr(convert_mod, "_office_one", fake_office_one)
    jobs = [
        ("a.docx", str(tmp_path / "a.pdf")),
        ("b.docx", str(tmp_path / "b.pdf")),
    ]
    assert convert_mod.office_batch_to_pdf(jobs) == []
    assert fake.calls == [{"desc": "Office converting ", "disable": False}]


def test_convert_html_shows_progress(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    fake = _FakeTqdm()
    monkeypatch.setattr(convert_mod, "tqdm", fake)

    def fake_which(_tool: str) -> str:
        return "/bin/true"

    monkeypatch.setattr("shutil.which", fake_which)

    def fake_html_to_pdf(_input: str, output: str) -> None:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).touch()

    monkeypatch.setattr(convert_mod, "html_to_pdf", fake_html_to_pdf)
    Path("sources").mkdir()
    Path("sources/page.html").touch()
    result = convert_mod._convert(["sources/page.html"], {"sources/page.html": FileDecision.HTML})
    assert result.converts == [(".conversions/page.pdf", "sources/page.html")]
    assert fake.calls == [{"desc": "HTML converting ", "disable": False}]


def test_parse_exits_nonzero_on_failures(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()
    _capture(monkeypatch, result=["sources/a.pdf: boom"])
    with pytest.raises(typer.Exit) as excinfo:
        parse_mod.parse(["sources/*.pdf"])
    assert excinfo.value.exit_code == 1
