"""The README's results table, generated from the eval baseline so it can't drift.

python -m evals.table           # rewrite the table in README.md
python -m evals.table --check   # exit 1 if README.md doesn't match the baseline

The table sits between two markers in the README. Standard library only, so it runs
without the app installed. `tests/test_table.py` runs the check, so CI fails on drift.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from evals.gate import load_baseline, load_thresholds

README = Path(__file__).resolve().parent.parent / "README.md"
START = "<!-- results:start (generated from the baseline by python -m evals.table) -->"
END = "<!-- results:end -->"
SUITES = ("retrieval", "rag", "agents")

NO_BASELINE = (
    "No baseline recorded yet. One is stored per suite with "
    "`python -m evals run --suite <suite> --update-baseline` on the full dataset."
)


def metrics_cell(entry: dict, minimums: dict) -> str:
    parts = []
    for name, value in entry["metrics"].items():
        if name == "pass_rate":
            continue
        if name in entry.get("report_only", ()):
            parts.append(f"{name} {value:.2f} (report only)")
        elif name in minimums:
            parts.append(f"{name} {value:.2f} (min {minimums[name]:.2f})")
        else:
            parts.append(f"{name} {value:.2f}")
    return "<br>".join(parts)


def latency_cell(entry: dict) -> str:
    device = entry.get("device")
    where = f", {device['placement'].upper()}" if device else ""
    return f"{entry['latency_s']:.1f} s{where}"


def row(suite: str, entry: dict, thresholds: dict) -> str:
    model = entry.get("model")
    model_cell = f"`{model['name']}`" if model else "none (embeddings only)"
    prompts = ", ".join(f"{name} v{v}" for name, v in entry.get("prompts", {}).items()) or "-"
    minimums = {k: v for k, v in thresholds.get(suite, {}).items() if k != "tolerance"}
    cells = [
        suite,
        model_cell,
        prompts,
        f"{entry['dataset']['items']} × {entry['repeats']}",
        f"{entry['metrics']['pass_rate']:.2f}",
        metrics_cell(entry, minimums),
        latency_cell(entry),
        f"{entry['created'][:10]}, `{entry['git_sha']}`",
    ]
    return "| " + " | ".join(cells) + " |"


def render(baseline: dict, thresholds: dict) -> str:
    suites = [suite for suite in SUITES if suite in baseline]
    if not suites:
        return NO_BASELINE
    lines = [
        "| Suite | Model | Prompts | Items × runs | Pass rate | Metrics | Latency per item | Run |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines.extend(row(suite, baseline[suite], thresholds) for suite in suites)
    return "\n".join(lines)


def replace_table(text: str, table: str) -> str:
    """`text` with everything between the markers replaced by `table`."""
    start = text.find(START)
    end = text.find(END)
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"README needs the markers {START!r} and {END!r}, in that order")
    return f"{text[: start + len(START)]}\n{table}\n{text[end:]}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.table")
    parser.add_argument("--check", action="store_true", help="exit 1 if the README is stale")
    parser.add_argument("--readme", type=Path, default=README)
    args = parser.parse_args(argv)

    raw = args.readme.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in raw else "\n"
    current = raw.replace("\r\n", "\n")
    try:
        wanted = replace_table(current, render(load_baseline(), load_thresholds()))
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.check:
        if wanted != current:
            print("README results table is out of date: run python -m evals.table", file=sys.stderr)
            return 1
        print("README results table matches the baseline.")
        return 0
    args.readme.write_bytes(wanted.replace("\n", newline).encode("utf-8"))
    print(f"Updated {args.readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
