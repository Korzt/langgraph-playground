"""The harness with a fake model: datasets, suites, runner, gate, judge and CLI."""

import json

import pytest
from conftest import ScriptedChatModel, tool_call, write_pdf
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from agentlab.rag.agent import REFUSAL
from evals import __main__ as cli
from evals import datasets, gate, judge, runner, suites
from evals.datasets import AgentTask, DatasetError, RagItem

# --- datasets -------------------------------------------------------------------------------


def write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


RAG_ROWS = [
    {"id": "q1", "question": "Deficit?", "type": "single", "facts": ["1.9 trillion"], "pages": [4]},
    {"id": "q2", "question": "Weather?", "type": "unanswerable", "tags": ["pr"]},
]


def test_load_rag(tmp_path):
    items = datasets.load_rag(write_jsonl(tmp_path / "q.jsonl", RAG_ROWS))
    assert items[0] == RagItem("q1", "Deficit?", "single", "", ("1.9 trillion",), (4,), ())
    assert items[0].answerable and not items[1].answerable


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"id": "x", "question": "q"}, "missing type"),
        ({"id": "x", "question": "q", "type": "essay"}, "type must be"),
        ({"id": "x", "question": "q", "type": "single"}, "need facts and pages"),
        ({"id": "x", "question": "q", "type": "unanswerable", "pages": [1]}, "no facts or pages"),
    ],
)
def test_load_rag_rejects_bad_items(tmp_path, row, message):
    with pytest.raises(DatasetError, match=message):
        datasets.load_rag(write_jsonl(tmp_path / "q.jsonl", [row]))


def test_duplicate_ids_and_bad_json(tmp_path):
    with pytest.raises(DatasetError, match="duplicate"):
        datasets.load_rag(write_jsonl(tmp_path / "q.jsonl", [RAG_ROWS[1], RAG_ROWS[1]]))
    (tmp_path / "bad.jsonl").write_text('{"id": 1}\n[1, 2]\n', encoding="utf-8")
    with pytest.raises(DatasetError, match="bad.jsonl:2"):
        datasets.read_jsonl(tmp_path / "bad.jsonl")
    (tmp_path / "bad.jsonl").write_text("{not json\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="invalid JSON"):
        datasets.read_jsonl(tmp_path / "bad.jsonl")


def test_committed_agent_tasks_are_valid():
    tasks = datasets.load_agent_tasks()
    assert {t.agent for t in tasks} == {"react", "drafter"}
    assert datasets.select(tasks, "pr")  # the PR subset isn't empty


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ({"id": "x", "agent": "robot", "turns": ["hi"]}, "agent must be"),
        ({"id": "x", "agent": "react", "turns": ["hi"], "answer": 1}, "answer and tools"),
        ({"id": "x", "agent": "drafter", "turns": ["hi"], "file": "a.md"}, "file and contains"),
    ],
)
def test_load_agent_tasks_rejects_bad_tasks(tmp_path, row, message):
    with pytest.raises(DatasetError, match=message):
        datasets.load_agent_tasks(write_jsonl(tmp_path / "t.jsonl", [row]))


def test_hash_ignores_line_endings(tmp_path):
    (tmp_path / "unix").write_bytes(b'{"a": 1}\n{"b": 2}\n')
    (tmp_path / "windows").write_bytes(b'{"a": 1}\r\n{"b": 2}\r\n')
    assert datasets.dataset_hash(tmp_path / "unix") == datasets.dataset_hash(tmp_path / "windows")


def test_select():
    items = [RagItem("a", "q", "single", tags=("pr",)), RagItem("b", "q", "single")]
    assert [i.id for i in datasets.select(items, "pr")] == ["a"]
    assert len(datasets.select(items, None)) == 2
    with pytest.raises(DatasetError):
        datasets.select(items, "nightly")


# --- suites ---------------------------------------------------------------------------------


def pages_search(*pages):
    return lambda query: [Document(f"text on {p}", metadata={"page": p}) for p in pages]


