#!/usr/bin/env bash
# Shows where Ollama has loaded each model: how much of it is in VRAM (GPU) vs RAM (CPU).
# Usage: bash scripts/ollama-device.sh [base-url]   (default $OLLAMA_BASE_URL or :11434)
# Load a model first (ask the API a question, or `ollama run <model> hi`).
set -euo pipefail

url="${1:-${OLLAMA_BASE_URL:-http://localhost:11434}}"
json=$(curl -fsS "$url/api/ps") || { echo "Can't reach Ollama at $url" >&2; exit 1; }

# The first Python that runs: on Windows, `python3` may be the Microsoft Store stub.
py=""
for candidate in python3 python; do
  if "$candidate" -c "" >/dev/null 2>&1; then py=$candidate; break; fi
done
[ -n "$py" ] || { echo "Needs Python 3 on PATH to read Ollama's reply" >&2; exit 1; }

"$py" - "$json" <<'EOF'
import json, sys

models = json.loads(sys.argv[1]).get("models", [])
if not models:
    sys.exit("No model loaded. Ask the API a question first, then rerun.")
for m in models:
    size, vram = m.get("size", 0), m.get("size_vram", 0)
    share = vram / size if size else 0.0
    where = "GPU" if share >= 0.99 else "CPU" if share <= 0.01 else "split GPU/CPU"
    print(f"{m['name']}: {size / 1e9:.1f} GB, {share:.0%} in VRAM -> {where}")
EOF
