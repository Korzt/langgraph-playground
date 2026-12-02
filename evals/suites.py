"""How one dataset item is run and scored, per suite.

- `retrieval`: the retriever alone, no chat model. hit@k and reciprocal rank.
- `rag`: the RAG agent. Facts present, citations grounded, refusals.
- `agents`: the calculator (answer, tool trajectory) and the drafter (saved file).

Each run returns an `ItemRun`: per-metric scores, whether it passed, latency and tokens.
"""

from __future__ import annotations

import logging
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage

from agentlab import drafter, react
from agentlab.rag.agent import build_graph as build_rag_graph
from agentlab.rag.retrieve import make_retrieve_tool
from evals import scorers
from evals.datasets import AgentTask, RagItem
from evals.judge import judge_faithfulness

Search = Callable[[str], list[Document]]

log = logging.getLogger(__name__)


@dataclass
class ItemRun:
    scores: dict[str, float]
    passed: bool
    latency_s: float = 0.0
    tokens: int = 0
    output: str = ""
    error: str | None = None
    judge_input: tuple[str, str, str] | None = None  # question, context, answer


@dataclass
class Context:
    """What the suites need; only the parts a suite uses have to be set."""

    model: BaseChatModel | None = None
    prompts: dict[str, str] = field(default_factory=dict)  # agent name → prompt text
    search: Search | None = None
    k: int = 5
    max_steps: int = 10
    judge: BaseChatModel | None = None
    judge_prompt: str = ""


def count_tokens(messages) -> int:
    total = 0
    for message in messages:
        usage = getattr(message, "usage_metadata", None) or {}
        total += usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
    return total


def tool_calls(messages) -> list[dict]:
    return [
        call
        for message in messages
        if isinstance(message, AIMessage)
        for call in message.tool_calls
    ]


def tool_sequence(messages) -> list[str]:
    return [call["name"] for call in tool_calls(messages)]


def describe_calls(messages) -> str:
    """Every tool call with its arguments, step by step: 'add(a=4, b=8) | divide(...)'.
    Calls the model made in one step are joined with ' + '."""
    steps = []
    for message in messages:
        if isinstance(message, AIMessage) and message.tool_calls:
            calls = [
                f"{c['name']}({', '.join(f'{k}={v}' for k, v in c['args'].items())})"
                for c in message.tool_calls
            ]
            steps.append(" + ".join(calls))
    return " | ".join(steps)


# --- retrieval ------------------------------------------------------------------------------


def run_retrieval(item: RagItem, ctx: Context) -> ItemRun:
    started = time.perf_counter()
    pages = [doc.metadata["page"] for doc in ctx.search(item.question)]
    scores = {
        "hit_at_k": scorers.hit_at_k(pages, item.pages, ctx.k),
        "reciprocal_rank": scorers.reciprocal_rank(pages, item.pages),
    }
    return ItemRun(
        scores,
        passed=scores["hit_at_k"] == 1.0,
        latency_s=time.perf_counter() - started,
        output=f"pages {pages}",
    )


# --- rag ------------------------------------------------------------------------------------


def run_rag(item: RagItem, ctx: Context) -> ItemRun:
    retrieved: list[Document] = []

    def recording_search(query: str) -> list[Document]:
        docs = ctx.search(query)
        retrieved.extend(docs)
        return docs

    graph = build_rag_graph(
        ctx.model, make_retrieve_tool(recording_search), ctx.prompts["rag"], max_steps=ctx.max_steps
    )
    started = time.perf_counter()
    state = graph.invoke({"messages": [HumanMessage(item.question)], "steps": 0})
    latency = time.perf_counter() - started
    answer = str(state["messages"][-1].content)

    refusal = scorers.refusal_correct(answer, item.answerable)
    if item.answerable:
        pages = {doc.metadata["page"] for doc in retrieved}
        scores = {
            "facts_present": scorers.facts_present(answer, item.facts),
            "citations_grounded": scorers.citations_grounded(answer, pages),
            "refusal_correct": refusal,
        }
        passed = all(value == 1.0 for value in scores.values())
    else:
        scores = {"refusal_correct": refusal}
        passed = refusal == 1.0

    run = ItemRun(scores, passed, latency, count_tokens(state["messages"]), answer)
    if ctx.judge is not None and item.answerable:
        context = "\n\n".join(doc.page_content for doc in retrieved)
        run.judge_input = (item.question, context, answer)  # judged later: `judge_runs`
    return run


