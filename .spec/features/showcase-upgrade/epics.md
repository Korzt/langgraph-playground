# Showcase upgrade: epics

Source: [spec.md](spec.md). Status 2026-12-02:
- **E0 in progress.** E0.1 done (no key in history). E0.2 (gitleaks) deferred: run before
  anything is pushed. E0.4 done (CBO *Budget and Economic Outlook*). E0.5 done (Open
  questions 2–7 decided; agents are rewritten, four capabilities kept). Open: E0.3 models
  (needs Ollama and a shell).
- **E1 done (uncommitted)** on branch `showcase-upgrade`. `.env` untracked, PDF removed,
  `.gitignore`, `.env.example` (draft), pinned `requirements.txt` / `requirements-dev.txt`
  (pip-tools 7.7.0), Python 3.12. Fresh 3.12.10 venv: install, imports and `pip check`
  clean. `langchain-community` dropped (being sunset); see spec §3.5.
- **Blocked:** E0.3 needs Ollama, which isn't installed on this machine.
- **Spec §3 and E2 revised** for the agent rewrite (shared tool loop, servers in the
  package, RAG with page citations and refusals).
- **E1 committed** (`edd1251`).
- **E2 committed** (`b69ed31`).
- **E3 done.** 101 tests in `tests/` (105 after E4), all pass with no `GOOGLE_API_KEY`
  and network blocked (autouse fixture; loopback only). Coverage 90% on `agentlab`
  (branch); 97% once E4 added tests for the CLI `main`s. One `integration` test starts the arithmetic
  server over stdio; without it the suite runs in ~3 s. Broken-route check done: sending
  tool calls to END fails 6 loop tests.
- **E2 code (as written):** Package `src/agentlab/` (config, models, prompts,
  shared loop, calculator, MCP agent + servers, drafter, RAG), `prompts/` v1,
  `.env.example` final, `agents/` and `mcp-servers/` deleted, interim README. Checked by
  scripted runs with a fake model and real fastembed: loop routing, tool error, unknown
  tool, bad arguments, step limit; MCP arithmetic over stdio; drafter state, path
  rejection, end on save; ingest, store reuse, rebuild on chunk change, page-tagged
  retrieval, empty result; no import-time side effects; ruff clean. These become E3 tests.
- **E2 open:** CBO PDF (cbo.gov blocks scripted downloads; browser download, see
  `resources/SOURCES.md`); the hand checks against Ollama and Gemini (need E0.3).
- **E3 committed** (`3e83153`).
- **E4.1–E4.2 done locally (uncommitted).** `ci.yml` calls `python.yml@v1` (install
  `requirements*.txt` + editable package, 70% gate, `publish-image`). Coverage `omit` for
  `tests/`, since the template runs `pytest --cov=.`. Reproduced the lint and test jobs in a
  fresh venv with the template's pins (ruff 0.17.6, pytest-cov 7.1.0): lint clean, 105
  passed, coverage 97.1%. Found on the way: `--cov=.` silently drops never-imported files
  (`rag/__main__.py` was missing, 93.7% looked better than the real 90%); fixed by testing
  every CLI `main()`. `.dockerignore` added for the image job.
- **E4 committed** (`001b5e3`), plus `bcfbd50`: requirements compiled with
  `uv pip compile --universal` (pip-compile pinned `pywin32` on Windows, which broke the
  Linux CI install and the Docker build; on Linux it pinned `uvloop`, which breaks
  Windows). Checked in `python:3.12-slim` (CI lint + tests, 97.1%), a fresh Windows venv,
  and `docker build` (2.07 GB; E7 slims it).
