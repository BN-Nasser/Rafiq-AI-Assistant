import asyncio
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse

from agents.presentation_agent.core import PresentationCore
from config.routes.presentation import presentation_download


def test_output_path_is_anchored_to_repo_not_cwd():
    p = PresentationCore().get_output_path("deck.html")
    assert p.is_absolute()
    assert p.parent.name == "presentations"
    assert p.parent.parent.name == "outputs"
    assert (p.parent.parent.parent / "agents").is_dir()


def test_download_finds_the_generated_file():
    core = PresentationCore()
    path = core.get_output_path("unit_test_deck.html")
    path.write_text("<html>hi</html>", encoding="utf-8")
    try:
        resp = asyncio.run(presentation_download("unit_test_deck.html"))
        assert isinstance(resp, FileResponse)
        assert Path(resp.path) == path
    finally:
        path.unlink(missing_ok=True)


def test_download_refuses_path_traversal():
    resp = asyncio.run(presentation_download("../../config/config.json"))
    assert isinstance(resp, JSONResponse)
    assert resp.status_code == 404
