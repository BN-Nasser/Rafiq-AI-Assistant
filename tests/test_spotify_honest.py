import asyncio

from services.multimedia.spotify import SpotifyController


class _R:
    def __init__(self, code, body=None):
        self.status_code, self._b = code, body or {}

    def json(self):
        return self._b


def _ctl(monkeypatch, resp):
    c = SpotifyController()
    monkeypatch.setenv("SPOTIFY_ACCESS_TOKEN", "t")

    async def fake(*a, **k):
        return resp
    monkeypatch.setattr(c, "_request", fake)
    return c


def test_play_success(monkeypatch):
    assert "Playing" in asyncio.run(_ctl(monkeypatch, _R(204)).handle("play some music"))


def test_play_failure_is_not_reported_as_playing(monkeypatch):
    out = asyncio.run(_ctl(monkeypatch, _R(404)).handle("play"))
    assert "Playing" not in out and "device" in out


def test_no_token_says_not_connected(monkeypatch):
    monkeypatch.delenv("SPOTIFY_ACCESS_TOKEN", raising=False)
    out = asyncio.run(SpotifyController().handle("pause"))
    assert "SPOTIFY_ACCESS_TOKEN" in out


def test_word_boundary_play(monkeypatch):
    # "display" must not be treated as "play"
    c = _ctl(monkeypatch, _R(200, {}))
    out = asyncio.run(c.handle("display my stats"))
    assert "Playing" not in out and "paused" not in out
