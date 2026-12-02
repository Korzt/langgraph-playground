"""python -m evals: run an eval suite, or check the judge against hand labels.

python -m evals run --suite retrieval            # no chat model needed
python -m evals run --suite agents --repeats 3 --check
python -m evals run --suite rag --subset pr --check
python -m evals judge-check                      # judge vs evals/judge/labels.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from evals import datasets, gate
from evals.datasets import EVALS_DIR, DatasetError
from evals.runner import markdown, run_suite
from evals.suites import SUITES, Context

RUNS_DIR = EVALS_DIR / "results" / "runs"
LABELS = EVALS_DIR / "judge" / "labels.jsonl"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="run a suite")
    run.add_argument("--suite", choices=sorted(SUITES), required=True)
    run.add_argument("--repeats", type=int, default=3, help="runs per item (default 3)")
    run.add_argument("--subset", metavar="TAG", help="only items with this tag (e.g. pr)")
    run.add_argument("--check", action="store_true", help="exit 1 if the gate fails")
    run.add_argument("--judge", action="store_true", help="rag: add the faithfulness judge")
    run.add_argument("--update-baseline", action="store_true", help="store as the baseline")
    run.add_argument("--out", type=Path, default=RUNS_DIR, help="where results are written")

    check = commands.add_parser("judge-check", help="judge agreement with hand labels")
    check.add_argument("--labels", type=Path, default=LABELS)
    return parser.parse_args(argv)


# The judge must be a different (larger) model than the one it grades. On Ollama the
# default is the next size up, which fits in 12 GB of VRAM next to the default model.
DEFAULT_JUDGE = {"ollama": "qwen2.5:7b"}


def judge_model(config):
    """The judge runs on JUDGE_MODEL, which must differ from the model being judged."""
    from agentlab.models import get_chat_model

    name = os.environ.get("JUDGE_MODEL", "").strip() or DEFAULT_JUDGE.get(config.llm_provider, "")
    if not name:
        raise SystemExit("--judge needs JUDGE_MODEL (a larger model than LLM_MODEL)")
    if name == config.llm_model:
        raise SystemExit("JUDGE_MODEL must differ from the model being judged")
    return name, get_chat_model(replace(config, llm_model=name, llm_temperature=0.0))


def build(args, config) -> tuple[Context, list, Path, dict]:
    """The suite's context, items, dataset path and result metadata."""
    from agentlab.prompts import load_prompt

    ctx = Context(k=config.retriever_k, max_steps=config.max_steps)
    meta: dict = {
        "config": {
            "retriever_k": config.retriever_k,
            "chunk_size": config.chunk_size,
            "chunk_overlap": config.chunk_overlap,
            "embedding_model": config.embedding_model,
            "max_steps": config.max_steps,
            "temperature": config.llm_temperature,
        },
        "device": None,  # set after the run, while the model is still loaded
    }

    if args.suite in ("retrieval", "rag"):
        from agentlab.models import get_embeddings
        from agentlab.rag.ingest import ensure_store
        from agentlab.rag.retrieve import store_search

        store, _ = ensure_store(config, get_embeddings(config))
        ctx.search = store_search(store, config.retriever_k)
        dataset = datasets.RAG_QUESTIONS
        items = datasets.load_rag(dataset)
        if args.suite == "retrieval":
            items = [item for item in items if item.answerable]
    else:
        dataset = datasets.AGENT_TASKS
        items = datasets.load_agent_tasks(dataset)

    if args.suite != "retrieval":
        from agentlab.models import get_chat_model

        ctx.model = get_chat_model(config)
        names = ["rag"] if args.suite == "rag" else ["react", "drafter"]
        prompts = {name: load_prompt(name, config.prompts_dir) for name in names}
        ctx.prompts = {name: prompt.text for name, prompt in prompts.items()}
        meta["prompts"] = {name: prompt.version for name, prompt in prompts.items()}
        meta["model"] = {"provider": config.llm_provider, "name": config.llm_model}
        if args.judge and args.suite == "rag":
            meta["judge"], ctx.judge = judge_model(config)
            judge_prompt = load_prompt("judge-faithfulness", config.prompts_dir)
            ctx.judge_prompt = judge_prompt.text
            meta["prompts"]["judge-faithfulness"] = judge_prompt.version
    else:
        meta["prompts"] = {}
        meta["model"] = None

    return ctx, datasets.select(items, args.subset), dataset, meta


def write_result(result: dict, report: str, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = out / f"{result['suite']}-{stamp}-{result['git_sha']}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    path.with_suffix(".md").write_text(report, encoding="utf-8")
    return path


def display_path(path: Path) -> str:
    """Repo-relative when inside the repo, so results don't carry a machine's paths."""
    root = EVALS_DIR.parent
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()


def run(args, config) -> int:
    ctx, items, dataset, meta = build(args, config)
    meta["dataset"] = {
        "path": display_path(dataset),
        "sha256": datasets.dataset_hash(dataset),
        "items": len(items),
        "subset": args.subset,
    }
    result = run_suite(args.suite, SUITES[args.suite], items, ctx, args.repeats, meta)
    if ctx.model is not None and config.llm_provider == "ollama":
        from evals.device import ollama_device

        result["device"] = ollama_device(config.ollama_base_url, config.llm_model)
    failures, notes = gate.check(result, gate.load_thresholds(), gate.load_baseline())
    report = markdown(result, failures if args.check else None, notes)

    path = write_result(result, report, args.out)
    print(report)
    print(f"Result: {path}")

    if args.update_baseline:
        if args.subset:
            raise SystemExit("A baseline must come from the full dataset, not a subset")
        baseline = gate.load_baseline()
        baseline[args.suite] = gate.baseline_entry(result)
        gate.BASELINE.parent.mkdir(parents=True, exist_ok=True)
        gate.BASELINE.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
        print(f"Baseline updated: {gate.BASELINE}")
    return 1 if args.check and failures else 0


def judge_check(args, config) -> int:
    from agentlab.prompts import load_prompt
    from evals.judge import agreement, judge_faithfulness

    rows = datasets.read_jsonl(args.labels)
    name, model = judge_model(config)
    prompt = load_prompt("judge-faithfulness", config.prompts_dir).text
    verdicts = [
        judge_faithfulness(model, prompt, r["question"], r["context"], r["answer"]) for r in rows
    ]
    result = agreement(verdicts, [bool(r["faithful"]) for r in rows])
    print(
        f"Judge {name} on {result.n} labelled answers: agreement {result.agreement:.2f}, "
        f"kappa {result.kappa:.2f}, no verdict {result.unparsed}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    from agentlab.cli import load_config

    args = parse_args(argv)
    config = load_config()
    try:
        if args.command == "run":
            return run(args, config)
        return judge_check(args, config)
    except (DatasetError, FileNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
