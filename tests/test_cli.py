from pathlib import Path

import pytest
from typer.testing import CliRunner

import rage.cli.parse as parse_mod
from rage.cli.main import app

runner = CliRunner()


@pytest.fixture
def _rag_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    Path("sources").mkdir()
    return tmp_path


def test_rag_help_lists_parse() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "parse" in result.output


def test_is_rag_dir_true(_rag_dir: Path) -> None:
    result = runner.invoke(app, ["is-rag-dir"])
    assert result.exit_code == 0
    assert result.output == "True\n"


def test_is_rag_dir_false(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["is-rag-dir"])
    assert result.exit_code == 0
    assert result.output == "False\n"


def test_parse_help_shows_pattern_argument() -> None:
    result = runner.invoke(app, ["parse", "--help"])
    assert result.exit_code == 0
    assert "pattern" in result.output


def test_parse_subcommand_dispatches(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()
    calls: list[list[tuple[str, str]]] = []

    def fake_pdfs2mds(files: list[tuple[str, str]]) -> list[str]:
        calls.append(list(files))
        return []

    monkeypatch.setattr(parse_mod, "_pdfs2mds", fake_pdfs2mds)
    result = runner.invoke(app, ["parse", "sources/*.pdf"])
    assert result.exit_code == 0, result.output
    assert calls == [[("sources/a.pdf", "sources/a.pdf")]]


def test_parse_subcommand_accepts_multiple_patterns(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/philosophy").mkdir()
    Path("sources/science").mkdir()
    Path("sources/philosophy/a.pdf").touch()
    Path("sources/science/b.pdf").touch()
    calls: list[list[tuple[str, str]]] = []

    def fake_pdfs2mds(files: list[tuple[str, str]]) -> list[str]:
        calls.append(list(files))
        return []

    monkeypatch.setattr(parse_mod, "_pdfs2mds", fake_pdfs2mds)
    result = runner.invoke(app, ["parse", "sources/philosophy/*", "sources/science/*"])
    assert result.exit_code == 0, result.output
    assert sorted(calls[0]) == [
        ("sources/philosophy/a.pdf", "sources/philosophy/a.pdf"),
        ("sources/science/b.pdf", "sources/science/b.pdf"),
    ]


def test_parse_subcommand_exits_1_on_failures(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/a.pdf").touch()

    def fake_pdfs2mds(_files: list[tuple[str, str]]) -> list[str]:
        return ["sources/a.pdf: boom"]

    monkeypatch.setattr(parse_mod, "_pdfs2mds", fake_pdfs2mds)
    result = runner.invoke(app, ["parse", "sources/*.pdf"])
    assert result.exit_code == 1