def judge_runs(runs: list[ItemRun], ctx: Context) -> None:
    """Add the judge's faithfulness verdict to every run that asked for one.

    Runs after all the answers, so the judge model loads once instead of swapping with the
    model being judged on every item (the two don't fit in 12 GB of VRAM together).
    Report-only: never part of `passed`. No verdict, or a judge error, leaves the run
    unscored.
    """
    for run in runs:
        if run.judge_input is None:
            continue
        try:
            verdict = judge_faithfulness(ctx.judge, ctx.judge_prompt, *run.judge_input)
        except Exception as error:  # noqa: BLE001 - only costs a report-only score
            log.warning("Judge failed, answer left unscored: %s", error)
            continue
        if verdict is not None:
            run.scores["faithfulness"] = verdict


# --- agents ---------------------------------------------------------------------------------


def run_react(task: AgentTask, ctx: Context) -> ItemRun:
    graph = react.build_graph(ctx.model, ctx.prompts["react"], max_steps=ctx.max_steps)
    started = time.perf_counter()
    state = graph.invoke({"messages": [HumanMessage(task.turns[0])], "steps": 0})
    latency = time.perf_counter() - started
    answer = str(state["messages"][-1].content)
    tools = tool_sequence(state["messages"])
    scores = {
        "answer_correct": scorers.number_matches(answer, task.answer),
        "trajectory_match": max(scorers.trajectory_match(tools, seq) for seq in task.tools),
        "steps": float(state.get("steps", 0)),
    }
    passed = scores["answer_correct"] == 1.0 and scores["trajectory_match"] == 1.0
    output = f"{answer}\ncalls: {describe_calls(state['messages'])}"
    return ItemRun(scores, passed, latency, count_tokens(state["messages"]), output)


def run_drafter(task: AgentTask, ctx: Context) -> ItemRun:
    with tempfile.TemporaryDirectory() as tmp:
        drafts = Path(tmp)
        for name, content in task.seed_files.items():
            (drafts / name).write_text(content, encoding="utf-8")
        graph = drafter.build_graph(
            ctx.model, ctx.prompts["drafter"], drafts, max_steps=ctx.max_steps
        )

        state: dict = {"messages": [], "document": ""}
        tokens = 0
        started = time.perf_counter()
        for turn in task.turns:
            before = len(state["messages"])
            state = graph.invoke(
                {
                    "messages": [*state["messages"], HumanMessage(turn)],
                    "steps": 0,
                    "document": state.get("document", ""),
                }
            )
            tokens += count_tokens(state["messages"][before:])
            if state.get("saved_to"):
                break
        latency = time.perf_counter() - started

        target = drafts / task.file
        saved = target.is_file()
        text = target.read_text(encoding="utf-8") if saved else ""
    scores = {
        "file_saved": 1.0 if saved else 0.0,
        "content_correct": scorers.contains_all(text, task.contains) if saved else 0.0,
    }
    passed = scores["file_saved"] == 1.0 and scores["content_correct"] == 1.0
    return ItemRun(scores, passed, latency, tokens, text)


def run_agent_task(task: AgentTask, ctx: Context) -> ItemRun:
    return run_react(task, ctx) if task.agent == "react" else run_drafter(task, ctx)


SUITES: dict[str, Callable] = {
    "retrieval": run_retrieval,
    "rag": run_rag,
    "agents": run_agent_task,
}

# Metrics that are reported but never gate a run.
REPORT_ONLY = {"faithfulness", "steps"}
