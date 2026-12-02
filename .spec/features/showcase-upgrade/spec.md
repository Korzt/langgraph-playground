# Showcase upgrade: spec

Status: In progress, 2026-12-02. Open questions 1–7 answered (gitleaks deferred, model
choice open in E0.3). Agents are rewritten (Open question 2); §3 revised for it. E1 done. Progress: [epics.md](epics.md).
Offline-by-default decided 2026-12-02 (Open question 5).

## Context

This repo is the second tenant on the `github-actions` delivery platform (after
`bone-edge-analysis`) and the **AI flagship**. Source plan:
`job-search/resources/portfolio-eval/showcase-plan.md`. Definition of done: the
**flagship tier** of `showcase-standard.md` (P1–P11, F1–F10).

Role and pitch: **"Agents and RAG, and how I know they work."** It carries three core
capabilities from `yardstick.md`:

| Capability | Yardstick evidence | Where it comes from |
|---|---|---|
| LLM application with tools or agents | Agent code where the LLM calls tools | ReAct, Drafter, ReAct + MCP (exists) |
| Retrieval-augmented generation | Ingest, embed, vector store, retrieve, answer | RAG agent (exists) |
| LLM evaluation | A fixed set of test questions with a scoring script, run in CI | **New: the main work of this spec** |

The showcase plan flags the risk: the platform framing is weaker for AI-engineer roles, so
this repo's evaluation work has to be strong, not plumbing with a thin AI layer.

**Runs offline by default** (decided 2026-12-02). The chat model is an open-source model
hosted locally with Ollama, and embeddings run in-process. No API key, no cost, no data
leaving the machine, and it fits the plan's "no cloud, no hosting" decision. Gemini stays
available behind a config setting, but nothing needs it.

## Current state (checked 2026-12-02, working tree at `703ec6a`; history not checked)

| Area | State | Gap |
|---|---|---|
| Code | 4 scripts in `agents/`: `ReAct.py`, `ReAct_MCP.py`, `Drafter.py`, `RAG_Agent.py` | All work happens at import time (RAG builds its vector store and starts an `input()` loop on import). Nothing is importable or testable |
| Model | `ChatGoogleGenerativeAI(model="gemini-2.0-flash")`, hard-coded in 4 places; embeddings `models/embedding-001` | Both names may be retired by now (check in E0). No config |
| Prompts | Inline strings | Not versioned, so a prompt change can't be tied to an eval result |
| RAG | `persist_directory = r"C:\Vaibhav\LangGraph_Book\LangGraphCourse\Agents"` (`RAG_Agent.py:75`) | Personal path from someone else's machine (P8); the store is rebuilt on every run |
| MCP | 3 stdio servers in `mcp-servers/`; `go-json-server.py` calls the Go server on `localhost:3000` | Go server must be started by hand; weather server calls the live US NWS API |
| Go server | `servers/go-json-server/`, stdlib HTTP, serves `data/products.json` | Fine as a fixture; no Dockerfile |
| Tests | None | F6 |
| CI | None | P6, F6, F7 |
| Dependencies | `requirements.txt`: 11 names, unpinned | `typing` (stdlib backport, harmful on 3.11+), `dotenv` (wrong package; should be `python-dotenv`), `langchain_openai` and `ipython` unused, `mcp` and `httpx` not listed directly |
| Container | `python:3.11-slim` + Rust toolchain, single stage, root, `CMD ["sh","/bin/sh"]` | Fails F8; runs nothing |
| Compose | None | F3 |
| `.env` | Present in the clone. No `.gitignore` | May be tracked, possibly with a key in history (U1 in the plan). P9, P10 |
| `.env.example` | None (the README tells you to copy one) | F9 |
| Licence | MIT, "Copyright (c) 2025 Korzt" | Fine, subject to Open question 2 |
| Data | `resources/Stock_Market_Performance_2024.pdf` | Origin unknown (Open question 3) |
| README | Accurate structure and run steps | No pitch, "What it shows", badge, visual, diagram, results or "What I'd do next" |
| Default branch | `main` | Image tag will be `:main` |

