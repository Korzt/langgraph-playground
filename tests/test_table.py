"""The README results table: rendered from the baseline, and checked for drift."""

import pytest

from evals import gate, table

ENTRY = {
    "suite": "rag",
    "created": "2026-12-03T10:00:00+00:00",
    "git_sha": "abc1234",
    "repeats": 3,
    "model": {"provider": "ollama", "name": "qwen2.5:3b"},
    "prompts": {"rag": 1},
    "dataset": {"items": 20},
    "metrics": {"facts_present": 0.8, "faithfulness": 0.9, "steps": 2.5, "pass_rate": 0.75},
    "report_only": ["faithfulness", "steps"],
    "latency_s": 4.24,
    "device": {"placement": "cpu", "vram_share": 0.0},
}


def test_no_baseline_says_so():
    assert table.render({}, {}) == table.NO_BASELINE


def test_row_shows_model_metrics_thresholds_and_run():
    rendered = table.render({"rag": ENTRY}, {"rag": {"facts_present": 0.7, "tolerance": {}}})
    row = rendered.splitlines()[2]
    assert row.startswith("| rag | `qwen2.5:3b` | rag v1 | 20 × 3 | 0.75 |")
    assert "facts_present 0.80 (min 0.70)" in row
    assert "faithfulness 0.90 (report only)" in row
    assert "4.2 s, CPU" in row
    assert row.endswith("| 2026-12-03, `abc1234` |")


def test_retrieval_has_no_chat_model_and_suites_keep_their_order():
    retrieval = {**ENTRY, "suite": "retrieval", "model": None, "prompts": {}, "device": None}
    rendered = table.render({"rag": ENTRY, "retrieval": retrieval}, {})
    rows = rendered.splitlines()[2:]
    assert rows[0].startswith("| retrieval | none (embeddings only) | - |")
    assert rows[1].startswith("| rag |")


def test_replace_table_keeps_the_rest():
    text = f"intro\n{table.START}\nold\n{table.END}\nafter\n"
    assert table.replace_table(text, "new") == f"intro\n{table.START}\nnew\n{table.END}\nafter\n"


@pytest.mark.parametrize("text", ["no markers", f"{table.END}\n{table.START}"])
def test_replace_table_needs_both_markers_in_order(text):
    with pytest.raises(ValueError):
        table.replace_table(text, "x")


@pytest.fixture
def readme(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "BASELINE", tmp_path / "baseline.json")
    monkeypatch.setattr(gate, "THRESHOLDS", tmp_path / "thresholds.toml")
    path = tmp_path / "README.md"
    path.write_bytes(f"# R\r\n{table.START}\r\nstale\r\n{table.END}\r\n".encode())
    return path


def test_check_fails_when_stale_and_write_fixes_it(readme):
    assert table.main(["--check", "--readme", str(readme)]) == 1
    assert table.main(["--readme", str(readme)]) == 0
    assert table.NO_BASELINE in readme.read_text(encoding="utf-8")
    assert b"\r\n" in readme.read_bytes() and b"\r\r" not in readme.read_bytes()
    assert table.main(["--check", "--readme", str(readme)]) == 0


def test_missing_markers_is_an_error(tmp_path):
    path = tmp_path / "README.md"
    path.write_text("# R\n", encoding="utf-8")
    assert table.main(["--check", "--readme", str(path)]) == 2


def test_readme_matches_the_baseline():
    """The real README: run `python -m evals.table` after updating the baseline."""
    assert table.main(["--check"]) == 0
