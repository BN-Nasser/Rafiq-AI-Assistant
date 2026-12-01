"""Offline checks for the contact directory: sync diff, vcf import, search. No network."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import contact_directory as cd  # noqa: E402


def _saved():
    return [{"id": "201111111111@c.us", "name": "Mum", "number": "201111111111", "source": "whatsapp"}]


def test_diff_finds_only_new():
    src = [{"id": "201111111111@c.us", "name": "Mum (new name)"},
           {"id": "201222222222@c.us", "name": "Dad"},
           {"id": "201222222222@c.us", "name": "Dad again"}]
    d = cd.diff_contacts(_saved(), src)
    assert [c["name"] for c in d["new"]] == ["Dad"]          # duplicate in source counts once
    assert d["new_count"] == 1 and d["already_saved"] == 2


def test_diff_matches_local_number_format():
    d = cd.diff_contacts(_saved(), [{"name": "Mum", "number": "01111111111"}])
    assert d["new_count"] == 0


def test_diff_skips_groups_and_junk():
    d = cd.diff_contacts([], [{"id": "1203@g.us", "name": "Team"}, {"name": "no number"}, "x",
                              {"id": {"_serialized": "201333333333@c.us"}, "pushname": "Sara"}])
    assert [c["name"] for c in d["new"]] == ["Sara"] and d["skipped_invalid"] == 3


def test_merge_adds_only_missing_and_keeps_saved():
    data = {"contacts": _saved()}
    src = [{"id": "201111111111@c.us", "name": "Changed"}, {"id": "201222222222@c.us", "name": "Dad"}]
    new = cd.diff_contacts(data["contacts"], src)["new"]
    r = cd.merge_new(data, new, now=100)
    assert r["added_count"] == 1 and len(data["contacts"]) == 2
    assert data["contacts"][0]["name"] == "Mum"               # untouched
    assert data["contacts"][1]["added_at"] == 100
    assert cd.merge_new(data, new)["added_count"] == 0        # second sync adds nothing


def test_save_and_load_roundtrip(tmp_path):
    p = tmp_path / "c.json"
    assert cd.load(p) == {"contacts": []}
    cd.save({"contacts": _saved()}, p)
    assert cd.load(p)["contacts"][0]["name"] == "Mum"
    p.write_text("not json")
    assert cd.load(p) == {"contacts": []}


def test_vcf_parse():
    vcf = ("BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Sara Ali\r\nTEL;TYPE=CELL:+20 133 333 3333\r\nEND:VCARD\r\n"
           "BEGIN:VCARD\r\nN:Hassan;Omar;;;\r\nTEL:0122 222 2222\r\nTEL:+201555555555\r\nEND:VCARD\r\n")
    got = cd.parse_vcf(vcf)
    assert got[0] == {"name": "Sara Ali", "number": "201333333333"}
    assert [g["name"] for g in got[1:]] == ["Omar Hassan", "Omar Hassan"] and len(got) == 3
    assert cd.parse_vcf("") == []
    cc = cd.parse_vcf(vcf, default_cc="20")
    assert [c["number"] for c in cc] == ["201333333333", "201222222222", "201555555555"]


def test_search_name_number_and_group_chips():
    contacts = [{"id": "201111111111@c.us", "name": "Mum", "number": "201111111111"},
                {"id": "201333333333@c.us", "name": "Sara", "number": "201333333333"}]
    groups = [{"name": "Family", "members": [{"id": "201111111111@c.us", "type": "contact"}]},
              {"name": "Work", "members": [{"id": "201333333333@c.us", "type": "contact"},
                                           {"id": "201111111111@c.us", "type": "contact"}]}]
    assert [c["name"] for c in cd.search(contacts, "sa", groups)] == ["Sara"]
    assert [c["name"] for c in cd.search(contacts, "1111", groups)] == ["Mum"]
    mum = cd.search(contacts, "", groups)[0]
    assert mum["name"] == "Mum" and mum["groups"] == ["Family", "Work"]
    assert cd.search(contacts, "zzz", groups) == []
