"""Client-supplied paths are confined to allowed folders (synthetic files only)."""
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import utils.path_guard as pg
from utils.path_guard import PathNotAllowed, resolve_allowed


def test_allows_file_inside_root(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    f = root / "a.csv"; f.write_text("x\n1\n")
    assert resolve_allowed(str(f), [root]) == f.resolve()


def test_denies_outside_root(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    other = tmp_path / "secret.csv"; other.write_text("s")
    with pytest.raises(PathNotAllowed):
        resolve_allowed(str(other), [root])


def test_denies_dotdot_escape(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    (tmp_path / "secret.csv").write_text("s")
    with pytest.raises(PathNotAllowed):
        resolve_allowed(str(root / ".." / "secret.csv"), [root])


def test_denies_symlink_escape(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    secret = tmp_path / "secret.csv"; secret.write_text("s")
    link = root / "innocent.csv"
    os.symlink(secret, link)
    with pytest.raises(PathNotAllowed):
        resolve_allowed(str(link), [root])


def test_denies_sibling_with_same_prefix(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    sib = tmp_path / "up_evil"; sib.mkdir()
    f = sib / "a.csv"; f.write_text("s")
    with pytest.raises(PathNotAllowed):
        resolve_allowed(str(f), [root])


def test_denies_directory_missing_and_nul(tmp_path):
    root = tmp_path / "up"; root.mkdir()
    for bad in (str(root), str(root / "nope.csv"), "a\x00b", ""):
        with pytest.raises(PathNotAllowed):
            resolve_allowed(bad, [root])


def test_extra_root_is_explicit_opt_in(tmp_path, monkeypatch):
    extra = tmp_path / "shared"; extra.mkdir()
    f = extra / "d.csv"; f.write_text("x")
    assert str(extra.resolve()) not in [str(r) for r in pg.allowed_roots()]
    monkeypatch.setenv("RAFIQ_EXTRA_FILE_ROOTS", str(extra))
    assert resolve_allowed(str(f)) == f.resolve()


def _client(monkeypatch, root):
    import api.routes.file as file_api
    monkeypatch.setattr(pg, "allowed_roots", lambda: [root])
    # The real task manager needs Redis; the guard is what is under test.
    monkeypatch.setattr(file_api.file_svc, "start_eda_task", lambda *a, **k: "task-1")
    app = FastAPI(); app.include_router(file_api.router)
    return TestClient(app)


def test_eda_route_denies_outside_and_allows_inside(tmp_path, monkeypatch):
    root = tmp_path / "up"; root.mkdir()
    ok = root / "in.csv"; ok.write_text("a,b\n1,2\n3,4\n")
    secret = tmp_path / "secret.csv"; secret.write_text("a,b\n9,9\n")
    c = _client(monkeypatch, root)
    r = c.post("/api/file/eda/run", json={"file_path": str(secret)})
    assert r.status_code == 403
    r = c.post("/api/file/eda/run", json={"file_path": str(ok)})
    assert r.status_code == 200 and r.json()["status"] == "started"


def test_analyze_route_denies_outside(tmp_path, monkeypatch):
    root = tmp_path / "up"; root.mkdir()
    secret = tmp_path / "secret.csv"; secret.write_text("s")
    c = _client(monkeypatch, root)
    r = c.post("/api/file/analyze", data={"file_path": str(secret)})
    assert r.status_code == 403