**Provenance flag.** The personal path above, the agent names (Drafter, ReAct, RAG over a
stock-market PDF) and their structure look like they come from a public LangGraph course,
and `weather-server.py` matches the official MCP quickstart. That's fine for a playground,
but a flagship has to make clear what's the author's own work. See Open question 2.

## Changes

### 1. Checks before any work (E0)

1. **Secret history** (do-now item in the plan):
   `git log --all -p -- .env` and `git ls-files .env`. If a key ever reached a commit:
   revoke it first, then scrub with `git filter-repo` and force-push. Only then continue.
2. `gitleaks detect` over the full history; it must be clean (P10).
3. **Model choice** (they become config, §3.4, not code):
   - Chat: an open-source model on Ollama that **supports tool calling** (every agent here
     depends on it). Pick two sizes from what's current: a small one (~3B) that runs on a
     CPU-only CI runner in reasonable time, and a larger default for local use (~7–8B).
     Check the licence of each allows redistribution of outputs and use in a public repo.
   - Embeddings: a small local model through `fastembed` (in-process, no service), so
     retrieval works without Ollama running.
   - Gemini: confirm the current model names, for the optional provider only.
4. **Provenance:** answer Open questions 2 and 3 before writing the README.

### 2. Hygiene

1. Python `.gitignore`: `__pycache__/`, `.venv/`, `.env`, `.chroma/`, `.pytest_cache/`,
   `.coverage`, `coverage.json`, `.ruff_cache/`, `evals/results/runs/`, IDE folders.
   `git rm --cached .env` if it's tracked.
