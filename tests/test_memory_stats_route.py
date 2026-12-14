import asyncio

import pytest

from api.routes import memory as mem_api


class _Svc:
    def get_stats(self):
        return {
            "collections": {"rafiq_semantic": {"count": 7}, "rafiq_episodic": {"count": 2}},
            "profile": {"name": "x"},
        }


def test_stats_expose_context_usage_and_facts(monkeypatch):
    monkeypatch.setattr(mem_api, "memory_svc", _Svc())

    async def fake_rich():
        return {"context_usage": {"total_pct": 12.5}, "context_window": 32000, "used_tokens": 4000,
                "usage_percent": 12.5}

    monkeypatch.setattr("config.routes.memory.get_memory_stats", fake_rich, raising=False)
    out = asyncio.run(mem_api.api_memory_stats())
    assert out["facts"] == 7
    assert out["context_usage"]["total_pct"] == 12.5
    assert out["context_window"] == 32000


def test_stats_still_return_when_context_usage_fails(monkeypatch):
    monkeypatch.setattr(mem_api, "memory_svc", _Svc())

    async def boom():
        raise RuntimeError("no chroma")

    monkeypatch.setattr("config.routes.memory.get_memory_stats", boom, raising=False)
    out = asyncio.run(mem_api.api_memory_stats())
    assert out["facts"] == 7
    assert "context_usage" not in out