def test_retrieval_suite():
    ctx = suites.Context(search=pages_search(9, 4), k=2)
    run = suites.run_retrieval(RagItem("q", "Deficit?", "single", facts=("x",), pages=(4,)), ctx)
    assert run.scores == {"hit_at_k": 1.0, "reciprocal_rank": 0.5}
    assert run.passed


def rag_ctx(scripted, *answers, search=None):
    return suites.Context(
        model=scripted(*answers), prompts={"rag": "rag"}, search=search or pages_search(4)
    )


ANSWERABLE = RagItem("q1", "Deficit?", "single", facts=("1.9 trillion",), pages=(4,))
UNANSWERABLE = RagItem("q2", "Weather?", "unanswerable")


def test_rag_suite_good_answer(scripted):
    ctx = rag_ctx(
        scripted,
        tool_call("search_document", {"query": "deficit"}),
        AIMessage("$1.9 trillion [p. 4]."),
    )
    run = suites.run_rag(ANSWERABLE, ctx)
    assert run.scores == {"facts_present": 1.0, "citations_grounded": 1.0, "refusal_correct": 1.0}
    assert run.passed


def test_rag_suite_cites_page_it_never_retrieved(scripted):
    ctx = rag_ctx(
        scripted,
        tool_call("search_document", {"query": "deficit"}),
        AIMessage("$1.9 trillion [p. 7]."),
    )
    run = suites.run_rag(ANSWERABLE, ctx)
    assert run.scores["citations_grounded"] == 0.0 and not run.passed


def test_rag_suite_refusals(scripted):
    assert suites.run_rag(UNANSWERABLE, rag_ctx(scripted, AIMessage(REFUSAL))).passed
    wrong = suites.run_rag(ANSWERABLE, rag_ctx(scripted, AIMessage(REFUSAL)))
    assert wrong.scores["refusal_correct"] == 0.0 and not wrong.passed


def test_rag_suite_judge_is_report_only(scripted):
    ctx = rag_ctx(scripted, AIMessage("$1.9 trillion [p. 4]."))  # no search: citation ungrounded
    ctx.judge = scripted(AIMessage("Supported.\nVERDICT: faithful"))
    ctx.judge_prompt = "judge"
    run = suites.run_rag(ANSWERABLE, ctx)
    assert "faithfulness" not in run.scores  # judged after all the answers
    assert run.judge_input == (ANSWERABLE.question, "", "$1.9 trillion [p. 4].")
    suites.judge_runs([run], ctx)
    assert run.scores["faithfulness"] == 1.0
    assert not run.passed  # a faithful verdict doesn't rescue an ungrounded citation


def test_judge_runs_after_every_answer():
    """All the answers first, then all the verdicts: the judge model loads once."""
    events = []

    def suite(item, ctx):
        events.append(f"answer {item.id}")
        return suites.ItemRun({}, True, judge_input=(item.question, "context", "answer"))

    class Judge(ScriptedChatModel):
        def _generate(self, messages, *args, **kwargs):
            events.append("judge")
            return super()._generate(messages, *args, **kwargs)

    verdicts = [AIMessage("VERDICT: unfaithful")] * 6
    ctx = suites.Context(judge=Judge(responses=verdicts), judge_prompt="judge")
    result = runner.run_suite("rag", suite, ITEMS, ctx, 2, META)
    answers = [f"answer {i}" for i in ("a", "a", "b", "b", "c", "c")]
    assert events == answers + ["judge"] * 6
    assert result["metrics"]["faithfulness"] == 0.0


def test_judge_failure_leaves_the_run_unscored(caplog):
    class Broken(ScriptedChatModel):
        def _generate(self, *args, **kwargs):
            raise RuntimeError("judge down")

    run = suites.ItemRun({"facts_present": 1.0}, True, judge_input=("q", "c", "a"))
    suites.judge_runs([run], suites.Context(judge=Broken(responses=[]), judge_prompt="judge"))
    assert run.scores == {"facts_present": 1.0} and run.passed
    assert "judge down" in caplog.text


def react_task(**overrides):
    fields = {
        "id": "t",
        "agent": "react",
        "turns": ("(15-4)*3?",),
        "answer": 33,
        "tools": (("subtract", "multiply"),),
    }
    return AgentTask(**{**fields, **overrides})