- **E5 code done (uncommitted).** `evals/`: datasets (validated JSONL, CRLF-proof hash,
  tag subsets), scorers, suites (`retrieval` with no chat model, `rag`, `agents`), runner
  (N repeats, per-item pass rate, spread, flaky and failing items, crashes recorded not
  fatal), gate (thresholds + regression, skipped on a dataset change), judge (report-only,
  `judge-check` for agreement and kappa), CLI (`python -m evals run|judge-check`, JSON and
  markdown, `$GITHUB_STEP_SUMMARY`, `--update-baseline` refuses subsets). Agent tasks: 12
  calculator (alternative valid tool paths allowed) and 4 drafter, 5 tagged `pr`. 74 new
  tests (179 total, 97%); every scorer has a pass and a fail case.
- **E5 committed** (`4283a36`).
- **E6 workflows written (uncommitted).** `ci.yml`: `eval-data` + `retrieval-eval` (skips
  with a notice until the question set exists; fastembed model and `.chroma` cached).
  `eval.yml`: dispatch (suites, subset, repeats), weekly schedule, PRs touching
  `prompts/`, `evals/`, `src/agentlab/`; Ollama 0.40.19 via install script, model cached
  by name + registry digest, step and job timeouts, concurrency group, results artifact,
  job summary, no secrets. Suite-selection script checked for every trigger (a run left
  with no suites fails). actionlint + shellcheck clean. README badges and Evals section.
- **E6 committed** (`e2e3b32`).
- **E7 written.** `agentlab.api` (FastAPI: `POST /ask` with answer, cited
  and retrieved pages, refusal flag; `GET /health`; 502 when the model fails; 422 on bad
  input; store built at start-up). Citation and refusal parsing moved into
  `agentlab.rag.agent`, shared by the API and the scorers. Dockerfile: multi-stage, no Rust,
  non-root, embedding model baked in, HEALTHCHECK. Go server: `DATA_PATH`/`PORT`, `/health`,
  `-healthcheck` flag; distroless image 15 MB, healthy, non-root (checked).
  `compose.yaml` (ollama + health check, one-shot `ollama-pull`, products, api; no `.env`
  needed) and GPU overrides (`compose.gpu.yaml`, `compose.rocm.yaml` marked untested,
  `compose.host-ollama.yaml` switching the bundled Ollama off via a profile); all four
  combinations validated with `docker compose config`. `evals/device.py` +
  `scripts/ollama-device.sh`: VRAM share and GPU name recorded in eval results. CI smoke
  job (skips until the PDF is committed): asserts a non-empty answer and retrieved pages,
  not a citation (a 3B model on CPU won't cite reliably; the RAG eval scores citations).
  README: Docker-first run, GPU section. 197 tests.
- **First real eval (2026-12-02):** agents suite, full set ×1, `qwen2.5:3b` on CPU in
  Docker (Ollama 0.40.19): pass rate 0.44, answer correct 0.83, trajectory 0.50, drafter
  file saved 0.75 but content 0.25; ~5 s per item, ~5.5 min with install. Findings, to
  report not hide (review note 6):
  - Calculator: several calls per step with guessed or placeholder intermediate values
    (`multiply(a=result_of_previous_step, …)`, `add(12, 15)` before 12 was computed), a
    wrong op (`divide(12, 3)` for "+ 3"), and stopping before the last step.
  - Drafter: the model writes the document into its chat reply instead of calling
    `update`, so it saves an empty file. A first guess (parallel `update` + `save` reading
    stale state) was wrong for these failures, but it is a real hazard: the loop now has
    `sequential_tools`, on for the drafter, with a regression test.
  - Open choices, not made: a `save` that refuses an empty document (tool feedback), and
    prompt changes; both would move eval scores, so they go through the eval (and E5.8).
- **E7 committed** (`c205c7b`), with the first-eval fixes (`describe_calls`, `sequential_tools`).
- **E8 drafted (uncommitted).** README rewritten for the flagship tier: pitch, badges,
  "What it shows" naming the yardstick capabilities with links, stack line, two Mermaid
  diagrams (agent loop, eval loop), Results (generated table + a paragraph on the first
  run's failures), how to run (Compose first, GPU, without Docker, evals), What I'd do
  next (5), credits saying what's new. `evals/table.py` (`python -m evals.table [--check]`,
  stdlib only, keeps CRLF/LF) renders the table from `baseline.json` between markers;
  `tests/test_table.py` checks the real README, so the CI test job fails on drift (no
  separate job). Decision record `.spec/decisions/0001-evaluation.md` (datasets, scorers,
  why deterministic first, N runs, gate, judge trust bar: ≥9/10 agreement and kappa ≥0.6;
  thresholds section filled at E5.8). 210 tests.
- **E8 open:** F1 visual (screenshot of a cited `/ask` answer: needs the PDF and a real
  model); the results table shows "no baseline" until E5.8, and §7.4 wants the larger
  model's row too (run locally; the generator reads only `baseline.json`, so that row
  needs a second source or a hand-kept line); E8.8 metadata below, **apply after
  review**:
  - Description: "LangGraph agents and a RAG service on a local open-source model, with an
    eval harness that gates them in CI."
  - Topics: `langgraph`, `langchain`, `rag`, `llm-evaluation`, `ai-agents`, `mcp`,
    `ollama`, `fastapi`, `chromadb`, `docker-compose`, `github-actions`, `python`.