2. `.env.example` listing every variable read (§3.4), with defaults and no values for keys.
3. Fix `requirements.txt`: drop `typing`, `ipython`, `langchain_openai`; replace `dotenv`
   with `python-dotenv`; add `mcp`, `httpx`, `langchain_ollama`, `fastembed`, and the test
   tools. `langchain_google_genai` stays for the optional provider. Pin
   (`requirements.in` → `requirements.txt`), since the template installs
   `requirements.txt`. **Changed 2026-12-02: `uv pip compile --universal`, not
   pip-tools.** pip-compile pins only for the OS it runs on: compiled on Windows it pinned
   `pywin32` (Linux CI and Docker can't install it); compiled on Linux it pinned `uvloop`
   (Windows can't). `--universal` writes platform markers, so one file works on both.
4. Python 3.12 everywhere (the template default), replacing 3.11 in the README and
   Dockerfile.

### 3. Restructure into a testable package

The agents are **rewritten** as a package (Open question 2, decided 2026-12-02). Same four
capabilities, own design; the course scripts in `agents/` are a reference for what each
one does, not code to port.

1. `src/agentlab/` with one module per capability. Each exposes a
   `build_graph(model, ...)` function. **The model is injected**, so tests pass a fake one.
   No work at import time.
   - `loop.py`: one tool-calling loop shared by the tool and MCP agents:
     `build_tool_agent(model, tools, prompt, max_steps)`. Model node → tool node →
     model, until the model answers without tool calls or `max_steps` is reached (then a
     clear "step limit reached" answer, not a `GraphRecursionError`). A tool that raises or
     an unknown tool name becomes an error `ToolMessage` the model can react to; the run
     doesn't crash.
   - `react.py`: calculator agent on `loop.py`. Tools `add`, `subtract`, `multiply`,
     `divide` (division by zero is a tool error), `power`; floats, not ints.
   - `mcp_agent.py`: the same loop with tools loaded from the MCP servers
     (`langchain_mcp_adapters`); servers from config, launched with `sys.executable`.
   - `drafter.py`: document-editing agent. Document in graph state; tools `update`,
     `save`, `load`, `list_files` confined to a documents directory; ends on a successful
     `save` (see 7).
   - `rag/`: retrieval agent (see 2). The retrieve tool returns chunks tagged with their
     page (`[p. 12] …`); the prompt requires every claim to cite a page, and a refusal
     ("the document doesn't say") when nothing retrieved answers the question. Citations
     and refusals are what the eval scores (§6).
   - MCP servers move into the package (`agentlab/servers/math.py`, `products.py`,
     `weather.py`) so tests can import them; `python -m agentlab.servers.math` runs one.
     The weather server stays credited to the MCP quickstart.
2. `src/agentlab/rag/` split into `ingest.py` (load PDF → chunk → embed → store) and
   `retrieve.py`. The store persists under `.chroma/` (configurable) and is rebuilt only
   when the source file's hash changes.
3. Prompts move to `prompts/<agent>.md`, loaded by name. Each prompt file carries a version
   line, recorded in every eval result.
4. `src/agentlab/config.py`: `LLM_PROVIDER` (`ollama` default, or `gemini`), model name,
   `OLLAMA_BASE_URL` (default `http://localhost:11434`), temperature, embedding model, chunk
   size and overlap, `k`, store path, Go server URL. Read from the environment with
   defaults. `GOOGLE_API_KEY` is only read when the provider is `gemini`.
5. `src/agentlab/models.py`: one `get_chat_model(config)` and one
   `get_embeddings(config)` used by every agent, so switching provider is one setting. The
   vector store records which embedding model built it and rebuilds if that changes.
   No `langchain-community` (being sunset, found in E1): `get_embeddings` is a small
   `langchain_core` `Embeddings` adapter over `fastembed`, and ingest reads the PDF with
   `pypdf` directly.
6. CLI entry points (`python -m agentlab.react`, `.mcp_agent`, `.drafter`, `.rag`): an
   interactive prompt loop, like the course scripts.
7. Drafter avoids the course version's flaws: no module-level `document_content` global;
   paths checked with `Path.resolve().is_relative_to(docs_dir)`, not `str.startswith`;
   the run ends on the `save` tool's result, not by searching tool output for words.
8. `agents/` and `mcp-servers/` are deleted once the package covers them; the RAG source
   document is the CBO *Budget and Economic Outlook* (Open question 3), added under
   `resources/` with its source URL and edition in `resources/SOURCES.md`.

### 4. Offline tests (no API key, no network)

1. A fake chat model fixture built on `langchain_core`'s fake chat models, scripted per test
   with the tool calls and replies it should return. Fake embeddings from
   `langchain_core` (`DeterministicFakeEmbedding`).
2. Graph tests per agent: routing (tool call → tool node → back to model; no tool call →
   end), tool errors, unknown tool names, step limit.
3. Drafter tools: save/load/list, filename validation, path traversal rejected.
4. RAG: chunking, ingest is skipped when the hash is unchanged, retriever returns `k`
   chunks, retriever tool's empty-result message.
5. MCP servers: math tools as plain functions; product catalog and weather formatting with
   `httpx` mocked (no live NWS calls in tests).
6. One integration test that starts the math MCP server over stdio and calls a tool through
   `langchain_mcp_adapters` (no LLM involved).
7. Coverage target 70% on `src/` (standard F6).

### 5. CI: adopt the platform

1. `.github/workflows/ci.yml` calls
   `korzt/github-actions/.github/workflows/python.yml@v1` with `publish-image: true`
   (on `main`, so the image is `ghcr.io/korzt/langgraph-playground:main` plus `:sha-<7>`).
2. `pyproject.toml`: ruff config, `[tool.coverage.run] omit` for tests and
   `mcp-servers/` launch stubs if needed, `pythonpath = ["src"]` or an editable install via
   `install-command`.
3. PR CI never calls a real LLM and needs no secrets.
4. Show lint and coverage gates failing once on a throwaway PR; link the runs.
5. Add this repo to the consumers table in the `github-actions` README.

### 6. Evaluation harness (the core of the spec)

Lives in `evals/`, runnable locally (`python -m evals run --suite rag`) and in CI.

1. **Datasets** (versioned JSONL, reviewed like code):
   - `evals/rag/questions.jsonl`: 25–40 questions over the PDF. Each has a reference
     answer, the **facts** a correct answer must contain (numbers, names), and the pages
     that hold the answer. Include questions the document can't answer (expected:
     a refusal) and multi-hop ones.
   - `evals/agents/tasks.jsonl`: ReAct arithmetic tasks with the exact expected result and
     the expected tool sequence; Drafter tasks with the expected file content.
2. **Scorers**, deterministic first:
   - Retrieval: hit@k and MRR against the expected pages (no LLM needed).
   - Answer: required facts present (normalised numbers and strings); refusal on
     unanswerable questions; citation present and pointing at a retrieved chunk.
   - Agents: final answer exact match; tool-call trajectory match; step count.
   - LLM-as-judge for faithfulness only (does the answer stay within the retrieved
     context), with its own prompt in `prompts/`, and checked against 10 hand-labelled
     answers before it's trusted in a gate. The judge uses the larger local model, never
     the model being judged.
3. **Non-determinism:** each item runs N times (default 3); report the pass rate per item
   and the spread, not a single score. Flag items that pass sometimes.
4. **Report:** `evals/results/<suite>-<date>-<sha>.json` (model, prompt versions, config,
   per-item results, latency and token counts) and a markdown table for the job summary.
5. **Thresholds** in `evals/thresholds.toml` per suite and metric; the runner exits
   non-zero below them. A committed `evals/results/baseline.json` is what the README shows.
6. **Regression check:** compare against the baseline and fail if a metric drops by more than
   its tolerance, even when it's still above the absolute threshold.

### 7. Evaluation in CI

No secrets anywhere: everything runs on the runner.

1. **Retrieval eval on every PR**, as a job in `ci.yml`: local embeddings only, no chat
   model, fast and repeatable. Gates hit@k and MRR. The `fastembed` model is cached with
   `actions/cache`.
2. **Answer and agent evals** in `.github/workflows/eval.yml`: Ollama started on the runner
   (install script or service container), the small CI model pulled and cached. Triggers:
   `workflow_dispatch`, weekly schedule, and pull requests that change `prompts/`,
   `evals/` or `src/agentlab/` (fork PRs included, since there's no secret).
3. CPU-only runners are slow: a fixed subset on PRs, the full set on schedule. Concurrency
   group and a job timeout. Measure the subset's run time in E6 and size it to stay under
   ~15 minutes.
4. The CI model is the small one, so CI thresholds are set against the small model's
   baseline. The README results table shows both sizes (the larger one run locally, with
   the command to reproduce it).
5. Results uploaded as an artifact and written to the job summary.
6. Show the eval gate failing once: a deliberately weakened prompt (or `k=1`) on a throwaway
   PR; link the run.
7. **Stays in this repo for now** (Open question 4). Extracting an `llm-eval.yml` into
   `github-actions` is a separate spec there, once a second repo needs it.

### 8. Service, container and Compose (F3, F8)

1. A small FastAPI app, `src/agentlab/api.py`: `POST /ask` (RAG agent), `GET /health`.
   Ingest runs at start-up if the store is missing.
2. Dockerfile: multi-stage, no Rust toolchain unless a wheel needs it, non-root, health
   check on `/health`, runs the API.
3. `compose.yaml`: the agent API, an `ollama` service (official image, named volume for
   models, health check), a one-shot `ollama-pull` service that pulls the configured model
   and exits, the Go product server (its own small Dockerfile), and a named volume for
   `.chroma/`. The API waits on `ollama` healthy and `ollama-pull` completed.
   `docker compose up` on a clean clone starts everything; **no `.env` needed**. The first
   start downloads the model (2–5 GB); the README says so.
4. GPU is optional; CPU is the default and always works. See §8a.
5. CI smoke job in `ci.yml` after the template call: `docker compose up -d --build --wait`
   with the small CI model, `GET /health` returns 200, and one `POST /ask` returns a
   non-empty answer with a citation. (Possible now that no key is needed; drop the `/ask`
   call if it makes PR CI too slow.)

### 8a. GPU support

Same code and same config everywhere; only where Ollama runs changes. The app never
detects or asks for a GPU: Ollama uses one when it can see it.

1. **Compose with an NVIDIA GPU:** `compose.gpu.yaml` override adds
   `deploy.resources.reservations.devices` (`driver: nvidia`, `count: all`,
   `capabilities: [gpu]`) to the `ollama` service. Run with
   `docker compose -f compose.yaml -f compose.gpu.yaml up`. Needs the NVIDIA driver plus
   Docker Desktop's WSL2 backend on Windows, or the NVIDIA Container Toolkit on Linux.
2. **AMD (Linux only):** `compose.rocm.yaml` swaps the image for `ollama/ollama:rocm` and
   passes `/dev/kfd` and `/dev/dri`. Document as untested unless someone has the hardware.
3. **Native Ollama on the host** (simplest on Windows and macOS, uses the GPU or Apple
   Silicon directly): `compose.host-ollama.yaml` drops the `ollama` and `ollama-pull`
   services and points the API at `OLLAMA_BASE_URL=http://host.docker.internal:11434`
   (with `extra_hosts: host.docker.internal:host-gateway` for Linux).
4. **Check it's on the GPU:** `scripts/ollama-device.sh` calls Ollama's `/api/ps` and prints
   how much of the loaded model is in VRAM (`size_vram` vs `size`). The README's GPU
   section shows it.
5. **Eval results record the device:** the runner stores Ollama's VRAM share, plus the GPU
   name if `nvidia-smi` is present, next to latency, so CPU and GPU timings are never
   compared as if equal.
6. **Local only** (decided 2026-12-02). CI stays on CPU (§7). The larger model's results in
   the README come from a local GPU run, with the command to reproduce them.

### 9. README (flagship tier) and records

1. Pitch, CI badge and eval badge; a GIF or screenshot of a RAG answer with citations (F1).
2. **What it shows**, each linking to its file: the agent graph, tool calling and MCP, RAG
   pipeline, the eval harness, the eval gate in CI, offline tests with a fake LLM, and
   **runs fully offline on a self-hosted open-source model**.
3. **Results:** the baseline eval table (from `baseline.json`), with model, prompt version
   and date, and one paragraph on what failed and why.
4. Mermaid diagrams: the agent graph and the eval loop (F2).
5. **Credits:** what came from the course and the MCP quickstart, and what's new (Open
   question 2).
6. How to run (`docker compose up` first), how to run the evals, **What I'd do next** (≥3:
   for example tracing, model comparison table (Alt 1), deploy to kind (Alt 2)).
