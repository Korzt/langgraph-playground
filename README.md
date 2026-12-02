# langgraph-playground

[![CI](https://github.com/Korzt/langgraph-playground/actions/workflows/ci.yml/badge.svg)](https://github.com/Korzt/langgraph-playground/actions/workflows/ci.yml)

LangGraph agents and a RAG service that run fully offline on an open-source model, with an
evaluation harness that scores them: **agents and RAG, and how I know they work.**

`docker compose up` starts Ollama, the RAG API and a Go product server. No API key and no
`.env` are needed; Gemini is optional.

## What it shows

| Capability | Where |
|---|---|
| **LLM application with tools or agents**: four agents on one tool-calling loop with a step limit, and tool errors returned to the model instead of crashing the run | [`loop.py`](src/agentlab/loop.py), [`react.py`](src/agentlab/react.py), [`drafter.py`](src/agentlab/drafter.py) |
| Tool calling over **MCP**: three stdio servers, loaded as LangGraph tools | [`mcp_agent.py`](src/agentlab/mcp_agent.py), [`servers/`](src/agentlab/servers/) |
| **Retrieval-augmented generation**: PDF ingest by page, local embeddings, Chroma store rebuilt only when its inputs change, answers that cite pages or refuse | [`rag/ingest.py`](src/agentlab/rag/ingest.py), [`rag/retrieve.py`](src/agentlab/rag/retrieve.py), [`prompts/rag.md`](prompts/rag.md) |
| **LLM evaluation**: fixed datasets, deterministic scorers, N runs per item with spread and flaky items, a report-only LLM judge checked against hand labels | [`evals/`](evals/), [`scorers.py`](evals/scorers.py), [decision record](.spec/decisions/0001-evaluation.md) |
| **Quality gate**: thresholds and a regression check against a stored baseline; `--check` exits 1 when a metric falls below its minimum or drops too far | [`gate.py`](evals/gate.py), [`thresholds.toml`](evals/thresholds.toml) |
| **Runs fully offline on a self-hosted open-source model**: Ollama for chat, fastembed in-process for embeddings, GPU optional | [`models.py`](src/agentlab/models.py), [`compose.yaml`](compose.yaml) |
| Offline tests with a scripted fake LLM: no key and no network (blocked by a fixture), 70% coverage gate | [`tests/`](tests/), [`conftest.py`](tests/conftest.py) |
| Containers and Compose: multi-stage, non-root images with health checks; one command starts the model server, the API and the Go server | [`Dockerfile`](Dockerfile), [`compose.yaml`](compose.yaml) |

CI reuses the workflows from [`korzt/github-actions`](https://github.com/Korzt/github-actions):
lint, the offline tests with the coverage gate, and the image pushed to GHCR from `main`.
CI never runs a model, by design: the evals run on your machine, on a GPU or CPU.

**Stack:** Python 3.12, LangGraph, LangChain core, Ollama (Qwen2.5), fastembed, Chroma,
pypdf, MCP (FastMCP), FastAPI, Go, Docker Compose, GitHub Actions, pytest, ruff.

## How it works

Every agent is the same graph with different tools and a different prompt:

```mermaid
flowchart LR
    S([start]) --> M[model]
    M -- tool calls --> T[tools]
    M -- answer --> E([end])
    M -- "tool calls after max_steps" --> L[step limit:<br>answer saying so]
    L --> E
    T -- "done? (drafter: saved)" --> E
    T --> M
```

A tool that raises, gets bad arguments or doesn't exist comes back to the model as an error
message. The drafter runs one step's tool calls in order, so `update` then `save` in the
same step saves the update.

The evals run each item several times, score it with plain code, and gate on the result:

```mermaid
flowchart LR
    D[(dataset<br>JSONL, hashed)] --> R[runner<br>N runs per item]
    P[prompts<br>versioned] --> R
    R --> S[deterministic scorers]
    R -. report only .-> J[LLM judge]
    S --> A[metrics, spread,<br>flaky and failing items]
    A --> G{gate}
    TH[thresholds.toml] --> G
    B[(baseline.json)] --> G
    G -- pass / fail --> X[exit code and report]
```

The regression check only compares runs on the same dataset hash, and latency is recorded
with the device the model ran on, so CPU and GPU timings are never compared as equal.

## Results

<!-- results:start (generated from the baseline by python -m evals.table) -->
No baseline recorded yet. One is stored per suite with `python -m evals run --suite <suite> --update-baseline` on the full dataset.
<!-- results:end -->

The table above is generated from `evals/results/baseline.json`, and a test fails if it
drifts. Before any tuning, the first full run of the agents suite (`qwen2.5:3b` on CPU,
prompts v1, one run per task, 2026-12-02) passed 44% of tasks. The calculator got 83% of
answers right, but its tool calls matched a valid path only half the time: it makes several
calls in one step with guessed intermediate values (once a literal
`result_of_previous_step`), sometimes picks the wrong operation, and sometimes stops a step
early. The drafter saved a file in 3 of 4 tasks but the right content in only 1: it writes
the document into its chat reply instead of calling `update`, then saves an empty document.
These are findings to fix through the eval, not by editing the tests.

The default model is the small `qwen2.5:3b` (a 1.9 GB download, fine on CPU). On the same
tasks `qwen2.5:7b` passed 88% (three runs each, GPU); set `LLM_MODEL=qwen2.5:7b` to use it.

## How to run

### With Docker

```powershell
docker compose up --build
```

Then ask the RAG agent a question:

```powershell
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" `
  -d '{"question": "What is the projected deficit for 2026?"}'
```

The answer comes back with the pages it cited, the pages it retrieved, and whether it
refused. Compose starts Ollama, pulls the model, and starts the product server and the API
(`/ask`, `/health`, docs at `/docs`). The first start downloads the chat model (2–5 GB)
and the embedding model (~70 MB) and builds the vector store; later starts reuse all three.

### On a GPU

CPU always works; a GPU makes answers much faster. The app never asks for a GPU: Ollama
uses one when it can see it.

| Setup | Command | Needs |
|---|---|---|
| NVIDIA, in Docker | `docker compose -f compose.yaml -f compose.gpu.yaml up --build` | NVIDIA driver; Docker Desktop's WSL2 backend (Windows) or the NVIDIA Container Toolkit (Linux) |
| Ollama on the host | `ollama pull qwen2.5:3b`, then `docker compose -f compose.yaml -f compose.host-ollama.yaml up --build` | [Ollama](https://ollama.com) installed; simplest on Windows and macOS (Apple Silicon included) |
| AMD (Linux) | `docker compose -f compose.yaml -f compose.rocm.yaml up --build` | ROCm drivers; **untested** |

Check where the model is loaded (after asking one question):

```bash
bash scripts/ollama-device.sh   # e.g. "qwen2.5:3b: 2.2 GB, 100% in VRAM -> GPU"
```

If a machine has two GPUs and the model lands on the wrong one, set
`CUDA_VISIBLE_DEVICES=0` for Ollama.

### Without Docker

Requires Python 3.12 and [Ollama](https://ollama.com) with a tool-calling model.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
pip install -e . --no-deps
ollama pull qwen2.5:3b
```

| Agent | Run | What it does |
|---|---|---|
| Calculator | `python -m agentlab.react` | Arithmetic through tool calls |
| MCP agent | `python -m agentlab.mcp_agent` | Tools from MCP servers over stdio: arithmetic, product catalog, US weather |
| Drafter | `python -m agentlab.drafter` | Edits a document with you; saves to `drafts/` |
| RAG | `python -m agentlab.rag` | Answers questions about a CBO report, citing pages |
| RAG API | `uvicorn agentlab.api:app --port 8000` | The RAG agent over HTTP |

Settings are optional; copy `.env.example` to `.env` to change any. To use Gemini instead,
set `LLM_PROVIDER=gemini` and `GOOGLE_API_KEY`.

The RAG agent needs the CBO report in `resources/`; see `resources/SOURCES.md`. The first
run downloads the embedding model (~70 MB) and builds the vector store in `.chroma/`.
The product catalog tool needs the Go server: `cd servers/go-json-server; go run .`

Tests need no model, key or network: `pytest`.

### Evals

```powershell
python -m evals run --suite retrieval            # hit@k, MRR; no chat model needed
python -m evals run --suite agents --repeats 3   # calculator answers and tool paths, drafter files
python -m evals run --suite rag --check          # facts, page citations, refusals; exit 1 on the gate
python -m evals run --suite rag --judge          # adds faithfulness (qwen2.5:7b judge, report only)
python -m evals.table                            # refresh the results table above
```

Results go to `evals/results/runs/` (JSON and markdown). The evals run locally against
Ollama; CI runs no model and makes no AI calls, so it needs no hosted model and costs
nothing. Run them before changing a prompt or an agent, with `--check` to apply the gate.
How the datasets, scorers and thresholds were chosen:
[decision record 0001](.spec/decisions/0001-evaluation.md).

## What I'd do next

- **Tracing**: OpenTelemetry spans per model and tool call, so a failing eval item links to
  its trace instead of a saved transcript.
- **Model comparison table**: the same suites across model sizes and providers (the
  provider is one setting), with latency and cost per correct answer.
- **Fix the drafter through the eval**: a `save` that refuses an empty document, so the
  model gets tool feedback, and a prompt v2; kept only if the agents suite improves.
- **Deploy to kind with Helm**: the stack on a throwaway local cluster, with a smoke test
  of `/health` and `/ask`.
- **A second document**: RAG questions over another report, to check the prompt and chunking
  aren't tuned to one document.

## Credits

The agents' roles (calculator, document drafter, RAG over a PDF, MCP client) follow a
public LangGraph course; the code here is a rewrite. New here: the shared loop with its
step limit and tool-error handling, the drafter's state and file confinement, page citations
and refusals, the API, the tests, the eval harness, CI and Compose. The weather MCP server
is adapted from the [MCP quickstart](https://modelcontextprotocol.io/quickstart/server).

## License

MIT; see `LICENSE`. The RAG document is a US government work (public domain).
