import subprocess

import httpx
import pytest

from evals import device


def client_for(payload, status=200):
    def handler(request):
        assert request.url.path == "/api/ps"
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


PS = {
    "models": [
        {"name": "other:1b", "model": "other:1b", "size": 100, "size_vram": 0},
        {"name": "qwen2.5:7b", "model": "qwen2.5:7b", "size": 5_000, "size_vram": 5_000},
    ]
}


@pytest.fixture(autouse=True)
def no_gpu(monkeypatch):
    monkeypatch.setattr(device.shutil, "which", lambda name: None)


@pytest.mark.parametrize(
    ("share", "where"), [(1.0, "gpu"), (0.995, "gpu"), (0.0, "cpu"), (0.5, "split")]
)
def test_placement(share, where):
    assert device.placement(share) == where


def test_reads_the_named_model():
    result = device.ollama_device("http://o:11434/", "qwen2.5:7b", client_for(PS))
    assert result == {
        "model": "qwen2.5:7b",
        "size_bytes": 5_000,
        "vram_share": 1.0,
        "placement": "gpu",
        "gpu": None,
    }


@pytest.mark.parametrize(
    "client",
    [
        client_for({"models": []}),
        client_for(PS, status=500),
        client_for({"models": [{"name": "qwen2.5:7b", "size": 0}]}),
    ],
)
def test_unknown_when_ollama_cant_say(client):
    assert device.ollama_device("http://o:11434", "qwen2.5:7b", client) is None


def test_gpu_name(monkeypatch):
    monkeypatch.setattr(device.shutil, "which", lambda name: "/usr/bin/nvidia-smi")
    monkeypatch.setattr(
        device.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="NVIDIA GeForce RTX 3060\n"),
    )
    assert device.gpu_name() == "NVIDIA GeForce RTX 3060"

    def broken(*a, **k):
        raise subprocess.TimeoutExpired("nvidia-smi", 10)

    monkeypatch.setattr(device.subprocess, "run", broken)
    assert device.gpu_name() is None


def test_report_shows_device():
    from evals import runner

    result = {
        "suite": "agents",
        "git_sha": "abc",
        "repeats": 1,
        "items": [],
        "metrics": {},
        "spread": {},
        "report_only": [],
        "flaky": [],
        "failing": [],
        "latency_s": 2.0,
        "device": {"placement": "gpu", "vram_share": 1.0, "gpu": "RTX 3060"},
    }
    assert "2.00s on gpu (100% in VRAM, RTX 3060)" in runner.markdown(result)
