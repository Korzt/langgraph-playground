"""LLM-as-judge for faithfulness: does the answer stay within the retrieved context?

Report-only until checked against hand labels (`agreement`), and never the model being
judged (the spec, §6.2).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

VERDICT = re.compile(r"VERDICT:\s*(faithful|unfaithful)\b", re.IGNORECASE)


def parse_verdict(text: str) -> float | None:
    """1.0 faithful, 0.0 unfaithful, None if the judge didn't give a verdict."""
    matches = VERDICT.findall(text)
    if not matches:
        return None
    return 1.0 if matches[-1].lower() == "faithful" else 0.0


def judge_faithfulness(
    model: BaseChatModel, system: str, question: str, context: str, answer: str
) -> float | None:
    request = (
        f"Question:\n{question}\n\nRetrieved context:\n{context or '(nothing retrieved)'}"
        f"\n\nAnswer to judge:\n{answer}"
    )
    response = model.invoke([SystemMessage(system), HumanMessage(request)])
    return parse_verdict(str(response.content))


@dataclass(frozen=True)
class Agreement:
    n: int
    agreement: float  # share of labelled items where the judge matched the label
    kappa: float  # Cohen's kappa: agreement beyond chance
    unparsed: int  # verdicts the judge failed to give (counted as disagreement)


def agreement(verdicts: Sequence[float | None], labels: Sequence[bool]) -> Agreement:
    if len(verdicts) != len(labels) or not labels:
        raise ValueError("Need one verdict per label, and at least one label")
    judged = [None if v is None else v == 1.0 for v in verdicts]
    n = len(labels)
    observed = sum(j == label for j, label in zip(judged, labels, strict=True)) / n
    judge_yes = sum(j is True for j in judged) / n
    label_yes = sum(labels) / n
    chance = judge_yes * label_yes + (1 - judge_yes) * (1 - label_yes)
    kappa = 1.0 if chance == 1 else (observed - chance) / (1 - chance)
    return Agreement(n, observed, kappa, sum(j is None for j in judged))