def test_react_task_scores_answer_and_trajectory(scripted):
    model = scripted(
        tool_call("subtract", {"a": 15, "b": 4}, "c1"),
        tool_call("multiply", {"a": 11, "b": 3}, "c2"),
        AIMessage(
            "Answer: 33",
            usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        ),
    )
    run = suites.run_agent_task(react_task(), suites.Context(model=model, prompts={"react": "c"}))
    assert run.scores == {"answer_correct": 1.0, "trajectory_match": 1.0, "steps": 3.0}
    assert run.passed and run.tokens == 15


def test_react_task_right_answer_wrong_path_fails(scripted):
    model = scripted(AIMessage("Answer: 33"))  # mental arithmetic, no tools
    run = suites.run_agent_task(react_task(), suites.Context(model=model, prompts={"react": "c"}))
    assert run.scores["answer_correct"] == 1.0 and run.scores["trajectory_match"] == 0.0
    assert not run.passed


def test_react_task_accepts_any_listed_path(scripted):
    model = scripted(tool_call("multiply", {"a": 40, "b": 0.75}), AIMessage("Answer: 30"))
    task = react_task(answer=30, tools=(("multiply", "subtract"), ("multiply",)))
    run = suites.run_agent_task(task, suites.Context(model=model, prompts={"react": "c"}))
    assert run.passed


def drafter_task(**overrides):
    fields = {
        "id": "d",
        "agent": "drafter",
        "turns": ("Load todo.md, add a line", "Save it as todo.md"),
        "file": "todo.md",
        "contains": ("- call Sam", "- book dentist"),
        "seed_files": {"todo.md": "- call Sam\n"},
    }
    return AgentTask(**{**fields, **overrides})


def test_drafter_task_multi_turn_with_seed_file(scripted):
    model = scripted(
        tool_call("load", {"filename": "todo.md"}, "c1"),
        tool_call("update", {"content": "- call Sam\n- book dentist\n"}, "c2"),
        AIMessage("Added."),
        tool_call("save", {"filename": "todo.md"}, "c3"),
    )
    run = suites.run_agent_task(
        drafter_task(), suites.Context(model=model, prompts={"drafter": "{document}"})
    )
    assert run.scores == {"file_saved": 1.0, "content_correct": 1.0}
    assert run.passed


def test_drafter_task_never_saved(scripted):
    model = scripted(AIMessage("What should I write?"), AIMessage("Still waiting."))
    run = suites.run_agent_task(
        drafter_task(seed_files={}), suites.Context(model=model, prompts={"drafter": "d"})
    )
    assert run.scores == {"file_saved": 0.0, "content_correct": 0.0}


# --- runner ---------------------------------------------------------------------------------


def flaky_suite(outcomes):
    """A fake suite: item id → list of per-repeat scores (None = crash)."""
    calls: dict = {}

    def run_item(item, ctx):
        i = calls.get(item.id, 0)
        calls[item.id] = i + 1
        score = outcomes[item.id][i]
        if score is None:
            raise RuntimeError("model went away")
        return suites.ItemRun({"m": score}, passed=score == 1.0, latency_s=1.0, tokens=10)

    return run_item


ITEMS = [RagItem(i, "q", "unanswerable") for i in ("a", "b", "c")]
META = {
    "dataset": {"sha256": "abc"},
    "model": {"provider": "fake", "name": "m"},
    "prompts": {"rag": "1"},
}


def test_runner_aggregates_repeats():
    outcomes = {"a": [1.0, 1.0, 1.0], "b": [1.0, 0.0, 0.0], "c": [None, None, None]}
    result = runner.run_suite("rag", flaky_suite(outcomes), ITEMS, suites.Context(), 3, META)
    assert result["metrics"]["m"] == pytest.approx((1.0 + 1 / 3 + 0.0) / 3)
    assert result["metrics"]["pass_rate"] == pytest.approx((1.0 + 1 / 3 + 0.0) / 3)
    assert result["spread"]["m"]["min"] == pytest.approx(1 / 3)
    assert result["spread"]["m"]["max"] == pytest.approx(2 / 3)
    assert result["flaky"] == ["b"]
    assert result["failing"] == ["c"]
    crashed = result["items"][2]
    assert crashed["errors"] == ["RuntimeError: model went away"] * 3
    assert result["dataset"] == {"sha256": "abc"} and result["repeats"] == 3


