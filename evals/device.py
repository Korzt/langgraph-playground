"""Where the model ran: Ollama's share of it in VRAM, and the GPU's name if there is one.

Recorded next to latency in every eval result, so CPU and GPU timings are never compared
as if equal (the spec, §8a.5).
"""

from __future__ import annotations

import shutil
import subprocess

import httpx


def gpu_name() -> str | None:
    if shutil.which("nvidia-smi") is None:
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip().splitlines()[0] if out.stdout.strip() else None


def placement(vram_share: float) -> str:
    if vram_share >= 0.99:
        return "gpu"
    return "cpu" if vram_share <= 0.01 else "split"


def ollama_device(base_url: str, model: str, client: httpx.Client | None = None) -> dict | None:
    """The loaded model's VRAM share from Ollama's /api/ps; None if Ollama can't say."""
    try:
        get = (client or httpx).get
        response = get(f"{base_url.rstrip('/')}/api/ps", timeout=5.0)
        response.raise_for_status()
        loaded = response.json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return None
    entry = next((m for m in loaded if model in (m.get("name"), m.get("model"))), None)
    if entry is None or not entry.get("size"):
        return None
    share = entry.get("size_vram", 0) / entry["size"]
    return {
        "model": entry.get("name", model),
        "size_bytes": entry["size"],
        "vram_share": round(share, 3),
        "placement": placement(share),
        "gpu": gpu_name(),
    }