7. `.spec/decisions/0001-evaluation.md`: datasets, scorers, thresholds, why deterministic
   scorers come first, when the judge is trusted.
8. GitHub description and topics (P11), reviewed before they're applied.

## Out of scope (log as follow-ups, don't do)

- Tracing (LangSmith or OpenTelemetry)
- A full model comparison table across providers and sizes, with cost (Alt 1: LLMOps).
  The provider setting makes it cheap later; this spec only reports the two local sizes
- Deployment beyond Compose; kind, Helm (Alt 2; eu-cup owns IaC)
- Extracting the eval job into `github-actions`
- GPU in CI (self-hosted or paid GPU runners); GPU is for local runs only
- Agents or MCP servers beyond the four capabilities (the rewrite of the existing ones is
  in scope, Open question 2)

## Acceptance criteria

- [ ] `.env` never held a live key in history, or the key is revoked and history scrubbed
- [ ] gitleaks full-history scan clean; `.gitignore`, `.env.example`, pinned requirements
- [ ] No personal paths; no import-time side effects; model and prompts are config
- [ ] Default provider is a self-hosted open-source model on Ollama; local embeddings;
      Gemini works by setting `LLM_PROVIDER=gemini`
- [ ] CI calls `github-actions@v1`: lint, tests, 70% coverage gate and image green on `main`
- [ ] Lint and coverage gates each shown failing once; runs linked
- [ ] Offline test suite needs no key or network
- [ ] Eval harness: RAG and agent suites, deterministic scorers, N repeats, thresholds,
      baseline, regression check
