"""Offline tests: memory graph builder and route (fake collections, no Chroma)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api.routes import memory_graph as mg  # noqa: E402
from utils.memory_graph import build_graph  # noqa: E402


def test_empty():
    g = build_graph({})
    assert [n["id"] for n in g["nodes"]] == ["you"] and g["edges"] == [] and g["total"] == 0


def test_hubs_items_and_counts():
    g = build_graph({"semantic": {"count": 5, "items": [{"id": "a", "text": "The user lives in Cairo Egypt"}]},
                     "working": {"count": 0, "items": []}})
    ids = {n["id"] for n in g["nodes"]}
    assert {"you", "layer:semantic", "layer:working", "semantic:a"} <= ids
    assert g["counts"] == {"semantic": 5, "working": 0}
    assert g["truncated"] is True and g["shown"] == 1 and g["total"] == 5
    assert {"from": "layer:semantic", "to": "semantic:a", "kind": "has"} in g["edges"]


def test_related_links_need_two_shared_words_and_are_capped():
    items = [{"id": str(i), "text": "project alpha deadline friday report"} for i in range(6)]
    items.append({"id": "x", "text": "completely different sentence here"})
    g = build_graph({"episodic": {"count": 7, "items": items}}, links_per_node=2)
    rel = [e for e in g["edges"] if e["kind"] == "related"]
    assert rel and all(e["from"] != "episodic:x" and e["to"] != "episodic:x" for e in rel)
    deg = {}
    for e in rel:
        deg[e["from"]] = deg.get(e["from"], 0) + 1
        deg[e["to"]] = deg.get(e["to"], 0) + 1
    assert max(deg.values()) <= 2


def test_long_text_is_clipped_and_deterministic():
    long = "word " * 200
    a = build_graph({"semantic": {"count": 1, "items": [{"id": "1", "text": long}]}})
    b = build_graph({"semantic": {"count": 1, "items": [{"id": "1", "text": long}]}})
    assert a == b
    item = [n for n in a["nodes"] if n["kind"] == "item"][0]
    assert len(item["label"]) <= 48 and len(item["text"]) <= 280


class _Col:
    def __init__(self, docs, boom=False):
        self.docs, self.boom = docs, boom

    def count(self):
        if self.boom:
            raise RuntimeError("x")
        return len(self.docs)

    def get(self, limit=10, include=None):
        d = self.docs[:limit]
        return {"ids": [f"i{i}" for i in range(len(d))], "documents": d,
                "metadatas": [{"importance": 4} for _ in d]}


class _Mgr:
    collections = {"semantic": _Col(["Likes tea with mint", "Works on Rafiq assistant project"]),
                   "episodic": _Col([], boom=True)}


def _client():
    app = FastAPI()
    app.include_router(mg.router)
    return TestClient(app)


def test_route_live(monkeypatch):
    monkeypatch.setattr(mg, "_manager", lambda: _Mgr())
    r = _client().get("/api/memory/graph?limit=5").json()
    assert r["live"] is True and r["counts"]["semantic"] == 2 and r["counts"]["episodic"] == 0
    assert any(n.get("importance") == 4 for n in r["nodes"])


def test_route_not_available(monkeypatch):
    def boom():
        raise ImportError("no chromadb")
    monkeypatch.setattr(mg, "_manager", boom)
    r = _client().get("/api/memory/graph").json()
    # The import error's own text is not shown: a missing install is
    # reported as its own actionable sentence instead.
    assert r["live"] is False and r["error"] == mg.MEMORY_NOT_INSTALLED
    assert r["nodes"] == []


def test_limit_is_clamped(monkeypatch):
    seen = {}
    monkeypatch.setattr(mg, "_read_layers", lambda m, l: seen.setdefault("l", l) and {})
    monkeypatch.setattr(mg, "_manager", lambda: object())
    _client().get("/api/memory/graph?limit=9999")
    assert seen["l"] == 60