- **GPU check and model comparison (2026-12-02, input to E0.3).** Docker Desktop (WSL2)
  sees the RTX 3060 (driver 617.42): `docker run --gpus all` with Ollama 0.40.19;
  `ollama-device.sh` shows both models 100% in VRAM (7B 4.8 GB, 3B 2.2 GB). The script
  needed a fix: on Windows `python3` is the Store stub, so it now uses the first Python
  that runs. Not yet run: the full `compose.gpu.yaml` stack (the API needs the PDF).
  Agents suite, full set ×3, GPU, temperature 0, prompts v1, commit `98fa5e8`:

  | Model | Pass rate | Answer | Trajectory | File saved | Content | Latency/item | Spread |
  |---|---|---|---|---|---|---|---|
  | `qwen2.5:3b` | 0.52 | 0.72 | 0.61 | 0.75 | 0.25 | 2.0 s | answer 0.67–0.83; 1 flaky item |
  | `qwen2.5:7b` | 0.88 | 0.92 | 0.92 | 1.00 | 0.88 | 1.2 s | none: identical runs |

  - 7B fails every run on `react-compound-growth` (computes 1.05³, stops before × 1000)
    and `drafter-load-and-append` (loads, then saves without the new line). Real model
    errors; the tasks are right.
  - 3B drafter failures as on CPU: saves an empty document. The 3B varies between runs
    even at temperature 0; the 7B doesn't. N=3 stays.
  - The 3B scored 0.44 on CPU ×1 and 0.52 on GPU ×3: CPU and GPU outputs differ, so a
    baseline is only compared with runs on the same device (recorded in each result).
  - Suggested for E0.3 (needs the user's call): `qwen2.5:7b` as the default (clear gap,
    fits 12 GB with room); judge `qwen2.5:14b` (~9 GB, fits). No CI model any more (below).
- **No LLM-related work in CI (user decision, 2026-12-02; spec §7 rewritten).** No chat
  model, embedding model, AI call or model download in CI, nothing paid. Removed:
  `eval.yml`, the retrieval-eval and `eval-data` jobs, the smoke job, the eval CLI's
  `$GITHUB_STEP_SUMMARY` output. The Dockerfile no longer bakes in the embedding model: it
  is fetched on first start into the API's data volume (Compose volume renamed `chroma` →
  `app-data`, holds the store and the model). Checked: image builds with no model download
  (992 MB, was 1.12 GB); as uid 10001 on a fresh volume the model downloads and embeds
  (384 dims). CI is now the template job only: lint, offline tests (incl. the README table
  check), image build and GHCR push from `main`. The image stays published; it runs the API
  and needs an Ollama to point at (and the PDF committed, or it fails at start-up). README,
  decision record (now "Where it runs: locally, not in CI", plus the rejected alternative)
  and `thresholds.toml` updated. E6 is replaced by local runs; E7.6 smoke job dropped.
