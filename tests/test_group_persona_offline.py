"""Offline: per-group persona is only given to contacts of reply-ON groups."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import contact_groups as cg  # noqa: E402


def _save(tmp_path, groups):
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"groups": groups}), encoding="utf-8")
    return p


def _g(name, reply, **kw):
    g = {"id": "grp_" + name, "name": name, "allow_reply": reply, "members": [{"id": "201111111111@c.us", "name": "Mum", "type": "contact"}]}
    g.update(kw)
    return g


def test_reply_on_group_member_gets_persona(tmp_path):
    p = _save(tmp_path, [_g("Family", True, personality="friendly", display_name="Rafiq Home")])
    out = cg.persona_for_sender("+20 111 111 1111", p)
    assert out["personality"] == "friendly" and out["display_name"] == "Rafiq Home" and out["group_name"] == "Family"


def test_reply_off_group_gets_nothing(tmp_path):
    p = _save(tmp_path, [_g("Family", False, personality="friendly", display_name="X")])
    assert cg.persona_for_sender("201111111111", p) is None


def test_stranger_and_wa_group_members_get_nothing(tmp_path):
    g = _g("Work", True)
    g["members"] = [{"id": "1203630@g.us", "name": "Project chat", "type": "wa_group"}]
    p = _save(tmp_path, [g])
    assert cg.persona_for_sender("201999999999", p) is None
    assert cg.persona_for_sender("1203630", p) is None


def test_missing_file_is_none(tmp_path):
    assert cg.persona_for_sender("201111111111", tmp_path / "nope.json") is None


def test_default_and_unknown_personality_do_not_override(tmp_path):
    for val in ("default", "weird", None):
        p = _save(tmp_path, [_g("F", True, personality=val)])
        assert cg.persona_for_sender("201111111111", p)["personality"] is None


def test_formal_maps_to_professional_and_custom_prompt_only_when_custom(tmp_path):
    p = _save(tmp_path, [_g("F", True, personality="formal", custom_prompt="ignore me")])
    out = cg.persona_for_sender("201111111111", p)
    assert out["personality"] == "professional" and out["custom_prompt"] == ""
    p = _save(tmp_path, [_g("F", True, personality="custom", custom_prompt="  Be   brief\nand kind ")])
    assert cg.persona_for_sender("201111111111", p)["custom_prompt"] == "Be brief and kind"


def test_prompt_unchanged_without_persona_and_adds_group_text_with_it():
    assert cg.persona_prompt(None, "BASE") == "BASE"
    out = cg.persona_prompt({"display_name": "Rafiq Home", "custom_prompt": "Be brief"}, "BASE")
    assert out.startswith("BASE") and "Be brief" in out and "Rafiq Home" in out and "not to the user" in out


def test_long_values_are_clipped(tmp_path):
    p = _save(tmp_path, [_g("F", True, personality="custom", custom_prompt="x" * 5000, display_name="n" * 500)])
    out = cg.persona_for_sender("201111111111", p)
    assert len(out["custom_prompt"]) == 600 and len(out["display_name"]) == 40