- [ ] Retrieval eval gates every PR; `eval.yml` runs on dispatch, schedule and prompt
      changes with Ollama on the runner; eval gate shown failing once; no secrets used
- [ ] `docker compose up` on a clean clone, with no `.env`, starts Ollama, the API and the
      Go server; smoke job green
- [ ] Dockerfile multi-stage, non-root, health check
- [ ] GPU run documented and checked on real hardware (§8a.1 or §8a.3); `ollama-device.sh`
      shows the model in VRAM; eval results record the device
- [ ] README meets P1–P4, P7, F1–F5, F10, with the results table and credits
- [ ] Listed as a consumer in the `github-actions` README
- [ ] GitHub description and topics set (P11), after review

## Open questions (HUMAN)

1. **Secret history:** does `.env` appear in any commit, and did it ever hold a real key?
   (Answered by E0.1; blocks publication-sensitive work.)
   **Answered 2026-12-02 (E0.1):** `.env` is tracked. It appears in one commit only
   (`5293bd1`, "Added LangGraph agents."), and no commit ever added a non-empty
   `GOOGLE_API_KEY`. The working copy has `GOOGLE_API_KEY=` with no value. No revoke or
   history scrub needed; E1 untracks it with `git rm --cached .env`. gitleaks (E0.2):
   deferred 2026-12-02 (not run). Must run clean before anything is pushed or made public.
