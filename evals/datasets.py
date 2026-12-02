"""Eval datasets: versioned JSONL, validated on load.

A dataset's hash goes into every result, and the regression check only compares results
built from the same dataset (a dataset change resets the baseline).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
RAG_QUESTIONS = EVALS_DIR / "rag" / "questions.jsonl"
AGENT_TASKS = EVALS_DIR / "agents" / "tasks.jsonl"

RAG_TYPES = ("single", "multi-hop", "unanswerable")
AGENTS = ("react", "drafter")


class DatasetError(ValueError):
    """A dataset file is malformed."""


@dataclass(frozen=True)
class RagItem:
    id: str
    question: str
    type: str
    reference: str = ""
    facts: tuple[str, ...] = ()
    pages: tuple[int, ...] = ()
    tags: tuple[str, ...] = ()

    @property
    def answerable(self) -> bool:
        return self.type != "unanswerable"


@dataclass(frozen=True)
class AgentTask:
    id: str
    agent: str
    turns: tuple[str, ...]
    answer: float | None = None  # react: the expected final number
    tools: tuple[tuple[str, ...], ...] = ()  # react: acceptable tool sequences
    file: str | None = None  # drafter: the file it must save
    contains: tuple[str, ...] = ()  # drafter: text the saved file must contain
    seed_files: dict[str, str] = field(default_factory=dict)  # drafter: files present first
    tags: tuple[str, ...] = ()


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise DatasetError(f"{path.name}:{number}: invalid JSON ({error.msg})") from None
        if not isinstance(row, dict):
            raise DatasetError(f"{path.name}:{number}: each line must be a JSON object")
        rows.append(row)
    return rows


def dataset_hash(path: Path) -> str:
    """SHA-256 of the file with line endings normalised, so Windows and Linux agree."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _check_ids(items, path: Path) -> None:
    seen = set()
    for item in items:
        if item.id in seen:
            raise DatasetError(f"{path.name}: duplicate id {item.id!r}")
        seen.add(item.id)


def _require(row: dict, keys: tuple[str, ...], where: str) -> None:
    missing = [key for key in keys if not row.get(key)]
    if missing:
        raise DatasetError(f"{where}: missing {', '.join(missing)}")


def load_rag(path: Path = RAG_QUESTIONS) -> list[RagItem]:
    items = []
    for row in read_jsonl(path):
        where = f"{path.name} item {row.get('id', '?')}"
        _require(row, ("id", "question", "type"), where)
        if row["type"] not in RAG_TYPES:
            raise DatasetError(f"{where}: type must be one of {', '.join(RAG_TYPES)}")
        item = RagItem(
            id=row["id"],
            question=row["question"],
            type=row["type"],
            reference=row.get("reference", ""),
            facts=tuple(row.get("facts", ())),
            pages=tuple(int(p) for p in row.get("pages", ())),
            tags=tuple(row.get("tags", ())),
        )
        if item.answerable and not (item.facts and item.pages):
            raise DatasetError(f"{where}: answerable items need facts and pages")
        if not item.answerable and (item.facts or item.pages):
            raise DatasetError(f"{where}: unanswerable items have no facts or pages")
        items.append(item)
    _check_ids(items, path)
    return items


def load_agent_tasks(path: Path = AGENT_TASKS) -> list[AgentTask]:
    tasks = []
    for row in read_jsonl(path):
        where = f"{path.name} task {row.get('id', '?')}"
        _require(row, ("id", "agent", "turns"), where)
        if row["agent"] not in AGENTS:
            raise DatasetError(f"{where}: agent must be one of {', '.join(AGENTS)}")
        task = AgentTask(
            id=row["id"],
            agent=row["agent"],
            turns=tuple(row["turns"]),
            answer=row.get("answer"),
            tools=tuple(tuple(sequence) for sequence in row.get("tools", ())),
            file=row.get("file"),
            contains=tuple(row.get("contains", ())),
            seed_files=dict(row.get("seed_files", {})),
            tags=tuple(row.get("tags", ())),
        )
        if task.agent == "react" and (task.answer is None or not task.tools):
            raise DatasetError(f"{where}: react tasks need answer and tools")
        if task.agent == "drafter" and not (task.file and task.contains):
            raise DatasetError(f"{where}: drafter tasks need file and contains")
        tasks.append(task)
    _check_ids(tasks, path)
    return tasks


def select(items: list, tag: str | None) -> list:
    """Items carrying `tag` (all items when `tag` is None)."""
    if tag is None:
        return list(items)
    chosen = [item for item in items if tag in item.tags]
    if not chosen:
        raise DatasetError(f"No items tagged {tag!r}")
    return chosen
