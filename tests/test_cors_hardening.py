"""CORS hardening: cross-origin browser calls from arbitrary sites must be denied.

The web UI is served same-origin, so only localhost development origins (plus any
CORS_ORIGINS env entries) may call the API cross-origin. A wildcard origin with
credentials would let any website read this local API from the user's browser.
"""
import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    server = importlib.import_module("config.server")
    return TestClient(server.app)


def test_foreign_origin_not_reflected_on_simple_request(client):
    resp = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert resp.status_code == 200
    assert not resp.headers.get("access-control-allow-origin")


def test_foreign_origin_preflight_rejected(client):
    resp = client.options(
        "/api/health",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert not resp.headers.get("access-control-allow-origin")


def test_localhost_origin_allowed(client):
    resp = client.get("/api/health", headers={"Origin": "http://localhost:8765"})
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:8765"