- **Judge in a second pass (2026-12-02).** The 7B (4.8 GB) and a 14B judge (~9–10 GB,
  estimated) don't fit in the 3060's 12 GB together; judging inline swapped them per item.
  `run_rag` now stores the judge input and `runner.run_suite` judges every run after all
  the answers (`suites.judge_runs`), so the judge loads once. A judge error logs a warning
  and leaves that answer unscored. Tests: order (all answers, then all verdicts), failure.
  Not yet checked on real models (the RAG suite needs the PDF).
- **E0.2 done (2026-12-02): gitleaks clean.** gitleaks v8.30.1 in Docker
  (`ghcr.io/gitleaks/gitleaks`), `git` mode over all 19 commits on every branch
  (`git rev-list --all`): no leaks. A `dir` scan of the working tree found 74 hits, all in
  `.venv/` (third-party packages' test keys); `.venv/` and `.env` are git-ignored, so none
  can be committed. Run again before the first push if history changes.
- **E0.3 decided (user, 2026-12-02): `qwen2.5:3b` default, `qwen2.5:7b` judge.** Small on
  purpose: no more large downloads, the project is for learning, tuning to a model comes
  later. Both were already pulled; together they fit in VRAM (7.5 GB). The judge defaults
  to `qwen2.5:7b` on Ollama (`JUDGE_MODEL` overrides). Compose, `.env.example`, README and
  config updated. The README notes the 7B's 0.88 for anyone who wants better answers.
- **E7 open:** `docker compose up` answering a real question (needs the PDF); the full
  `compose.gpu.yaml` stack on the RTX 3060.
- **E5 blocked:** E5.1 RAG questions (need the CBO PDF); E5.7 labels and E5.8 baseline
  runs and thresholds (need Ollama and E0.3 models).
- **E4 open, needs a push (review first):** E4.3 throwaway PRs (lint fail, coverage fail),
  E4.4 image on `:main` after merge, E4.5 consumers row in `github-actions` (after CI is
  green on `main`, so the badge works). The deferred gitleaks scan must pass before the
  first push.
Offline by default (self-hosted model on Ollama, local embeddings), decided 2026-12-02.

Work on a branch (`showcase-upgrade`). Nothing is pushed, tagged or made public without
review.

## Review notes on the spec

Things found while turning the spec into epics. The epics below take them into account.

1. **E0 can change the scope.** A key in history means revoke + `filter-repo` + force-push
   before anything else. A PDF that can't be redistributed means a new source document,
   and the RAG dataset is written against that one. Neither is worth starting E5 without.
2. **Restructure before tests.** Every agent does its work at import time, so there's
   nothing to test until E2 lands. E2 is behaviour-preserving; check it by running each CLI
   once by hand against the real model before and after.
3. **Deterministic scorers before the judge.** An LLM judge is itself non-deterministic and
   needs its own check (10 hand-labelled answers). Facts-present, hit@k and trajectory
   match carry the gate; the judge only reports until it's been checked.
4. **Datasets are code.** They're reviewed in PRs, and a dataset change resets the baseline
   (recorded in the result file), so a score can't rise just because questions got easier.
5. **No secrets at all** (offline by default, decided 2026-12-02). The chat model runs on
   Ollama on the runner and embeddings run in-process, so every workflow, fork PRs
   included, runs without a key. The cost moves from money to time: CPU-only runners make
   the answer and agent evals slow, so PRs get a subset and the retrieval eval (no chat
   model) is the per-PR gate.
6. **Small models are worse at tool calling.** A ~3B model will drop or garble tool calls
   more often than Gemini. That's a finding to report, not hide: the agent suite's
   trajectory scores show it, and the README compares the two local sizes.
7. **No template change needed.** This repo consumes `python.yml@v1` as it is, so its
   onboarding doesn't wait on another `github-actions` release (plan: "onboardings that only
   consume can happen in any order").

## Test strategy

| Layer | Tool | What it covers | Epic |
|---|---|---|---|
| Unit | pytest + fake chat model | Graph routing, tool handling, step limit per agent | E3 |
| Unit | pytest | Drafter file tools and path checks; chunking; config | E3 |
| Unit | pytest + mocked `httpx` | MCP server tools, no network | E3 |
| Integration | pytest | Math MCP server over stdio through `langchain_mcp_adapters` | E3 |
| Gate | `python.yml@v1` | Lint, 70% coverage | E4 |
| Eval (offline) | pytest on `evals/` | Scorers on fixed inputs; runner with a fake model | E5 |
| Eval (live, local only) | `python -m evals run --check` | Retrieval, RAG and agent suites on Ollama, thresholds, regression | E5 |
| Stack (local only) | `docker compose up` | Ollama, API and Go server start; `/health`; one `/ask` answers | E7 |

The scorers are code that decides pass/fail, so they get their own unit tests (E5.6):
a known-good and a known-bad answer per scorer.

---

## E0. Checks before any work (spec §1)

**Stories**
- E0.1 `git ls-files .env` and `git log --all -p -- .env`. Record the result (not the key)
  in the spec's Open question 1. If a key appears: revoke it in Google AI Studio first,
  then `git filter-repo --path .env --invert-paths`, force-push, and re-clone.
  **Revoke and force-push need explicit approval.**
- E0.2 `gitleaks detect --log-opts="--all"`; record the result.
- E0.3 Choose the models (spec §1.3): a small and a larger open-source chat model on
  Ollama, both with tool calling and a licence that fits a public repo; a `fastembed`
  embedding model; the current Gemini names for the optional provider. Try the small one
  on the ReAct task by hand on a CPU to check it calls tools at all. Size the larger one
  for the RTX 3060 (12 GB, ~10 GB free; spec Open question 8): a 7–8B model at 4-bit as
  the default, plus one ~12–14B comparison run. Record the choices as
  the config defaults for E2.
- E0.4 Answer Open questions 2–3 (course, PDF). If the PDF has to go, pick the replacement
  document now.
- E0.5 Decide Open questions 4–7, or accept the recommendations.

**Acceptance**
- [x] Open questions 1–3 answered in the spec
- [ ] gitleaks clean (after any scrub) — deferred, must pass before any push
- [ ] Model names chosen

**Tests**: none (checks only).

---

## E1. Hygiene (spec §2)

**Stories**
- E1.1 Add `.gitignore` (spec §2.1); `git rm --cached .env` if tracked.
- E1.2 `requirements.in` with the corrected names (spec §2.3); compile to a pinned
  `requirements.txt` with `pip-compile`. Dev tools (pytest, ruff, pip-tools) go in
  `requirements-dev.in` → `requirements-dev.txt`.
- E1.3 Python 3.12 in the README and Dockerfile; confirm every pin installs on 3.12.
- E1.4 Remove the personal path (`RAG_Agent.py:75`); default `.chroma/` (becomes config in
  E2).
- E1.5 `.env.example` (final list after E2). Everything optional; `GOOGLE_API_KEY=` only
  under a "Gemini provider" comment.

- E1.6 `git rm resources/Stock_Market_Performance_2024.pdf` (Open question 3); the CBO
  document is added in E2 with the RAG rewrite.

**Changed 2026-12-02 by the agent rewrite (Open question 2):** E1.4 is dropped (the
personal path goes when `agents/` is deleted in E2), and "each agent still runs by hand"
no longer applies. `requirements.in` lists what the new package needs, so the old scripts
may not run against it (`RAG_Agent.py` imports `langchain.text_splitter`).

**Acceptance**
- [x] `pip install -r requirements.txt` works in a fresh 3.12 venv
- [x] No `.env` tracked; the PDF removed

**Tests**: install in a fresh venv.

---

## E2. Restructure into a package (spec §3)

**Stories**
- E2.1 `pyproject.toml` with the package under `src/` (name per Open question 6); editable
  install.
- E2.2 `config.py` (spec §3.4); update `.env.example` to match.
- E2.2a `models.py` (spec §3.5): `get_chat_model` (Ollama default, Gemini optional) and
  `get_embeddings` (`fastembed`). The store records its embedding model and rebuilds on a
  change. Every agent gets its model from here.
- E2.3 `prompts/` with one file per agent and a version line; a `load_prompt(name)` that
  returns text and version.
- E2.4 `loop.py`: shared tool loop (spec §3.1): step limit, tool errors and unknown tools
  become error `ToolMessage`s.
- E2.5 `react.py`: calculator agent on the loop (five float tools, divide-by-zero is a
  tool error); CLI in `__main__`.
- E2.6 `servers/` (math, products, weather) moved into the package; `mcp_agent.py` on the
  loop, servers from config, launched with `sys.executable`.
- E2.7 `drafter.py`: document in graph state; `resolve().is_relative_to` path check; ends
  on the `save` tool's result (spec §3.7).
- E2.8 CBO document into `resources/` with `SOURCES.md`; `rag/ingest.py` (pypdf → chunks
  with page numbers → fastembed → Chroma, hash-based rebuild) and `rag/retrieve.py`;
  `rag/agent.py` with page citations and refusal (spec §3.1).
- E2.9 Delete `agents/` and `mcp-servers/`.

Since the agents are rewritten, there's no before/after comparison to make; each CLI is
checked by hand against the local model instead.

**Acceptance**
- [x] Importing any module does no I/O, no model calls and no `input()`
- [ ] Each CLI works against the local model, and against Gemini with
      `LLM_PROVIDER=gemini` (checked by hand, noted in the PR)
- [x] With Ollama stopped and no key set, the RAG retriever still ingests and retrieves
      (checked on a generated 2-page PDF; recheck on the CBO report)
- [x] RAG ingest runs once; a second start reuses the store
- [ ] RAG answers cite pages; an off-topic question gets a refusal

**Tests**: E3 is written against this structure; the manual CLI runs are the check for E2
itself.

---

## E3. Offline tests (spec §4)

**Stories**
- E3.1 `tests/conftest.py`: scripted fake chat model, fake embeddings, temp `resources/`
  and store directories.
- E3.2 Graph tests: ReAct, MCP agent (with stub tools), Drafter, RAG. Cover routing,
  unknown tool name, tool error, step limit.
- E3.3 Drafter tool tests, including `../` and absolute-path rejection.
- E3.4 RAG tests: chunk sizes and overlap, hash skip, retriever `k`, empty result message.
- E3.5 MCP server tests with `httpx` mocked; math as plain functions.
- E3.6 stdio integration test for the math server (spec §4.6). Mark it so it can be
  skipped locally if slow.
- E3.7 Measure coverage; reach 70% on `src/`, or record the current level rounded down and
  the plan to raise it (F6).

**Acceptance**
- [x] `pytest` passes with no `GOOGLE_API_KEY` set and no network
- [x] Coverage ≥ 70% (or the recorded fallback): 90%

**Tests**: this epic is the tests. Check the fake model once by breaking a route (e.g. send
tool calls to `END`) and seeing a test fail.

---

## E4. CI: adopt the platform (spec §5)

**Stories**
- E4.1 `ci.yml` calling `python.yml@v1` with `publish-image: true` and an
  `install-command` that installs `requirements-dev.txt` and the package.
- E4.2 Ruff and coverage config in `pyproject.toml`; fix what ruff reports. Coverage
  needs `omit = ["tests/*"]`: the template runs `pytest --cov=.`.
- E4.3 Throwaway PRs: one lint failure, one coverage drop; link both runs in the PR
  description and later the README.
- E4.4 After merge: image at `:main` and `:sha-<7>` on GHCR.
- E4.5 Add the consumers row to the `github-actions` README (README only; no release).

**Acceptance**
- [ ] CI green on `main`; both gates shown failing once
- [ ] Image pushed on `main`, not on PRs
- [ ] Listed as a consumer

**Tests**: the template's own gates; the throwaway PRs prove them here.

---

## E5. Evaluation harness (spec §6)

**Stories**
- E5.1 `evals/rag/questions.jsonl`: 25–40 items with reference answer, required facts,
  source pages, type (`single`, `multi-hop`, `unanswerable`). Written by hand against the
  document chosen in E0.
- E5.2 `evals/agents/tasks.jsonl`: ReAct arithmetic (result + tool sequence), Drafter
  tasks (expected file content).
- E5.3 Scorers in `evals/scorers.py`: hit@k, MRR, facts-present (with number
  normalisation), refusal, citation-in-context, exact match, trajectory match.
- E5.4 Runner: `python -m evals run --suite rag|agents --repeats N --subset S`; records
  model, prompt versions, config, latency, tokens per item; writes the JSON result and a
  markdown summary.
- E5.5 `evals/thresholds.toml`, exit code on failure; regression check against
  `evals/results/baseline.json` with per-metric tolerance.
- E5.6 Unit tests for every scorer (one pass, one fail each) and the runner with a fake
  model. These run in the normal offline suite.
- E5.7 LLM-as-judge for faithfulness (prompt in `prompts/judge-faithfulness.md`); label 10
  answers by hand; report agreement. **Report-only** until agreement is good enough to gate
  (record the bar in the decision record).
- E5.8 First real runs with N=3; commit `baseline.json` from the default model; set
  thresholds just below its baseline.

**Acceptance**
- [ ] Both suites run locally end to end against the real model
- [ ] Scorer unit tests pass offline
- [ ] Baseline committed; thresholds and tolerances set and justified in E8's decision
      record
- [ ] Flaky items (pass rate between 0 and 1) listed in the report

**Tests**: E5.6, plus a sanity run with a deliberately bad config (`k=1`) that must score
lower than the baseline.

---

## E6. Evaluation in CI (spec §7): dropped 2026-12-02

Replaced by local runs (spec §7): nothing LLM-related runs in CI. The workflows below were
built, then removed. Kept for the record.

**Stories**
- E6.1 Retrieval eval job in `ci.yml` on every PR: local embeddings, hit@k and MRR gate,
  `fastembed` model cached with `actions/cache`.
- E6.2 `eval.yml`: `workflow_dispatch`, weekly schedule, and `pull_request` on
  `prompts/**`, `evals/**`, `src/<pkg>/**`. Starts Ollama on the runner, pulls the small
  model (cached by model name and digest). Concurrency group, job timeout. No secrets.
- E6.3 PR runs use the subset; scheduled runs the full set. Time the subset on a real
  runner and size it to stay under ~15 minutes; record the timing in the decision record.
- E6.4 Upload the result JSON as an artifact; write the markdown table to
  `$GITHUB_STEP_SUMMARY`.
- E6.5 Throwaway PR that weakens a prompt; the eval gate fails; link the run.
- E6.6 Eval badge for the README.

**Acceptance**
- [ ] Scheduled and manual runs green on `main`
- [ ] Gate shown failing once on a prompt change
- [ ] Retrieval gate green on PRs; a fork PR runs every workflow without secrets
- [ ] A hung model or failed pull fails the job within the timeout (doesn't hang)

**Tests**: E6.5 is the negative case; the scheduled run is the positive one.

---

## E7. Service, container and Compose (spec §8)

Independent of E5–E6 once E2 is done.

**Stories**
- E7.1 FastAPI app: `POST /ask`, `GET /health`; ingest on start-up if needed. Offline
  tests with the fake model via dependency override.
- E7.2 Dockerfile: multi-stage, non-root, `HEALTHCHECK`, runs the API. Drop the Rust
  toolchain unless a build needs it.
- E7.3 `servers/go-json-server/Dockerfile` (multi-stage, static binary, distroless or
  alpine); make the data path and port configurable.
- E7.4 `compose.yaml` (spec §8.3): API, `ollama` (models volume, health check),
  `ollama-pull` one-shot, Go server, `.chroma` volume, `env_file: .env` (optional). The API
  depends on `ollama` healthy and `ollama-pull` completed.
- E7.5 GPU overrides (spec §8a.1–3): `compose.gpu.yaml` (NVIDIA),
  `compose.rocm.yaml` (AMD, marked untested), `compose.host-ollama.yaml` (native Ollama
  on the host via `host.docker.internal`).
- E7.6a `scripts/ollama-device.sh` (VRAM share from `/api/ps`); the eval runner records the
  device next to latency (spec §8a.5).
- E7.6b README GPU section: prerequisites per OS, which override to use, how to check.
  GPU is for local runs only; CI stays on CPU. Check on the RTX 3060: native Ollama for
  Windows first, then Compose + GPU on Docker Desktop's WSL2 backend.
- ~~E7.6 Smoke job in `ci.yml`~~: built, then dropped 2026-12-02 (no LLM-related work in
  CI). The Compose stack is checked locally.

**Acceptance**
- [ ] `docker compose up` on a clean clone, with no `.env`, answers a question at `/ask`
- [ ] F8 checklist met
- [ ] On the GPU machine, the GPU override runs the larger model with it fully (or mostly)
      in VRAM, shown by `ollama-device.sh`; CPU-only `docker compose up` still works
**Tests**: API offline tests (E7.1); the Compose stack locally.

---

## E8. README, records and metadata (spec §9)

Can be drafted early; finalised after E6 and E7, since it shows their results.

**Stories**
- E8.1 Pitch, CI and eval badges, GIF or screenshot of a cited answer.
- E8.2 "What it shows" with links (spec §9.2).
- E8.3 Results table generated from `baseline.json` (a small script, so it can't drift),
  plus a paragraph on failures.
- E8.4 Mermaid: agent graph and eval loop.
- E8.5 Credits section (per Open question 2).
- E8.6 How to run, how to run evals, What I'd do next (≥3).
- E8.7 `.spec/decisions/0001-evaluation.md`.
- E8.8 GitHub description and topics. **Apply after review.**

**Acceptance**
- [ ] README meets P1–P4, P7, F1–F5, F10
- [ ] Results table matches `baseline.json`
- [ ] Decision record merged

**Tests**: the results-table script fails if the README is out of date (a unit test, so it
runs in CI with no model).

---

## Order and dependencies

```
E0 ──► E1 ──► E2 ──┬──► E3 ──► E4
                   │            │
                   │            ├──► E5 ──► E6 ──┐
                   │            │                ├──► E8 (finalise)
                   └────────────┴──► E7 ─────────┘
E8 (draft) can start after E0.
```

- **Start now:** E0. Everything waits on it (review note 1).
- **E3 after E2:** nothing is testable before the restructure.
- **E5 after E4:** the harness's own unit tests run under the CI gates.
- **E7** needs E2 and the CI from E4 (for the smoke job); otherwise parallel with E5–E6.

## Follow-ups (out of scope, from the spec)

- Tracing (LangSmith or OpenTelemetry)
- Model comparison table across providers (Alt 1, LLMOps)
- kind / Helm deployment (Alt 2)
- `llm-eval.yml` in `github-actions`, once a second repo needs it
