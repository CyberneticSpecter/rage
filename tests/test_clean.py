from pathlib import Path

import pytest
from typer.testing import CliRunner

import rage.cli.clean as clean_mod
from rage.cli.clean import app

runner = CliRunner()


def test_parse_data_deletes_parses_and_conversions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    Path(".parses/sub").mkdir(parents=True)
    Path(".parses/sub/a.md").write_text("x")
    Path(".conversions/sub").mkdir(parents=True)
    Path(".conversions/sub/a.pdf").write_text("x")

    result = runner.invoke(app, ["parse-data"])
    assert result.exit_code == 0, result.output
    assert not Path(".parses").exists()
    assert not Path(".conversions").exists()
    assert "Removed .parses/" in result.output
    assert "Removed .conversions/" in result.output


def test_parse_data_no_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["parse-data"])
    assert result.exit_code == 0
    assert result.output == ""


def test_index_data_calls_zg_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run_zg(args: list[str]) -> int:
        calls.append(args)
        return 0

    monkeypatch.setattr(clean_mod, "run_zg", fake_run_zg)
    result = runner.invoke(app, ["index-data"])
    assert result.exit_code == 0
    assert calls == [["--index", ".parses/", "--drop"]]


def test_index_data_propagates_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run_zg(_args: list[str]) -> int:
        return 2

    monkeypatch.setattr(clean_mod, "run_zg", fake_run_zg)
    result = runner.invoke(app, ["index-data"])
    assert result.exit_code == 2
