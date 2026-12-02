"""Every scorer gets a known-good and a known-bad case (epics E5.6)."""

import pytest

from agentlab.rag.agent import REFUSAL
from evals import scorers

# --- retrieval ------------------------------------------------------------------------------


def test_hit_at_k():
    assert scorers.hit_at_k([9, 4, 2], {4}, k=2) == 1.0
    assert scorers.hit_at_k([9, 8, 4], {4}, k=2) == 0.0  # hit is outside the top k
    assert scorers.hit_at_k([], {4}, k=5) == 0.0


def test_reciprocal_rank():
    assert scorers.reciprocal_rank([4, 9], {4}) == 1.0
    assert scorers.reciprocal_rank([9, 8, 4], {4, 7}) == pytest.approx(1 / 3)
    assert scorers.reciprocal_rank([9, 8], {4}) == 0.0


# --- normalisation and facts ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$1,900 Billion", "1900 billion"),
        ("120 percent", "120%"),
        ("120 per cent of GDP", "120% of gdp"),
        ("1.90 and 2.0 and 007", "1.9 and 2 and 7"),
        ("0.50", "0.5"),
        ("doesn’t   say", "doesn't say"),
    ],
)
def test_normalise(raw, expected):
    assert scorers.normalise(raw) == expected


@pytest.mark.parametrize(
    ("answer", "fact"),
    [
        ("The deficit is $1.9 trillion [p. 4].", "1.9 trillion"),
        ("Debt reaches 120 percent of GDP.", "120%"),
        ("Outlays total $7,000 billion.", "7000 billion"),
        ("It was 1.90 trillion.", "1.9 trillion"),
    ],
)
def test_fact_present(answer, fact):
    assert scorers.contains_fact(answer, fact)


@pytest.mark.parametrize(
    ("answer", "fact"),
    [
        ("The deficit is $11.9 trillion.", "1.9 trillion"),  # not inside a larger number
        ("The deficit is $1.95 trillion.", "1.9 trillion"),
        ("Debt reaches 12 percent.", "120%"),
        ("The deficit is 1.9 billion.", "1.9 trillion"),
    ],
)
def test_fact_absent(answer, fact):
    assert not scorers.contains_fact(answer, fact)


def test_facts_present_is_a_share():
    answer = "Deficit $1.9 trillion; debt 120 percent of GDP."
    assert scorers.facts_present(answer, ["1.9 trillion", "120%"]) == 1.0
    assert scorers.facts_present(answer, ["1.9 trillion", "2036"]) == 0.5
    assert scorers.facts_present(answer, []) == 1.0


# --- refusals and citations -----------------------------------------------------------------


def test_refusal():
    assert scorers.is_refusal(REFUSAL)
    assert scorers.is_refusal("Sorry. The document doesn’t say.")
    assert not scorers.is_refusal("The deficit is $1.9 trillion [p. 4].")


def test_refusal_correct():
    assert scorers.refusal_correct(REFUSAL, answerable=False) == 1.0
    assert scorers.refusal_correct("It's 42 [p. 1].", answerable=False) == 0.0
    assert scorers.refusal_correct("It's 42 [p. 1].", answerable=True) == 1.0
    assert scorers.refusal_correct(REFUSAL, answerable=True) == 0.0


def test_cited_pages():
    text = "A [p. 4]. B [p. 12; p. 13]. C [pp. 7]. Not a cite: p. 99."
    assert scorers.cited_pages(text) == {4, 12, 13, 7}


def test_citations_grounded():
    assert scorers.citations_grounded("A [p. 4]. B [p. 5].", {4, 5, 6}) == 1.0
    assert scorers.citations_grounded("A [p. 4]. B [p. 8].", {4, 5}) == 0.0  # p. 8 not retrieved
    assert scorers.citations_grounded("No citation at all.", {4}) == 0.0


# --- agents ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "number"),
    [
        ("Answer: 42", 42),
        ("First 6*7 = 42, then add 1.\nAnswer: **43**", 43),
        ("Answer: -63", -63),
        ("Answer: 1,157.625", 1157.625),
        ("The result is 0.125.", 0.125),
        ("No numbers here.", None),
    ],
)
def test_final_number(answer, number):
    assert scorers.final_number(answer) == number


def test_number_matches():
    assert scorers.number_matches("Answer: 0.125", 0.125) == 1.0
    assert scorers.number_matches("Answer: 1157.6250000001", 1157.625) == 1.0
    assert scorers.number_matches("Answer: 1157.6", 1157.625) == 0.0
    assert scorers.number_matches("I can't do that.", 4) == 0.0


def test_trajectory_match():
    assert scorers.trajectory_match(["subtract", "multiply"], ["subtract", "multiply"]) == 1.0
    assert scorers.trajectory_match(["multiply", "subtract"], ["subtract", "multiply"]) == 0.0
    assert scorers.trajectory_match([], ["add"]) == 0.0


def test_contains_all():
    assert scorers.contains_all("Milk, EGGS and bread", ["milk", "eggs", "bread"]) == 1.0
    assert scorers.contains_all("milk and eggs", ["milk", "eggs", "bread"]) == pytest.approx(2 / 3)
    assert scorers.contains_all("anything", []) == 1.0
