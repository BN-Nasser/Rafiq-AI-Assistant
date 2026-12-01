"""Saved contact directory + sync (pure helpers, no network).

Saved contacts live in data/whatsapp_contacts.json: {"contacts": [{id, name, number, source, added_at}]}.
Sync only ADDS contacts that are not saved yet (matched by phone number). It never edits or
removes saved contacts and never touches group memberships.
"""
import json
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

from utils.contact_groups import BASE_DIR, digits, same_number

DEFAULT_PATH = BASE_DIR / "data" / "whatsapp_contacts.json"


def normalize_contact(raw: dict, source: str = "whatsapp") -> Optional[dict]:
    """Accepts the bridge's contact shape (id/_serialized, name/pushname, number) or ours."""
    if not isinstance(raw, dict):
        return None
    rid = raw.get("id")
    if isinstance(rid, dict):
        rid = rid.get("_serialized") or rid.get("user")
    rid = str(rid or raw.get("_serialized") or raw.get("number") or "")
    if "@g.us" in rid:
        return None  # groups are not contacts
    num = digits(raw.get("number") or rid)
    if not num:
        return None
    name = str(raw.get("name") or raw.get("pushname") or raw.get("shortName") or raw.get("notify") or "").strip()
    return {"id": f"{num}@c.us", "name": name or f"+{num}", "number": num, "source": source}


def load(path: Optional[Path] = None) -> dict:
    try:
        data = json.loads(Path(path or DEFAULT_PATH).read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("contacts"), list):
        data = {"contacts": []}
    return data


def save(data: dict, path: Optional[Path] = None) -> None:
    p = Path(path or DEFAULT_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def diff_contacts(saved: List[dict], source: List[dict], source_name: str = "whatsapp") -> dict:
    """New = in source, not saved yet. Duplicates inside the source count once."""
    known = [c.get("number") or digits(c.get("id", "")) for c in saved]
    new: List[dict] = []
    skipped = 0
    for raw in source:
        c = normalize_contact(raw, source_name)
        if not c:
            skipped += 1
            continue
        if any(same_number(c["number"], k) for k in known):
            continue
        new.append(c)
        known.append(c["number"])
    return {"new": new, "new_count": len(new), "skipped_invalid": skipped,
            "already_saved": max(0, len(source) - len(new) - skipped)}


def merge_new(data: dict, new: List[dict], now: Optional[float] = None) -> dict:
    """Append only contacts that are still missing. Returns {added, data}. Saved ones stay as they are."""
    ts = int(now if now is not None else time.time())
    added = []
    for c in new:
        c = normalize_contact(c, c.get("source", "whatsapp")) if "number" not in c else dict(c)
        if not c:
            continue
        if any(same_number(c["number"], k.get("number") or digits(k.get("id", ""))) for k in data["contacts"]):
            continue
        c["added_at"] = ts
        data["contacts"].append(c)
        added.append(c)
    return {"added": added, "added_count": len(added), "data": data}


def _full_number(raw: str, default_cc: str = "") -> str:
    d = digits(raw)
    if d.startswith("00"):
        return d[2:]
    if default_cc and d.startswith("0") and not str(raw).strip().startswith("+"):
        return default_cc + d[1:]
    return d


def parse_vcf(text: str, default_cc: str = "") -> List[dict]:
    """Small vCard reader: FN (or N) plus every TEL. One entry per phone number.
    default_cc (e.g. "20") turns local numbers that start with 0 into full numbers; empty = leave as is."""
    out = []
    for block in re.split(r"(?i)BEGIN:VCARD", text or "")[1:]:
        block = block.split("END:VCARD")[0]
        block = re.sub(r"\r?\n[ \t]", "", block)  # unfold long lines
        name = ""
        tels = []
        for line in block.splitlines():
            key, _, val = line.partition(":")
            k = key.split(";")[0].strip().upper()
            if k == "FN" and val.strip():
                name = val.strip()
            elif k == "N" and not name:
                name = " ".join(p for p in reversed(val.split(";")[:2]) if p.strip()).strip()
            elif k == "TEL" and digits(val):
                tels.append(val.strip())
        for t in tels:
            out.append({"name": name, "number": _full_number(t, default_cc)})
    return out


def search(contacts: List[dict], query: str, groups: Optional[List[dict]] = None, limit: int = 200) -> List[dict]:
    """Live search by name or number. Adds the names of the groups each contact is in."""
    q = (query or "").strip().lower()
    qd = digits(q)
    res = []
    for c in contacts:
        name = str(c.get("name", ""))
        num = c.get("number") or digits(c.get("id", ""))
        if q and not (q in name.lower() or (qd and qd in num)):
            continue
        chips = [g.get("name", "") for g in (groups or [])
                 if any(m.get("type", "contact") == "contact" and same_number(m.get("id", ""), num)
                        for m in g.get("members", []))]
        res.append({**c, "number": num, "groups": chips})
    res.sort(key=lambda c: (str(c.get("name", "")).lower(), c["number"]))
    return res[:limit]
