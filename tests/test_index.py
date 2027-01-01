import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import rage.zg_runner as zg_runner_mod
from rage.cli.main import app

runner = CliRunner()


@pytest.fixture
def _rag_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    return tmp_path


def _fake_run(
    monkeypatch: pytest.MonkeyPatch,
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
) -> dict[str, Any]:
    calls: dict[str, Any] = {}

    def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls["cmd"] = cmd
        calls["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    def fake_which(_name: str) -> str:
        return "/usr/bin/zg"

    monkeypatch.setattr(zg_runner_mod.shutil, "which", fake_which)
    monkeypatch.setattr(zg_runner_mod.subprocess, "run", fake_run)
    return calls


def test_index_no_parses_dir(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_run(monkeypatch)
    result = runner.invoke(app, ["index"])
    assert result.exit_code == 1
    assert "No parsed files exist to index." in result.output
    assert calls == {}


def test_index_prunes_stale_and_indexes(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources/sub").mkdir(parents=True)
    Path("sources/sub/a.pdf").touch()
    Path(".parses/sub").mkdir(parents=True)
    Path(".parses/sub/a.md").write_text("kept")
    Path(".parses/stale.md").write_text("stale")
    Path(".parses/notes.txt").write_text("not a mirror")
    Path(".parses/.zvec-grep").mkdir()
    Path(".parses/.zvec-grep/index").touch()
    Path(".citations/sub").mkdir(parents=True)
    Path(".citations/sub/a.pdf").write_text("kept")
    Path(".citations/stale.pdf").write_text("stale")

    calls = _fake_run(monkeypatch, stdout="indexed\n")
    result = runner.invoke(app, ["index"])
    assert result.exit_code == 0, result.output
    assert calls["cmd"] == ["zg", "--index", ".parses/"]
    assert "indexed" in result.output
    assert not Path(".parses/stale.md").exists()
    assert Path(".parses/sub/a.md").exists()
    assert Path(".parses/notes.txt").exists()
    assert Path(".parses/.zvec-grep/index").exists()
    assert not Path(".citations/stale.pdf").exists()
    assert Path(".citations/sub/a.pdf").exists()


def test_index_forwards_stderr_and_propagates_failure(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources").mkdir()
    Path("sources/a.pdf").touch()
    Path(".parses").mkdir()
    Path(".parses/a.md").write_text("x")
    _fake_run(monkeypatch, returncode=2, stdout="out\n", stderr="boom\n")
    result = runner.invoke(app, ["index"])
    assert result.exit_code == 2
    assert "out" in result.output


def test_index_missing_zg(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    Path("sources").mkdir()
    Path("sources/a.pdf").touch()
    Path(".parses").mkdir()
    Path(".parses/a.md").write_text("x")

    def fake_which(_name: str) -> None:
        return None

    monkeypatch.setattr(zg_runner_mod.shutil, "which", fake_which)
    result = runner.invoke(app, ["index"])
    assert result.exit_code != 0
    assert isinstance(result.exception, RuntimeError)
    assert "zg not found" in str(result.exception)


def test_index_status_ready(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_run(monkeypatch, stdout="  Coverage    100%\n")
    result = runner.invoke(app, ["index-status"])
    assert result.exit_code == 0, result.output
    assert calls["cmd"] == ["zg", "--status", ".parses/", "--check-ready"]
    assert "100%" in result.output


def test_index_status_not_ready_exits_nonzero(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_run(monkeypatch, returncode=1, stderr="Error: workspace index is not ready\n")
    result = runner.invoke(app, ["index-status"])
    assert result.exit_code == 1


def test_index_status_missing_zg(_rag_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_which(_name: str) -> None:
        return None

    monkeypatch.setattr(zg_runner_mod.shutil, "which", fake_which)
    result = runner.invoke(app, ["index-status"])
    assert result.exit_code != 0
    assert isinstance(result.exception, RuntimeError)