def test_runner_needs_a_repeat():
    with pytest.raises(ValueError):
        runner.run_suite("rag", flaky_suite({}), ITEMS, suites.Context(), 0, META)


def test_markdown_report():
    outcomes = {"a": [1.0], "b": [0.0], "c": [1.0]}
    result = runner.run_suite("rag", flaky_suite(outcomes), ITEMS, suites.Context(), 1, META)
    report = runner.markdown(result, gate=["m dropped"], notes=["No baseline."])
    assert "### Eval: rag" in report and "`fake:m`" in report and "rag v1" in report
    assert "| m | 0.667 |" in report
    assert "Failing every run: b" in report
    assert "**Gate: FAILED**" in report and "- m dropped" in report
    assert "Note: No baseline." in report
    assert "**Gate: passed**" in runner.markdown(result, gate=[])


# --- gate -----------------------------------------------------------------------------------


def result_with(metrics, sha="abc", report_only=()):
    return {
        "suite": "rag",
        "metrics": metrics,
        "dataset": {"sha256": sha},
        "report_only": list(report_only),
    }


THRESHOLDS = {
    "rag": {"facts_present": 0.7, "faithfulness": 0.9, "tolerance": {"facts_present": 0.05}}
}
BASELINE = {"rag": result_with({"facts_present": 0.9})}


def test_gate_passes():
    failures, notes = gate.check(
        result_with({"facts_present": 0.88, "faithfulness": 0.1}, report_only=["faithfulness"]),
        THRESHOLDS,
        BASELINE,
    )
    assert failures == [] and notes == []


def test_gate_below_threshold_and_missing_metric():
    failures, _ = gate.check(result_with({"facts_present": 0.6}), THRESHOLDS, {})
    assert any("below the threshold" in f for f in failures)
    assert any("faithfulness: missing" in f for f in failures)  # not report-only here


def test_gate_regression_beyond_tolerance():
    failures, _ = gate.check(
        result_with({"facts_present": 0.8, "faithfulness": 1}), THRESHOLDS, BASELINE
    )
    assert failures == [
        "facts_present dropped 0.100 from the baseline (0.900 → 0.800; tolerance 0.05)"
    ]


def test_gate_skips_regression_on_new_dataset_or_no_baseline():
    _, notes = gate.check(
        result_with({"facts_present": 0.75, "faithfulness": 1}, sha="new"), THRESHOLDS, BASELINE
    )
    assert notes == ["Dataset differs from the baseline's; regression check skipped."]
    _, notes = gate.check(result_with({"facts_present": 0.75, "faithfulness": 1}), THRESHOLDS, {})
    assert notes == ["No baseline for rag; regression check skipped."]


def test_committed_thresholds_parse():
    thresholds = gate.load_thresholds()
    assert set(thresholds) == {"retrieval", "rag", "agents"}


def test_baseline_entry_drops_items():
    assert gate.baseline_entry({"suite": "rag", "items": [1]}) == {"suite": "rag"}


# --- judge ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "verdict"),
    [
        ("All supported.\nVERDICT: faithful", 1.0),
        ("p. 7 isn't in the context.\nverdict: UNFAITHFUL", 0.0),
        ("VERDICT: unfaithful ... on reflection VERDICT: faithful", 1.0),  # last one wins
        ("I think it's fine.", None),
    ],
)
def test_parse_verdict(text, verdict):
    assert judge.parse_verdict(text) == verdict


def test_judge_sends_question_context_and_answer(scripted):
    model = scripted(AIMessage("VERDICT: unfaithful"))
    assert judge.judge_faithfulness(model, "SYS", "Q?", "CTX", "ANS") == 0.0
    system, request = model.calls[0]
    assert system.content == "SYS"
    assert "Q?" in request.content and "CTX" in request.content and "ANS" in request.content


