"""Every path that writes a credential file must be private and atomic.

The setup wizard wrote services.env in place with default permissions, and the
whitelist save relied on a chmod that some filesystems refuse, so the file's
permissions depended on the umask instead of on the code.
"""
import json
import os
import stat

import graph.setup as setup_wizard
import api.routes.whatsapp as wa_module


def _mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_the_setup_wizard_writes_through_the_shared_writer(tmp_path, monkeypatch):
    env = tmp_path / "services.env"
    monkeypatch.setattr(setup_wizard, "SERVICES_ENV", env)

    setup_wizard.save_env("TELEGRAM_BOT_TOKEN", "abc")

    assert env.read_text(encoding="utf-8").strip() == "TELEGRAM_BOT_TOKEN=abc"
    assert _mode(env) == 0o600
    assert os.environ["TELEGRAM_BOT_TOKEN"] == "abc"


def test_the_setup_wizard_merges_instead_of_overwriting(tmp_path, monkeypatch):
    env = tmp_path / "services.env"
    env.write_text("# comment\nOTHER=1\n", encoding="utf-8")
    monkeypatch.setattr(setup_wizard, "SERVICES_ENV", env)

    setup_wizard.save_env("NOTION_API_KEY", "xyz")

    text = env.read_text(encoding="utf-8")
    assert "# comment" in text
    assert "OTHER=1" in text
    assert "NOTION_API_KEY=xyz" in text


def test_the_setup_wizard_refuses_a_value_that_would_add_a_variable(tmp_path, monkeypatch):
    env = tmp_path / "services.env"
    monkeypatch.setattr(setup_wizard, "SERVICES_ENV", env)
    setup_wizard.save_env("SAFE", "1")

    try:
        setup_wizard.save_env("NOTION_API_KEY", "abc\nINJECTED=1")
    except ValueError:
        pass
    else:
        raise AssertionError("a value with a newline must be refused")

    assert "INJECTED" not in env.read_text(encoding="utf-8")


def test_the_whitelist_is_owner_only_even_if_chmod_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "whatsapp_whitelist.json"
    monkeypatch.setattr(wa_module, "WHITELIST_FILE", str(path))
    monkeypatch.setattr(wa_module.os, "chmod", lambda *a, **k: (_ for _ in ()).throw(OSError("not supported")))

    wa_module._save_whitelist({"groups": [{"id": "g1"}]})

    # mkstemp creates it owner-only, so a refused chmod does not widen it.
    assert _mode(path) == 0o600
    assert json.loads(path.read_text(encoding="utf-8"))["groups"][0]["id"] == "g1"
    assert [p.name for p in tmp_path.iterdir()] == ["whatsapp_whitelist.json"]
