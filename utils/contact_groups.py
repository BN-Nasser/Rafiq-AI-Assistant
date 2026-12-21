"""Contact groups with permissions (pure helpers, no network).

Groups live in data/whatsapp_whitelist.json under "groups". Each group has:
  id, name, members[{id, name, type}], allow_reply, allow_send (both OFF by default).

Rules:
  - allow_reply: people in this group may get replies from Rafiq. The owner always may.
    If no group has allow_reply on, nothing changes (old behavior).
  - allow_send: Rafiq may prepare a message to this group. Sending still needs a
    one-time approval token tied to the exact text and recipients.
"""
import hashlib
import hmac
import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PATH = BASE_DIR / "data" / "whatsapp_whitelist.json"
TOKEN_TTL_SECONDS = 600
_SECRET = os.urandom(32)  # per-process; tokens die on restart


def digits(value: str) -> str:
    """'201234567890@c.us' -> '201234567890'."""
    return re.sub(r"\D", "", str(value or "").split("@")[0])


def same_number(a: str, b: str) -> bool:
    a, b = digits(a), digits(b)
    if not a or not b:
        return False
    if a == b:
        return True
    return len(a) >= 10 and len(b) >= 10 and a[-10:] == b[-10:]


def normalize_group(g: dict) -> dict:
    """Fill defaults without dropping any existing field."""
    g = dict(g)
    if not g.get("id"):
        if g.get("name"):  # old saved groups: same id every load, so approvals stay valid
            g["id"] = "grp_" + hashlib.sha1(str(g["name"]).encode("utf-8")).hexdigest()[:10]
        else:
            g["id"] = "grp_" + uuid.uuid4().hex[:10]
    g["allow_reply"] = bool(g.get("allow_reply", False))
    g["allow_send"] = bool(g.get("allow_send", False))
    g.setdefault("members", [])
    return g


def load(path: Optional[Path] = None) -> dict:
    p = Path(path or DEFAULT_PATH)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data["groups"] = [normalize_group(g) for g in data.get("groups", []) if isinstance(g, dict)]
    return data


def reply_allowlist(data: dict) -> List[dict]:
    """People (contact members) of groups whose reply permission is ON."""
    out = []
    for g in data.get("groups", []):
        if g.get("allow_reply"):
            out += [m for m in g.get("members", []) if m.get("type", "contact") == "contact"]
    return out


def sender_may_reply(sender: str, path: Optional[Path] = None) -> bool:
    """True if the sender is a contact in a group with reply ON. Never true by default."""
    try:
        members = reply_allowlist(load(path))
    except Exception:
        return False
    return any(same_number(sender, m.get("id", "")) for m in members)


def resolve_group(data: dict, ref: str) -> dict:
    """Find a group by id or by name (case-insensitive). Returns {group} or {error}."""
    ref = (ref or "").strip()
    if not ref:
        return {"error": "no_group_given"}
    groups = data.get("groups", [])
    for g in groups:
        if g.get("id") == ref:
            return {"group": g}
    hits = [g for g in groups if g.get("name", "").strip().lower() == ref.lower()]
    if len(hits) == 1:
        return {"group": hits[0]}
    if len(hits) > 1:
        return {"error": "ambiguous_group", "matches": [g["id"] for g in hits]}
    return {"error": "group_not_found"}