2. **Provenance:** which parts come from the course (and which course), and from the MCP
   quickstart? Recommended: keep them, credit them in the README, and make the new work
   (package, tests, evals, service) clearly the author's own.
   **Decided 2026-12-02: rewrite the agents** rather than keep and credit them. This
   overrides §3's "behaviour stays the same" and the "no new agents" out-of-scope line:
   §3 and E2 need revising. The four capabilities stay (tool calling, MCP, document
   editing, RAG), decided 2026-12-02; each agent is designed and written fresh rather than
   ported from the course. The MCP quickstart's weather server is still credited if it's
   kept.
3. **The PDF:** where is `Stock_Market_Performance_2024.pdf` from, and can it be
   redistributed? If not, replace it with a document that can (e.g. a public-domain or
   CC-BY report) **before** the eval dataset is written, since the questions depend on it.
   **Decided 2026-12-02: replace it.** Remove the PDF from the repo. Replacement document:
   CBO's *The Budget and Economic Outlook* (current edition), decided 2026-12-02. A US
   government work, so public domain; number-heavy, so facts-present scoring has something
   to check.
4. **Eval job location:** the plan says "eval job → github-actions"; it also says
   "generalise on real use only". Recommended: keep it in this repo until a second repo
   (mcp-playground) needs it. **Accepted 2026-12-02.**
5. ~~**Embeddings and chat model:** Gemini or local?~~ **Local**, decided 2026-12-02:
   self-hosted open-source chat model on Ollama, `fastembed` embeddings in-process, Gemini
   optional. Which models: E0.3.
6. **Package name:** `agentlab`, or something else? (Repo name stays.)
   **Decided 2026-12-02: `agentlab`.**
7. **Service in scope?** §8 adds a FastAPI wrapper to meet F3/F8 properly. The alternative
   is a Compose file that runs the CLI, which doesn't have a health check to meet F8.
   **Decided 2026-12-02: yes, FastAPI service in scope.**

8. ~~**Your GPU?**~~ **NVIDIA RTX 3060, 12 GB**, Windows 11, confirmed with `nvidia-smi`
   2026-12-02 (driver 617.42, CUDA 13.4). The desktop already uses ~1.4 GB, so plan on
   **~10 GB free** for Ollama.
   - **Larger local model: 7–8B at 4-bit (~5 GB)** as the default; it fits with plenty of
     room for context. A ~12–14B model at 4-bit (~8–9 GB) also fits, but only with a
     modest context window; worth one comparison run in the eval, not the default.
   - Test §8a.3 (native Ollama for Windows) first: simplest, no WSL2 passthrough. Then
     §8a.1 (Compose + GPU on Docker Desktop's WSL2 backend, already installed), since
     that's the one-command path the README promises.
   - AMD Radeon software is also running (likely an integrated GPU). Check with
     `ollama-device.sh` that Ollama loads the model on the 3060; if it doesn't, set
     `CUDA_VISIBLE_DEVICES=0`.

## Order of work

1. Checks (E0)
2. Hygiene (E1)
3. Restructure (E2)
4. Offline tests and CI adoption (E3, E4)
5. Eval harness (E5), then eval in CI (E6)
6. Service and Compose (E7); can run in parallel with E5–E6
7. README and records (E8)

Do this on a branch. Nothing is pushed or made public without review (E-03 rule 4).