def test_agreement():
    perfect = judge.agreement([1.0, 0.0, 1.0, 0.0], [True, False, True, False])
    assert (perfect.agreement, perfect.kappa, perfect.unparsed) == (1.0, 1.0, 0)
    mixed = judge.agreement([1.0, 1.0, None, 0.0], [True, False, True, False])
    assert mixed.agreement == 0.5 and mixed.unparsed == 1
    assert mixed.kappa == pytest.approx(0.0)
    with pytest.raises(ValueError):
        judge.agreement([1.0], [True, False])


# --- CLI ------------------------------------------------------------------------------------


@pytest.fixture
def cli_env(monkeypatch, tmp_path):
    """Run the CLI against temp results, baseline and thresholds, with a scripted model."""
    import agentlab.cli
    import agentlab.models

    monkeypatch.setattr(agentlab.cli, "load_dotenv", lambda: None)
    for name in ("LLM_PROVIDER", "LLM_MODEL", "JUDGE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(gate, "BASELINE", tmp_path / "baseline.json")
    monkeypatch.setattr(gate, "THRESHOLDS", tmp_path / "thresholds.toml")

    def use(*answers):
        model_answers = list(answers)
        monkeypatch.setattr(
            agentlab.models,
            "get_chat_model",
            lambda config: ScriptedChatModel(responses=model_answers),
        )

    return use


def agents_file(tmp_path, monkeypatch):
    rows = [{"id": "t1", "agent": "react", "turns": ["2+2?"], "answer": 4, "tools": [["add"]]}]
    monkeypatch.setattr(datasets, "AGENT_TASKS", write_jsonl(tmp_path / "tasks.jsonl", rows))


def test_cli_run_writes_result_and_baseline(cli_env, tmp_path, monkeypatch, capsys):
    agents_file(tmp_path, monkeypatch)
    cli_env(tool_call("add", {"a": 2, "b": 2}), AIMessage("Answer: 4"))
    out = tmp_path / "runs"
    code = cli.main(
        ["run", "--suite", "agents", "--repeats", "1", "--out", str(out), "--update-baseline"]
    )
    assert code == 0
    [result_file] = out.glob("agents-*.json")
    result = json.loads(result_file.read_text(encoding="utf-8"))
    assert result["metrics"]["pass_rate"] == 1.0
    assert result["prompts"] == {"react": "1", "drafter": "1"}
    assert result["dataset"]["items"] == 1
    assert result_file.with_suffix(".md").is_file()
    baseline = json.loads(gate.BASELINE.read_text(encoding="utf-8"))
    assert "items" not in baseline["agents"]


def test_cli_check_fails_below_threshold(cli_env, tmp_path, monkeypatch):
    agents_file(tmp_path, monkeypatch)
    gate.THRESHOLDS.write_text("[agents]\nanswer_correct = 0.9\n", encoding="utf-8")
    cli_env(AIMessage("Answer: 5"), AIMessage("Answer: 5"))
    args = ["run", "--suite", "agents", "--repeats", "1", "--out", str(tmp_path), "--check"]
    assert cli.main(args) == 1
    assert cli.main([a for a in args if a != "--check"]) == 0  # without --check: report only


def test_cli_baseline_refuses_subset(cli_env, tmp_path, monkeypatch):
    rows = [
        {
            "id": "t1",
            "agent": "react",
            "turns": ["2+2?"],
            "answer": 4,
            "tools": [["add"]],
            "tags": ["pr"],
        }
    ]
    monkeypatch.setattr(datasets, "AGENT_TASKS", write_jsonl(tmp_path / "tasks.jsonl", rows))
    cli_env(AIMessage("Answer: 4"))
    with pytest.raises(SystemExit, match="full dataset"):
        cli.main(
            [
                "run",
                "--suite",
                "agents",
                "--repeats",
                "1",
                "--subset",
                "pr",
                "--out",
                str(tmp_path),
                "--update-baseline",
            ]
        )


def test_cli_retrieval_needs_no_chat_model(cli_env, tmp_path, monkeypatch, fake_embeddings):
    import agentlab.models

    def no_model(config):
        raise AssertionError("retrieval must not create a chat model")

    monkeypatch.setattr(agentlab.models, "get_chat_model", no_model)
    monkeypatch.setattr(agentlab.models, "get_embeddings", lambda config: fake_embeddings)
    pdf = write_pdf(tmp_path / "doc.pdf", ["The deficit is 1.9 trillion dollars."])
    monkeypatch.setenv("RAG_DOCUMENT", str(pdf))
    monkeypatch.setenv("CHROMA_DIR", str(tmp_path / "chroma"))
    rows = [{**RAG_ROWS[0], "pages": [1]}, RAG_ROWS[1]]  # the PDF has one page
    monkeypatch.setattr(datasets, "RAG_QUESTIONS", write_jsonl(tmp_path / "q.jsonl", rows))
    code = cli.main(
        ["run", "--suite", "retrieval", "--repeats", "1", "--out", str(tmp_path / "runs")]
    )
    assert code == 0
    [result_file] = (tmp_path / "runs").glob("retrieval-*.json")
    result = json.loads(result_file.read_text(encoding="utf-8"))
    assert result["metrics"]["hit_at_k"] == 1.0
    assert result["dataset"]["items"] == 1  # the unanswerable question is skipped
    assert result["model"] is None


def test_cli_judge_needs_a_different_model(cli_env, monkeypatch):
    from dataclasses import replace

    from agentlab.config import Config

    assert cli.judge_model(Config())[0] == "qwen2.5:7b"  # Ollama default: the next size up
    with pytest.raises(SystemExit, match="JUDGE_MODEL"):
        cli.judge_model(replace(Config(), llm_provider="gemini"))  # no default judge
    monkeypatch.setenv("JUDGE_MODEL", Config().llm_model)
    with pytest.raises(SystemExit, match="must differ"):
        cli.judge_model(Config())


def test_cli_judge_check(cli_env, tmp_path, monkeypatch, capsys):
    labels = write_jsonl(
        tmp_path / "labels.jsonl",
        [
            {"question": "q", "context": "c", "answer": "a", "faithful": True},
            {"question": "q", "context": "c", "answer": "b", "faithful": False},
        ],
    )
    monkeypatch.setenv("JUDGE_MODEL", "bigger:14b")
    cli_env(AIMessage("VERDICT: faithful"), AIMessage("VERDICT: unfaithful"))
    assert cli.main(["judge-check", "--labels", str(labels)]) == 0
    assert "agreement 1.00, kappa 1.00" in capsys.readouterr().out


def test_cli_reports_dataset_errors(cli_env, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(datasets, "AGENT_TASKS", write_jsonl(tmp_path / "t.jsonl", [{"id": "x"}]))
    cli_env()
    assert cli.main(["run", "--suite", "agents", "--out", str(tmp_path)]) == 2
    assert "missing agent" in capsys.readouterr().err


def test_describe_calls_groups_parallel_calls():
    messages = [
        AIMessage(
            "",
            tool_calls=[
                {"name": "add", "args": {"a": 4, "b": 8}, "id": "1"},
                {"name": "add", "args": {"a": 8, "b": 15}, "id": "2"},
            ],
        ),
        AIMessage("", tool_calls=[{"name": "divide", "args": {"a": 27, "b": 3}, "id": "3"}]),
        AIMessage("Answer: 9"),
    ]
    assert suites.describe_calls(messages) == "add(a=4, b=8) + add(a=8, b=15) | divide(a=27, b=3)"
    assert suites.tool_sequence(messages) == ["add", "add", "divide"]


def test_git_sha_falls_back_to_github_env(monkeypatch):
    def no_git(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(runner.subprocess, "run", no_git)
    monkeypatch.setenv("GITHUB_SHA", "0123456789abcdef")
    assert runner.git_sha() == "0123456"
    monkeypatch.delenv("GITHUB_SHA")
    assert runner.git_sha() == "unknown"