def _digest(group_id: str, targets: List[dict], message: str, media_path: str) -> str:
    body = json.dumps([group_id, [[t["type"], t["id"]] for t in targets], message, media_path or ""],
                      ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _sign(digest: str, exp: int) -> str:
    sig = hmac.new(_SECRET, f"{digest}.{exp}".encode(), hashlib.sha256).hexdigest()[:40]
    return f"{exp}.{sig}"


def make_preview(group: dict, message: str, media_path: str = "", now: Optional[float] = None) -> dict:
    """What would be sent, to whom. Sends nothing. Needs allow_send."""
    if not group.get("allow_send"):
        return {"error": "send_not_allowed", "detail": "Sending to this group is off."}
    message = (message or "").strip()
    if not message:
        return {"error": "empty_message"}
    targets = [{"type": m.get("type", "contact"), "id": m["id"], "name": m.get("name", "")}
               for m in group.get("members", []) if m.get("id")]
    if not targets:
        return {"error": "empty_group"}
    exp = int((now if now is not None else time.time()) + TOKEN_TTL_SECONDS)
    token = _sign(_digest(group["id"], targets, message, media_path), exp)
    return {"group_id": group["id"], "group": group.get("name", ""), "message": message,
            "media_path": media_path or "", "recipients": targets, "recipient_count": len(targets),
            "approval_token": token, "expires_in_seconds": TOKEN_TTL_SECONDS,
            "requires_approval": True}


def check_approval(group: dict, message: str, token: str, media_path: str = "",
                   now: Optional[float] = None) -> Optional[str]:
    """None if the token matches the exact group, members, text and is fresh; else a reason."""
    if not group.get("allow_send"):
        return "send_not_allowed"
    message = (message or "").strip()
    try:
        exp_s, _ = str(token).split(".", 1)
        exp = int(exp_s)
    except Exception:
        return "bad_token"
    if (now if now is not None else time.time()) > exp:
        return "token_expired"
    targets = [{"type": m.get("type", "contact"), "id": m["id"], "name": m.get("name", "")}
               for m in group.get("members", []) if m.get("id")]
    expected = _sign(_digest(group["id"], targets, message, media_path), exp)
    if not hmac.compare_digest(expected, str(token)):
        return "approval_mismatch"
    return None


# ── Per-group persona for webhook replies ───────────────────────────────────
# Only for people who are contacts of a group whose reply switch is ON. The owner
# gets no persona (None), so the owner's own settings are never touched here.
_PERSONA_MAP = {"professional": "professional", "formal": "professional", "friendly": "friendly"}


def persona_for_sender(sender: str, path: Optional[Path] = None) -> Optional[dict]:
    try:
        data = load(path)
    except Exception:
        return None
    for g in data.get("groups", []):
        if not g.get("allow_reply"):
            continue
        for m in g.get("members", []):
            if m.get("type", "contact") == "contact" and same_number(sender, m.get("id", "")):
                p = str(g.get("personality") or "default").strip().lower()
                custom = " ".join(str(g.get("custom_prompt") or "").split())[:600] if p == "custom" else ""
                return {"group_id": g.get("id"), "group_name": g.get("name", ""),
                        "personality": _PERSONA_MAP.get(p),
                        "display_name": " ".join(str(g.get("display_name") or "").split())[:40],
                        "custom_prompt": custom}
    return None


def persona_prompt(persona: Optional[dict], base: str) -> str:
    """Add the group's persona to the base personality prompt. No persona: base unchanged."""
    if not persona:
        return base
    out = base
    if persona.get("custom_prompt"):
        out += " Group instructions: " + persona["custom_prompt"]
    if persona.get("display_name"):
        out += f" In this chat your name is '{persona['display_name']}'."
    out += " You are replying to a contact of the user, not to the user."
    return out


# ── Master "pause replies" switch ────────────────────────────────────────────
# One flag that stops ALL automatic WhatsApp replies (owner included). Group
# permissions keep governing everything else. Off by default. If the file is
# unreadable the switch counts as off (old behavior).
SETTINGS_PATH = BASE_DIR / "data" / "whatsapp_settings.json"


def replies_paused(path: Optional[Path] = None) -> bool:
    try:
        data = json.loads(Path(path or SETTINGS_PATH).read_text(encoding="utf-8"))
        return bool(isinstance(data, dict) and data.get("paused") is True)
    except Exception:
        return False


def set_paused(value: bool, path: Optional[Path] = None) -> bool:
    p = Path(path or SETTINGS_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            data = {}
    except Exception:
        data = {}
    data["paused"] = bool(value)

    # Unique temp name and fsync: two switches flipped at once must not share a
    # file, and an interrupted write must not leave a truncated settings file.
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        tmp = ""
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return data["paused"]
