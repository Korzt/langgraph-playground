"""Run a suite N times per item and summarise: means, spread, pass rates, flaky items."""

from __future__ import annotations

import os
import statistics
import subprocess
import traceback
from collections.abc import Callable
from datetime import UTC, datetime

from evals.suites import REPORT_ONLY, Context, ItemRun, judge_runs


def git_sha() -> str:
    """This commit; from git, else GitHub's env (e.g. in a container without git)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short=7", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return os.environ.get("GITHUB_SHA", "")[:7] or "unknown"


def safe_run(run_item: Callable, item, ctx: Context) -> ItemRun:
    """A crash in one item is recorded as a failed run, not the end of the eval."""
    try:
        return run_item(item, ctx)
    except Exception as error:  # noqa: BLE001 - any failure is a result here
        last = traceback.format_exception_only(error)[-1].strip()
        return ItemRun(scores={}, passed=False, error=last)


def mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def summarise_item(item, runs: list[ItemRun]) -> dict:
    metrics = sorted({name for run in runs for name in run.scores})
    return {
        "id": item.id,
        "pass_rate": mean([1.0 if run.passed else 0.0 for run in runs]),
        "scores": {m: mean([run.scores.get(m, 0.0) for run in runs]) for m in metrics},
        "latency_s": mean([run.latency_s for run in runs]),
        "tokens": mean([float(run.tokens) for run in runs]),
        "errors": [run.error for run in runs if run.error],
        "outputs": [run.output for run in runs],
    }


def run_suite(
    suite: str, run_item: Callable, items: list, ctx: Context, repeats: int, meta: dict
) -> dict:
    """Run every item `repeats` times. Returns the result dict written to JSON."""
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    runs = {item.id: [safe_run(run_item, item, ctx) for _ in range(repeats)] for item in items}
    if ctx.judge is not None:
        judge_runs([run for item_runs in runs.values() for run in item_runs], ctx)
    item_results = [summarise_item(item, runs[item.id]) for item in items]

    metric_names = sorted({m for result in item_results for m in result["scores"]})
    metrics = {}
    spread = {}
    for name in metric_names:
        # Items that never produced this metric (e.g. facts on unanswerable questions) don't
        # count; items whose runs all crashed do, as zeros.
        scored = [r for r in item_results if name in r["scores"] or r["errors"]]
        metrics[name] = mean([r["scores"].get(name, 0.0) for r in scored])
        per_repeat = [
            mean([runs[r["id"]][i].scores.get(name, 0.0) for r in scored]) for i in range(repeats)
        ]
        spread[name] = {
            "min": min(per_repeat),
            "max": max(per_repeat),
            "stdev": statistics.pstdev(per_repeat),
        }
    metrics["pass_rate"] = mean([r["pass_rate"] for r in item_results])

    return {
        "suite": suite,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "repeats": repeats,
        **meta,
        "metrics": metrics,
        "spread": spread,
        "report_only": sorted(REPORT_ONLY & set(metrics)),
        "flaky": [r["id"] for r in item_results if 0.0 < r["pass_rate"] < 1.0],
        "failing": [r["id"] for r in item_results if r["pass_rate"] == 0.0],
        "latency_s": mean([r["latency_s"] for r in item_results]),
        "items": item_results,
    }


def markdown(result: dict, gate: list[str] | None = None, notes: list[str] | None = None) -> str:
    model = result.get("model") or {}
    prompts = ", ".join(f"{name} v{version}" for name, version in result.get("prompts", {}).items())
    header = " · ".join(
        [
            f"Model `{model.get('provider', '-')}:{model.get('name', '-')}`",
            f"prompts {prompts or '-'}",
            f"{len(result['items'])} items × {result['repeats']}",
            f"commit `{result['git_sha']}`",
        ]
    )
    lines = [
        f"### Eval: {result['suite']}",
        "",
        header,
        "",
        "| Metric | Mean | Min | Max |",
        "|---|---|---|---|",
    ]
    for name, value in result["metrics"].items():
        spread = result["spread"].get(name)
        low, high = (f"{spread['min']:.3f}", f"{spread['max']:.3f}") if spread else ("", "")
        label = f"{name} (report only)" if name in result["report_only"] else name
        lines.append(f"| {label} | {value:.3f} | {low} | {high} |")
    lines.append("")
    device = result.get("device")
    where = ""
    if device:
        where = f" on {device['placement']} ({device['vram_share']:.0%} in VRAM"
        where += f", {device['gpu']})" if device.get("gpu") else ")"
    lines.append(f"Mean latency per item: {result['latency_s']:.2f}s{where}")
    if result["flaky"]:
        lines.append(f"Flaky (passed some runs): {', '.join(result['flaky'])}")
    if result["failing"]:
        lines.append(f"Failing every run: {', '.join(result['failing'])}")
    for note in notes or []:
        lines.append(f"Note: {note}")
    if gate is not None:
        lines.append("")
        lines.append("**Gate: passed**" if not gate else "**Gate: FAILED**")
        lines.extend(f"- {failure}" for failure in gate)
    return "\n".join(lines) + "\n"
