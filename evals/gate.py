"""Thresholds and regression: what makes an eval run fail.

`thresholds.toml` holds, per suite, a minimum per metric and a tolerance per metric:

    [rag]
    facts_present = 0.70

    [rag.tolerance]
    facts_present = 0.05

A run fails if a metric is below its minimum, or has dropped by more than its tolerance
since the baseline. The regression check only compares runs on the same dataset: a
dataset change resets the baseline.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from evals.datasets import EVALS_DIR

THRESHOLDS = EVALS_DIR / "thresholds.toml"
BASELINE = EVALS_DIR / "results" / "baseline.json"


def load_thresholds(path: Path | None = None) -> dict:
    path = THRESHOLDS if path is None else path  # read at call time, not definition time
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def load_baseline(path: Path | None = None) -> dict:
    path = BASELINE if path is None else path
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def check(result: dict, thresholds: dict, baseline: dict) -> tuple[list[str], list[str]]:
    """Returns `(failures, notes)`. An empty `failures` means the gate passed."""
    suite = result["suite"]
    metrics = result["metrics"]
    report_only = set(result.get("report_only", ()))
    rules = thresholds.get(suite, {})
    tolerances = rules.get("tolerance", {})
    failures: list[str] = []
    notes: list[str] = []

    for name, minimum in rules.items():
        if name == "tolerance" or name in report_only:
            continue
        if name not in metrics:
            failures.append(f"{name}: missing from the results (threshold {minimum})")
        elif metrics[name] < minimum:
            failures.append(f"{name} {metrics[name]:.3f} is below the threshold {minimum}")

    base = baseline.get(suite)
    if base is None:
        notes.append(f"No baseline for {suite}; regression check skipped.")
    elif base["dataset"]["sha256"] != result["dataset"]["sha256"]:
        notes.append("Dataset differs from the baseline's; regression check skipped.")
    else:
        for name, tolerance in tolerances.items():
            if name in report_only or name not in metrics or name not in base["metrics"]:
                continue
            drop = base["metrics"][name] - metrics[name]
            if drop > tolerance:
                failures.append(
                    f"{name} dropped {drop:.3f} from the baseline "
                    f"({base['metrics'][name]:.3f} → {metrics[name]:.3f}; tolerance {tolerance})"
                )
    return failures, notes


def baseline_entry(result: dict) -> dict:
    """What the baseline keeps per suite: everything but the per-item details."""
    return {key: value for key, value in result.items() if key != "items"}
