"""Offline tests for Purge / Compact. Fake collections, real FastAPI TestClient."""
import sys, types
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from utils import memory_maintenance as mm
from api.routes import memory_maintenance as route

TTL = {"semantic": None, "episodic": 30, "preferences": None, "working": 1}
today = datetime.utcnow()
d = lambda n: (today - timedelta(days=n)).strftime("%Y-%m-%d")


class FakeCol:
    def __init__(self, rows):
        self.rows = dict(rows)

    def count(self):
        return len(self.rows)

    def get(self, limit=10, include=None):
        ids = list(self.rows)[:limit]
        return {"ids": ids, "documents": [self.rows[i][0] for i in ids],
                "metadatas": [self.rows[i][1] for i in ids]}

    def delete(self, ids):
        for i in ids:
            self.rows.pop(i, None)


class FakeMgr:
    def __init__(self):
        self.collections = {
            "semantic": FakeCol({"s1": ("The user lives in Cairo", {"importance": 3}),
                                 "s2": ("the user lives in cairo.", {"importance": 2}),
                                 "s3": ("Likes tea", {"importance": 1}),
                                 "s4": ("Works on Rafiq", {})}),
            "episodic": FakeCol({"e1": ("Sent report", {"date": d(40)}),
                                 "e2": ("Sent report yesterday", {"date": d(1)}),
                                 "e3": ("Booked a call", {"date": d(5), "importance": 3})}),
            "preferences": FakeCol({"p1": ("Short replies", {"importance": 3})}),
            "working": FakeCol({"w1": ("old chat", {"date": d(3)}), "w2": ("now chat", {"date": d(0)})}),
        }


def client(mgr):
    route._manager = lambda: mgr
    route._ttls = lambda: TTL
    app = FastAPI()
    app.include_router(route.router)
    return TestClient(app)


def test_purge_rules():
    m = FakeMgr()
    layers, _ = route._read(m)
    hits = mm.plan_purge(layers, TTL)
    assert [i["id"] for i in hits["episodic"]] == ["e1"]
    assert [i["id"] for i in hits["working"]] == ["w1"]
    assert [i["id"] for i in hits["semantic"]] == ["s3"]  # low importance only
    assert hits["preferences"] == []


def test_compact_keeps_best():
    m = FakeMgr()
    layers, _ = route._read(m)
    hits = mm.plan_compact(layers)
    assert [i["id"] for i in hits["semantic"]] == ["s2"]  # s1 has higher importance
    assert hits["episodic"] == [] and hits["working"] == []


def test_preview_deletes_nothing_and_run_deletes_exact():
    m = FakeMgr()
    c = client(m)
    p = c.post("/api/memory/maintenance/preview", json={"action": "purge"}).json()
    assert p["total"] == 3 and p["per_layer"]["episodic"] == 1 and p["token"]
    assert p["stays"]["episodic"] == 2 and len(p["samples"]) == 3
    assert sum(col.count() for col in m.collections.values()) == 10
    r = c.post("/api/memory/maintenance/run", json={"action": "purge", "token": p["token"]})
    assert r.status_code == 200 and r.json()["removed"] == 3
    assert "e1" not in m.collections["episodic"].rows and "s3" not in m.collections["semantic"].rows
    assert "e2" in m.collections["episodic"].rows


def test_changed_memory_is_409_and_bad_token_refused():
    m = FakeMgr()
    c = client(m)
    p = c.post("/api/memory/maintenance/preview", json={"action": "compact"}).json()
    m.collections["semantic"].rows["s9"] = ("The user lives in Cairo!", {"importance": 1})
    r = c.post("/api/memory/maintenance/run", json={"action": "compact", "token": p["token"]})
    assert r.status_code == 409
    assert c.post("/api/memory/maintenance/run", json={"action": "compact", "token": "x"}).status_code == 400
    assert c.post("/api/memory/maintenance/run", json={"action": "purge", "token": p["token"]}).status_code in (400, 409)
    assert "s2" in m.collections["semantic"].rows


def test_token_expires_and_wrong_action():
    m = FakeMgr()
    layers, totals = route._read(m)
    hits = mm.plan_purge(layers, TTL)
    prev = mm.make_preview("purge", hits, totals, now=1000)
    assert mm.check_token("purge", hits, prev["token"], now=1000 + 601) == "token_expired"
    assert mm.check_token("compact", hits, prev["token"], now=1001) == "memory_changed"
    assert client(m).post("/api/memory/maintenance/preview", json={"action": "wipe"}).status_code == 400


def test_empty_is_zero_with_no_token():
    m = FakeMgr()
    for col in m.collections.values():
        col.rows.clear()
    p = client(m).post("/api/memory/maintenance/preview", json={"action": "purge"}).json()
    assert p["total"] == 0 and p["token"] == ""
