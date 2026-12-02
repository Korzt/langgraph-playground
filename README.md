# langgraph-playground

[![CI](https://github.com/Korzt/langgraph-playground/actions/workflows/ci.yml/badge.svg)](https://github.com/Korzt/langgraph-playground/actions/workflows/ci.yml)
[![Eval](https://github.com/Korzt/langgraph-playground/actions/workflows/eval.yml/badge.svg)](https://github.com/Korzt/langgraph-playground/actions/workflows/eval.yml)

LangGraph agents and RAG running on a local open-source model (Ollama), with local
embeddings. No API key needed; Gemini is optional.

> Work in progress on branch `showcase-upgrade`: tests, CI, an evaluation harness and a
> Compose setup are coming (see `.spec/features/showcase-upgrade/`).

## What's here

All four agents share one tool-calling loop (`src/agentlab/loop.py`) with a step limit and
tool errors returned to the model instead of crashing the run.

| Agent | Run | What it does |
|---|---|---|
| Calculator | `python -m agentlab.react` | Arithmetic through tool calls |
| MCP agent | `python -m agentlab.mcp_agent` | Tools from MCP servers over stdio: arithmetic, product catalog, US weather |
| Drafter | `python -m agentlab.drafter` | Edits a document with you; saves to `drafts/` |
| RAG | `python -m agentlab.rag` | Answers questions about a CBO report, citing pages |

- `src/agentlab/`: the package (`config.py`, `models.py`, `prompts.py`, agents)
- `src/agentlab/servers/`: the MCP servers (`python -m agentlab.servers.<name>`)
- `prompts/`: one versioned prompt per agent
- `servers/go-json-server/`: Go HTTP server behind the product catalog tool
- `resources/`: the RAG document (see `resources/SOURCES.md`)

## Setup

Requires Python 3.12 and [Ollama](https://ollama.com) with a tool-calling model.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
pip install -e . --no-deps
ollama pull qwen2.5:7b
```

Settings are optional; copy `.env.example` to `.env` to change any. To use Gemini instead,
set `LLM_PROVIDER=gemini` and `GOOGLE_API_KEY`.

The RAG agent needs the CBO report in `resources/`; see `resources/SOURCES.md`. The first
run downloads the embedding model (~70 MB) and builds the vector store in `.chroma/`;
later runs reuse it.

The product catalog tool needs the Go server running:

```powershell
cd servers\go-json-server
go run .
```

## Evals

`evals/` scores the agents with deterministic scorers, running each item several times:

```powershell
python -m evals run --suite retrieval            # hit@k, MRR; no chat model needed
python -m evals run --suite agents --repeats 3   # calculator answers and tool paths, drafter files
python -m evals run --suite rag --check          # facts, page citations, refusals; exit 1 on the gate
```

Results go to `evals/results/runs/` (JSON and markdown). CI runs the retrieval suite on every
PR (`ci.yml`) and the agent and RAG suites against a small model on Ollama (`eval.yml`): a
`pr`-tagged subset on PRs, the full set weekly.

## Credits

The agents' roles (calculator, document drafter, RAG over a PDF, MCP client) follow a
public LangGraph course; the code here is a rewrite. The weather MCP server is adapted
from the [MCP quickstart](https://modelcontextprotocol.io/quickstart/server).

## License

MIT; see `LICENSE`. The RAG document is a US government work (public domain).
