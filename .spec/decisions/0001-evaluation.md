# 0001: How the agents and RAG are evaluated

Status: Accepted 2026-12-02 for the design. Still to come: the RAG questions (once the
document is in the repo) and the threshold values, set at the first baseline (epics E5.8)
and recorded at the end.

## Context

The repo claims agents and RAG that work. A claim like that needs a number, a way to
reproduce it, and a gate that fails when it gets worse. The models are open-source models
on a local GPU or CPU, so answers can vary between runs and the scoring has to be cheap,
repeatable and explainable when it fails.

## Decision

### Datasets

Versioned JSONL in `evals/`, reviewed like code and validated on load:

- `rag/questions.jsonl`: 25–40 questions over the CBO *Budget and Economic Outlook: 2026 to
  2036*, written by hand against the document. Each answerable item lists the facts a
  correct answer must contain (numbers with units and years) and the pages that hold them.
  Types: `single`, `multi-hop` (facts from more than one page) and `unanswerable`, where
  the right answer is the fixed refusal.
- `agents/tasks.jsonl`: 12 calculator tasks with the exact result and the valid tool
  sequences (more than one where the order genuinely doesn't matter), and 4 drafter tasks
  with the file that must be saved and text it must contain.

Each result records the dataset's hash (line endings normalised). A dataset change resets
the baseline instead of being read as a regression.

### Scorers: deterministic first

| Suite | Metric | Scorer |
|---|---|---|
| retrieval | `hit_at_k`, `reciprocal_rank` | Expected page among the top k retrieved chunks; 1/rank of the first one |
| rag | `facts_present` | Share of required facts in the answer, after normalising case, `$`, thousands separators, `percent`, and number forms |
| rag | `citations_grounded` | Cites at least one `[p. N]`, and every cited page was retrieved |
| rag | `refusal_correct` | Refuses exactly when the question is unanswerable |
| agents | `answer_correct` | Final number equals the expected result |
| agents | `trajectory_match` | Tools called in one of the valid orders |
| agents | `file_saved`, `content_correct` | The drafter saved the file, with the required text |
| rag (report only) | `faithfulness` | LLM judge: does the answer stay within the retrieved text |
| agents (report only) | `steps` | Model calls per task |

Plain-code scorers carry the gate because they give the same score for the same answer,
cost nothing, and a failure points at a specific fact, page or tool call. Their weakness is
recall: a correct answer in different words can miss a fact. That is handled in the dataset
(facts are short numbers and names, not sentences) rather than by a model.

Citation and refusal parsing live in `agentlab.rag.agent`, shared by the API and the
scorers, so the service and the eval read answers the same way.

### Non-determinism

Each item runs N times (3 by default). The report gives each metric's mean and its spread
across repeats, each item's pass rate, and lists flaky items (passed some runs) separately
from failing ones (passed none). A crash in one item is recorded as a failed run, not the
end of the eval.

### The gate

`evals/thresholds.toml`, per suite:

- **Minimums**, set just below the default model's baseline, so the gate catches real
  drops without failing on run-to-run noise.
- **Tolerances**: the largest drop from the committed baseline allowed per metric, even
  above the minimum. 0 for retrieval (no model, fully deterministic), 0.10 for most model
  metrics, 0.15 for the trajectory, which varies most between runs.

Report-only metrics are never gated. The baseline comes from the full dataset only (the
runner refuses a subset), and the README's results table is generated from it, with a test
that fails if they disagree.

### Where it runs: locally, not in CI

The evals run on the developer's machine against Ollama (`python -m evals run --check`),
before a prompt, tool or agent change is kept. CI runs no model and makes no AI calls
(decided 2026-12-02): no hosted model, nothing to pay for, and no multi-gigabyte model or
Ollama download per run. CI does run the harness's own unit tests (scorers, runner, gate)
with a fake model, and the test that keeps the README's results table in line with the
baseline.

Latency is recorded with the device the model ran on, so CPU and GPU timings are never
compared as if equal.

### When the judge is trusted

The faithfulness judge uses `prompts/judge-faithfulness.md` and a larger model than the one
being judged (the runner refuses the same model). It runs in a second pass, after all the
answers, so the two models aren't swapped in and out of VRAM per item: a 7B model and a
14B judge don't fit in 12 GB together. It stays **report only** until
`python -m evals judge-check` on 10 hand-labelled answers shows at least 9 of 10 in
agreement and Cohen's kappa of at least 0.6. Below that, a judge score is a lead to read
the answer, not a verdict. A judge that gives no verdict counts as no score, not a pass.

## Alternatives considered

- **LLM judge for everything** (correctness, citations): flexible wording, but slower,
  needs a second, larger model, varies between runs, and its errors are hard to explain.
  Kept for the one thing plain code can't check: whether the answer stays within its
  sources.
- **Embedding similarity to a reference answer**: no single threshold separates a right
  number from a wrong one in the same sentence.
- **One run per item**: a sampled model can pass and fail the same item on the same
  prompt. One run would make the gate a coin toss on those items, and hide which they are.
- **Model evals in CI** (Ollama on the GitHub runner, a small model on CPU): automatic, but
  each run downloads Ollama (~1.6 GB) and a model, the CPU runner forces a weaker model than
  the one used, and CI is kept free of AI calls. Rejected 2026-12-02.
- **Eval framework** (Ragas, DeepEval): their main metrics are LLM-judged. A small harness
  shows the method and keeps the gate deterministic.

## Consequences

- Wording that hides a required fact (rounded numbers, "trillion" spelled differently) is
  scored wrong. The normaliser covers the common forms; the rest is fixed in the dataset.
- Nothing stops a change that skips the eval from merging: the gate is a local habit, not a
  CI check. The results table and baseline in the repo show when it was last run.
- Prompt and tool changes go through the eval: a change is kept only if the suite holds or
  improves.

## Thresholds

To be filled in at the first baseline (E5.8): the default model's baseline per metric, the
minimum chosen below it, and why.
