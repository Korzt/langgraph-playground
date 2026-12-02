"""Deterministic scorers. Pure functions: same input, same score, no model involved.

These carry the CI gate. The LLM judge (`judge.py`) only reports until it's been checked
against hand labels (see the spec, §6.2).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

# Shared with the API, so the eval and the service read answers the same way.
from agentlab.rag.agent import cited_pages, is_refusal

__all__ = [
    "citations_grounded",
    "cited_pages",
    "contains_all",
    "contains_fact",
    "facts_present",
    "final_number",
    "hit_at_k",
    "is_refusal",
    "normalise",
    "number_matches",
    "reciprocal_rank",
    "refusal_correct",
    "trajectory_match",
]

# --- Retrieval ------------------------------------------------------------------------------


def hit_at_k(retrieved_pages: Sequence[int], expected_pages: Collection[int], k: int) -> float:
    """1.0 if any of the first `k` retrieved chunks is on an expected page."""
    return 1.0 if any(page in expected_pages for page in retrieved_pages[:k]) else 0.0


def reciprocal_rank(retrieved_pages: Sequence[int], expected_pages: Collection[int]) -> float:
    """1/rank of the first chunk on an expected page; 0.0 if none. Its mean is MRR."""
    for rank, page in enumerate(retrieved_pages, start=1):
        if page in expected_pages:
            return 1.0 / rank
    return 0.0


# --- Text normalisation ---------------------------------------------------------------------

_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_SPACES = re.compile(r"\s+")


def _canonical_number(match: re.Match) -> str:
    """1.90 → 1.9, 2.0 → 2, 007 → 7; 0.5 stays 0.5."""
    whole, _, fraction = match.group(0).partition(".")
    whole = whole.lstrip("0") or "0"
    fraction = fraction.rstrip("0")
    return f"{whole}.{fraction}" if fraction else whole


def normalise(text: str) -> str:
    """Lower-case; drop '$' and thousands separators; 'percent' → '%'; 1.90 → 1.9."""
    text = text.lower().replace("’", "'").replace("$", "")
    text = _THOUSANDS.sub("", text)
    text = re.sub(r"\s*(?:percent|per cent)\b", "%", text)
    text = re.sub(r"\s+%", "%", text)
    text = _NUMBER.sub(_canonical_number, text)
    return _SPACES.sub(" ", text).strip()


def contains_fact(answer: str, fact: str) -> bool:
    """Whether the normalised fact appears in the normalised answer as a whole token run
    (so "1.9" doesn't match inside "11.9" or "1.95")."""
    pattern = r"(?<![\w.])" + re.escape(normalise(fact)) + r"(?!\w)(?!\.\d)"
    return re.search(pattern, normalise(answer)) is not None


def facts_present(answer: str, facts: Sequence[str]) -> float:
    """Share of the required facts the answer contains (1.0 when there are none)."""
    if not facts:
        return 1.0
    return sum(contains_fact(answer, fact) for fact in facts) / len(facts)


# --- Refusals and citations -----------------------------------------------------------------


def refusal_correct(answer: str, answerable: bool) -> float:
    """1.0 when the answer refuses exactly when it should."""
    return 1.0 if is_refusal(answer) != answerable else 0.0


def citations_grounded(answer: str, retrieved_pages: Collection[int]) -> float:
    """1.0 when the answer cites at least one page and every cited page was retrieved."""
    pages = cited_pages(answer)
    return 1.0 if pages and pages <= set(retrieved_pages) else 0.0


# --- Agents ---------------------------------------------------------------------------------

_ANSWER_LINE = re.compile(r"answer:\s*\**\s*(-?[\d,]*\.?\d+(?:e[-+]?\d+)?)", re.IGNORECASE)
_ANY_NUMBER = re.compile(r"-?[\d,]*\.?\d+(?:e[-+]?\d+)?", re.IGNORECASE)


def final_number(answer: str) -> float | None:
    """The number after "Answer:", or else the last number in the text."""
    match = _ANSWER_LINE.search(answer)
    found = match.group(1) if match else (_ANY_NUMBER.findall(answer) or [None])[-1]
    if found is None:
        return None
    try:
        return float(found.replace(",", ""))
    except ValueError:
        return None


def number_matches(answer: str, expected: float, tolerance: float = 1e-6) -> float:
    value = final_number(answer)
    if value is None:
        return 0.0
    return 1.0 if abs(value - expected) <= tolerance * max(1.0, abs(expected)) else 0.0


def trajectory_match(actual: Sequence[str], expected: Sequence[str]) -> float:
    """1.0 when the tools were called in exactly the expected order."""
    return 1.0 if list(actual) == list(expected) else 0.0


def contains_all(text: str, needles: Sequence[str]) -> float:
    """Share of `needles` found in `text`, case-insensitively."""
    if not needles:
        return 1.0
    lowered = text.lower()
    return sum(needle.lower() in lowered for needle in needles) / len(needles)
