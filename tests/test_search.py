import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

import rage.cli.search as search_mod
from rage.cli.rag import app

runner = CliRunner()

TRACE_JSON = json.dumps(
    {
        "recall": [
            {"path": "fts", "score": 9.17, "rank": 1},
            {"path": "vector", "score": 0.43, "rank": 3},
            {"path": "weird", "score": "not-a-number", "rank": 1},
        ],
        "fusion": {"rank": 1, "score": 0.03},
    }
)

ZG_OUTPUT = f"""#1 philosophy/a.md:3-8
heading: Summary of the Text
heading_level: 2
scope: INTRODUCTION
  5: matched line one
  6: matched line two
  7: matched line three
  …
score: 1.1591
trace: {TRACE_JSON}

#2 philosophy/a.md:10-12
heading: Second
heading_level: 3
scope: BODY
  10: second hit line
score: 0.5
trace: not-json
"""


@pytest.fixture
def _rag_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".rag").touch()
    return tmp_path


def _write_mirror() -> None:
    mirror = Path("parses/philosophy")
    mirror.mkdir(parents=True)
    (mirror / "a.md").write_text(
        "\n".join(
            [
                "SOURCE: original=sources/philosophy/a.pdf; "
                "converted=conversions/philosophy/a.pdf",
                "",
                "---Page: 1---",
                "",
                "matched line one",
                "matched line two",
                "matched line three",
                "",
                "---Page: 2---",
                "second hit line",
                "tail",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _fake_capture(monkeypatch, *, returncode=0, stdout=ZG_OUTPUT, stderr=""):
    calls = {}

    def fake(args, *, cwd):
        calls["args"] = args
        calls["cwd"] = cwd
        return subprocess.CompletedProcess(["zg", *args], returncode, stdout, stderr)

    monkeypatch.setattr(search_mod, "run_zg_capture", fake)
    return calls


# --- pattern / argv construction -------------------------------------------


def test_relative_pattern():
    assert (
        search_mod._relative_pattern("sources/philosophy/*.pdf") == "philosophy/*.pdf"
    )
    assert search_mod._relative_pattern("sources/") == "*"
    for bad in ["*.pdf", "sources/../*.pdf", "other/*.pdf"]:
        with pytest.raises(ValueError, match="must begin with"):
            search_mod._relative_pattern(bad)


def test_zg_search_args_with_patterns():
    assert search_mod._zg_search_args(
        "cogito", "fts", ["sources/philosophy/**", "!sources/history/**"]
    ) == [
        "--fts",
        "cogito",
        "--limit",
        str(search_mod.config.top_k),
        "--preview",
        "short",
        "--trace",
        "--color",
        "never",
        "--refresh",
        "off",
        "-g",
        "philosophy/**",
        "-g",
        "!history/**",
    ]


def test_zg_search_args_no_patterns():
    assert search_mod._zg_search_args("q", "hybrid", None)[0] == "--hybrid"


# --- parsing ---------------------------------------------------------------


def test_parse_trace():
    assert search_mod._parse_trace(TRACE_JSON) == {"fts": 9.17, "vector": 0.43}
    assert search_mod._parse_trace("not-json") == {}
    assert search_mod._parse_trace("{}") == {}


def test_parse_zg_output_two_hits():
    hits = search_mod.parse_zg_output(ZG_OUTPUT)
    assert len(hits) == 2
    first, second = hits
    assert (first.rank, first.parse_path, first.line_start, first.line_end) == (
        1,
        "philosophy/a.md",
        3,
        8,
    )
    assert first.heading == "Summary of the Text"
    assert first.scope == "INTRODUCTION"
    assert first.score == 1.1591
    assert first.route_scores == {"fts": 9.17, "vector": 0.43}
    assert first.matched_start == 5
    assert second.score == 0.5
    assert second.route_scores == {}  # malformed trace degrades gracefully
    assert second.matched_start == 10


def test_parse_zg_output_no_matches():
    assert search_mod.parse_zg_output("No matches.\n") == []
    assert search_mod.parse_zg_output("") == []


def test_parse_block_bad_score():
    hit = search_mod._parse_block(1, "a.md", 1, 2, "heading: H\nscore: banana\n")
    assert hit.heading == "H"
    assert hit.score is None


# --- mirror enrichment ------------------------------------------------------


def test_parse_source_header():
    assert search_mod._parse_source_header(
        "SOURCE: original=sources/a.pdf; converted=conversions/a.pdf"
    ) == ("sources/a.pdf", "conversions/a.pdf")
    assert search_mod._parse_source_header("SOURCE: original=sources/a.md") == (
        "sources/a.md",
        None,
    )
    assert search_mod._parse_source_header("SOURCE: original=") == (None, None)
    assert search_mod._parse_source_header("# not a header") == (None, None)


def test_page_at():
    lines = ["x", "---Page: 1---", "y", "---Page: 2---", "z"]
    assert search_mod._page_at(lines, 1) == 1  # no marker yet: fall back to 1
    assert search_mod._page_at(lines, 2) == 1
    assert search_mod._page_at(lines, 5) == 2


def test_preview_falls_back_to_line_start_and_skips_markers():
    raw = search_mod.RawHit(rank=1, parse_path="a.md", line_start=1, line_end=5)
    assert search_mod._preview(
        ["---Page: 1---", "", "first", "second", "third"], raw
    ) == [
        "first",
        "second",
    ]
    assert search_mod._preview(["SOURCE: original=x", "only"], raw) == ["only"]


# --- run_search -------------------------------------------------------------


def test_run_search_enriches_from_mirror(_rag_dir, monkeypatch):
    _write_mirror()
    calls = _fake_capture(monkeypatch)
    hits = search_mod.run_search("cogito", "hybrid")
    assert calls["args"][:2] == ["--hybrid", "cogito"]
    assert calls["args"][3] == str(search_mod.config.top_k)
    assert calls["cwd"] == Path("parses").resolve()
    assert len(hits) == 2
    first = hits[0]
    assert first.parses_path == "parses/philosophy/a.md"
    assert first.source_path == "sources/philosophy/a.pdf"
    assert first.converted_path == "conversions/philosophy/a.pdf"
    assert (first.page_start, first.page_end) == (1, 1)
    assert first.preview == ["matched line one", "matched line two"]
    assert first.route_scores == {"fts": 9.17, "vector": 0.43}
    assert hits[1].preview == ["second hit line", "tail"]


def test_run_search_failure_raises(_rag_dir, monkeypatch):
    _fake_capture(monkeypatch, returncode=2, stdout="", stderr="boom\n")
    with pytest.raises(RuntimeError, match=r"failed \(2\): boom"):
        search_mod.run_search("cogito")


def test_run_search_missing_mirror_raises(_rag_dir, monkeypatch):
    _fake_capture(monkeypatch)
    with pytest.raises(RuntimeError, match="missing mirror"):
        search_mod.run_search("cogito")


def test_run_search_no_matches(_rag_dir, monkeypatch):
    _fake_capture(monkeypatch, stdout="No matches.\n")
    assert search_mod.run_search("cogito") == []


# --- CLI --------------------------------------------------------------------


def test_search_cli_echoes_json(_rag_dir, monkeypatch):
    _write_mirror()
    _fake_capture(monkeypatch)
    result = runner.invoke(app, ["search", "cogito", "--mode", "vector"])
    assert result.exit_code == 0, result.output
    hits = json.loads(result.output)
    assert hits[0]["parses_path"] == "parses/philosophy/a.md"
    assert hits[0]["source_path"] == "sources/philosophy/a.pdf"
    assert hits[0]["converted_path"] == "conversions/philosophy/a.pdf"
    assert hits[0]["page_start"] == 1
    assert "heading_level" not in hits[0]


def test_search_cli_no_matches(_rag_dir, monkeypatch):
    _fake_capture(monkeypatch, stdout="No matches.\n")
    result = runner.invoke(app, ["search", "zzz"])
    assert result.exit_code == 0
    assert json.loads(result.output) == []


def test_search_cli_rejects_bad_pattern(_rag_dir, monkeypatch):
    _fake_capture(monkeypatch)
    result = runner.invoke(app, ["search", "cogito", "-g", "*.pdf"])
    assert result.exit_code != 0
    assert "must begin with" in str(result.exception)


def test_search_returns_hits(_rag_dir, monkeypatch):
    _write_mirror()
    _fake_capture(monkeypatch)
    hits = search_mod.search("cogito", "hybrid", None)
    assert len(hits) == 2
    assert hits[0].parses_path == "parses/philosophy/a.md"
    assert hits[0].page_start == 1 and hits[0].page_end == 1
