"""Offline checks for contact groups: reply allow-list, group resolve, approval-gated send.
No network, no keys, no WhatsApp bridge."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import contact_groups as cg  # noqa: E402


def _data():
    return {"groups": [
        {"name": "Family", "members": [
            {"id": "201111111111@c.us", "name": "Mum", "type": "contact"},
            {"id": "201222222222@c.us", "name": "Dad", "type": "contact"}]},
        {"name": "Work", "allow_reply": True, "allow_send": True, "members": [
            {"id": "201333333333@c.us", "name": "Sara", "type": "contact"},
            {"id": "1203630000@g.us", "name": "Team chat", "type": "wa_group"}]},
    ]}


def _write(tmp_path, data):
    p = tmp_path / "wl.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_defaults_off_and_ids_stable(tmp_path):
    p = _write(tmp_path, _data())
    a, b = cg.load(p), cg.load(p)
    fam = a["groups"][0]
    assert fam["allow_reply"] is False and fam["allow_send"] is False
    assert [g["id"] for g in a["groups"]] == [g["id"] for g in b["groups"]]
    assert fam["id"] != a["groups"][1]["id"]


def test_old_fields_kept(tmp_path):
    d = _data()
    d["groups"][0]["personality"] = "friendly"
    d["groups"][0]["auto_reply"] = False
    g = cg.load(_write(tmp_path, d))["groups"][0]
    assert g["personality"] == "friendly" and g["auto_reply"] is False


def test_reply_default_changes_nothing(tmp_path):
    d = _data()
    d["groups"][1]["allow_reply"] = False
    p = _write(tmp_path, d)
    assert cg.sender_may_reply("201111111111", p) is False
    assert cg.sender_may_reply("201333333333", p) is False
    assert cg.sender_may_reply("201333333333", tmp_path / "missing.json") is False


def test_reply_only_switched_on_groups(tmp_path):
    p = _write(tmp_path, _data())
    assert cg.sender_may_reply("201333333333", p) is True       # Work: ON
    assert cg.sender_may_reply("201333333333@c.us", p) is True
    assert cg.sender_may_reply("01333333333", p) is True         # local format, same last 10
    assert cg.sender_may_reply("201111111111", p) is False       # Family: OFF
    assert cg.sender_may_reply("201999999999", p) is False       # stranger
    assert cg.sender_may_reply("", p) is False
    assert cg.sender_may_reply("1203630000@g.us", p) is False    # wa_group is not a person


def test_resolve_by_name_and_id(tmp_path):
    d = cg.load(_write(tmp_path, _data()))
    assert cg.resolve_group(d, " work ")["group"]["name"] == "Work"
    gid = d["groups"][0]["id"]
    assert cg.resolve_group(d, gid)["group"]["name"] == "Family"
    assert cg.resolve_group(d, "nope")["error"] == "group_not_found"
    assert cg.resolve_group(d, "")["error"] == "no_group_given"
    d["groups"].append({"name": "work", "members": []})
    d["groups"] = [cg.normalize_group(g) for g in d["groups"]]
    assert cg.resolve_group(d, "WORK")["error"] == "ambiguous_group"


def test_send_needs_permission(tmp_path):
    d = cg.load(_write(tmp_path, _data()))
    fam = d["groups"][0]
    assert cg.make_preview(fam, "hi")["error"] == "send_not_allowed"
    assert cg.check_approval(fam, "hi", "1.x") == "send_not_allowed"


def test_preview_lists_exact_recipients_and_text(tmp_path):
    work = cg.load(_write(tmp_path, _data()))["groups"][1]
    pv = cg.make_preview(work, "  Meeting at 5  ")
    assert pv["message"] == "Meeting at 5" and pv["recipient_count"] == 2
    assert [r["name"] for r in pv["recipients"]] == ["Sara", "Team chat"]
    assert pv["requires_approval"] is True
    assert cg.make_preview(work, "   ")["error"] == "empty_message"


def test_approval_matches_only_exact_send(tmp_path):
    work = cg.load(_write(tmp_path, _data()))["groups"][1]
    tok = cg.make_preview(work, "Meeting at 5")["approval_token"]
    assert cg.check_approval(work, "Meeting at 5", tok) is None
    assert cg.check_approval(work, "Meeting at 6", tok) == "approval_mismatch"   # text changed
    assert cg.check_approval(work, "Meeting at 5", "garbage") == "bad_token"
    work2 = json.loads(json.dumps(work))
    work2["members"].append({"id": "201444444444@c.us", "name": "New", "type": "contact"})
    assert cg.check_approval(work2, "Meeting at 5", tok) == "approval_mismatch"  # members changed
    assert cg.check_approval(work, "Meeting at 5", tok, media_path="/x.png") == "approval_mismatch"


def test_token_expires():
    g = cg.normalize_group({"name": "G", "allow_send": True,
                            "members": [{"id": "201555555555@c.us", "name": "A", "type": "contact"}]})
    now = time.time()
    tok = cg.make_preview(g, "hello", now=now)["approval_token"]
    assert cg.check_approval(g, "hello", tok, now=now + 60) is None
    assert cg.check_approval(g, "hello", tok, now=now + 601) == "token_expired"


def test_forged_token_rejected():
    g = cg.normalize_group({"name": "G", "allow_send": True,
                            "members": [{"id": "201555555555@c.us", "name": "A", "type": "contact"}]})
    exp = int(time.time()) + 300
    assert cg.check_approval(g, "hello", f"{exp}.{'0' * 40}") == "approval_mismatch"
