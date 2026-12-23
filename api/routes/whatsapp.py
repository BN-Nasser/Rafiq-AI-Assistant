"""
WhatsApp Whitelist Groups Management API
Manages custom broadcast groups containing WA contacts and WA groups.
Rafiq uses these to send messages to multiple targets at once.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import json
import logging
import os
import shutil
import tempfile
from datetime import datetime
import httpx
from utils import contact_groups as cg
from utils import contact_directory as cdir

logger = logging.getLogger("Rafiq.WhatsAppAPI")

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])

WHITELIST_FILE = os.path.join(os.path.dirname(__file__), "..", "..", "data", "whatsapp_whitelist.json")
WA_BRIDGE_URL = "http://localhost:3001"

# Shown when the bridge does not answer. The exception text can carry the
# bridge's own reply or a number from the request, and these payloads are shown
# in the WhatsApp manager page.
BRIDGE_DOWN = "The WhatsApp bridge did not answer. Check that it is running."


def _bridge_failure(shape: dict, label: str, exc: Exception) -> dict:
    """Payload for a failed bridge call: a fixed sentence, the type in the log."""
    logger.error(
        "%s: bridge call failed (error category: %s)", label, type(exc).__name__
    )
    return {**shape, "error": BRIDGE_DOWN}



def _ensure_data_dir():
    data_dir = os.path.dirname(WHITELIST_FILE)
    os.makedirs(data_dir, exist_ok=True)


def _load_whitelist() -> dict:
    """The user's broadcast groups, with their permissions.

    A file that cannot be read as groups is the user's data, not garbage: it is
    kept beside the file as .corrupt-<timestamp> before anything new is written,
    and the reply says a copy was set aside. A file that cannot be read at all
    stops the request instead of starting from an empty list, so a permissions
    file that was never seen is never overwritten.
    """
    _ensure_data_dir()
    if not os.path.exists(WHITELIST_FILE):
        return {"groups": []}

    try:
        with open(WHITELIST_FILE, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError as e:
        logger.error(
            "whatsapp groups could not be read (error category: %s)", type(e).__name__
        )
        raise HTTPException(
            status_code=503,
            detail="The WhatsApp group settings could not be read, so nothing was changed.",
        )

    problem = ""
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
        problem = "not valid JSON"
    else:
        if not isinstance(data, dict):
            problem = "not a groups object"

    if problem:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = f"{WHITELIST_FILE}.corrupt-{stamp}"
        try:
            shutil.copy2(WHITELIST_FILE, backup)
        except OSError as e:
            logger.error(
                "whatsapp groups file is %s and could not be kept aside (error category: %s)",
                problem, type(e).__name__,
            )
            raise HTTPException(
                status_code=503,
                detail="The WhatsApp group settings could not be read, so nothing was changed.",
            )
        logger.error(
            "whatsapp groups file is %s; kept a copy and started from no groups", problem
        )
        return {"groups": [], "recovered": True}

    # old files: add stable ids and permission flags (both OFF), keep every other field
    data["groups"] = [cg.normalize_group(g) for g in data.get("groups", [])]
    return data


def _save_whitelist(data: dict):
    """Write the whitelist atomically.

    The file holds the user's broadcast groups together with their send and
    reply permissions, and every whitelist endpoint reads it. Writing in place
    meant an interrupted write left half a JSON file, and from then on every
    one of those endpoints failed until someone fixed the file by hand. Write
    a sibling temp file and replace it in one step instead.
    """
    _ensure_data_dir()
    path = os.path.abspath(WHITELIST_FILE)
    # mkstemp creates the file owner-only on POSIX, so the permissions do not
    # depend on a later chmod that some filesystems refuse.
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        try:
            # Contact numbers live in this file; keep it private to the user.
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        tmp = ""
    except Exception:
        if tmp and os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
        raise


# ── Models ──────────────────────────────────────────────

class WhitelistMember(BaseModel):
    id: str          # e.g. "201234567890@c.us" or "120363...@g.us"
    name: str
    type: str        # "contact" or "wa_group"

class WhitelistGroup(BaseModel):
    name: str
    members: List[WhitelistMember] = []
    auto_reply: bool = True
    display_name: str = "رفيق"
    personality: str = "default"
    custom_prompt: str = ""
    allow_reply: bool = False   # people in this group may get replies (OFF by default)
    allow_send: bool = False    # Rafiq may prepare a message to this group (OFF by default)

class UpdateGroupRequest(BaseModel):
    name: Optional[str] = None
    members: Optional[List[WhitelistMember]] = None
    auto_reply: Optional[bool] = None
    allow_reply: Optional[bool] = None
    allow_send: Optional[bool] = None
    display_name: Optional[str] = None
    personality: Optional[str] = None
    custom_prompt: Optional[str] = None

class BulkSendRequest(BaseModel):
    group_id: int    # index of the whitelist group
    message: str
    media_path: Optional[str] = None
    approval_token: Optional[str] = None   # from /groups/send-preview


class ContactSyncRequest(BaseModel):
    source: str = "bridge"            # "bridge" (WhatsApp contacts) or "vcf" (pasted/uploaded .vcf text)
    vcf: Optional[str] = None
    default_country_code: str = ""    # e.g. "20": turns local numbers starting with 0 into full numbers
    numbers: Optional[List[str]] = None   # import only these (default: every new contact)


async def _source_contacts(req: "ContactSyncRequest") -> list:
    if req.source == "vcf":
        if not (req.vcf or "").strip():
            raise HTTPException(status_code=400, detail="empty_vcf")
        return cdir.parse_vcf(req.vcf, req.default_country_code)
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/contacts")
    except Exception:
        raise HTTPException(status_code=502, detail="bridge_unreachable")
    if resp.status_code != 200:
        # An empty list here would read as "the user has no contacts".
        raise HTTPException(status_code=502, detail=f"bridge_http_{resp.status_code}")
    try:
        contacts = resp.json().get("contacts")
    except ValueError:
        raise HTTPException(status_code=502, detail="bridge_bad_json")
    if not isinstance(contacts, list):
        raise HTTPException(status_code=502, detail="bridge_bad_contacts")
    return contacts


class GroupSendPreviewRequest(BaseModel):
    group: str       # group id or name
    message: str
    media_path: Optional[str] = None


class GroupSendRequest(GroupSendPreviewRequest):
    approval_token: str


# ── Endpoints ───────────────────────────────────────────

@router.get("/contacts")
async def get_wa_contacts():
    """Fetch saved contacts from the WhatsApp bridge."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/contacts")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"contacts": []}, "contacts", e)


@router.get("/wa-groups")
async def get_wa_groups():
    """Fetch WhatsApp group chats from the bridge."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/groups")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"groups": []}, "groups", e)


@router.get("/check-number/{phone}")
async def check_number(phone: str):
    """Check if a phone number is registered on WhatsApp."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/check-number/{phone}")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"exists": False}, "check-number", e)


@router.post("/sync-contacts")
async def sync_contacts():
    """Trigger a manual sync of contacts & groups to local cache."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{WA_BRIDGE_URL}/sync-contacts")
            return resp.json()
    except Exception as e:
        return _bridge_failure({}, "sync-contacts", e)


@router.get("/contacts-cache")
async def get_contacts_cache():
    """Read locally cached contacts & groups (no live WA connection needed)."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/contacts-cache")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"contacts": [], "groups": []}, "contacts-cache", e)


@router.get("/profile-picture/{contact_id:path}")
async def get_profile_picture(contact_id: str):
    """Get a contact's profile picture URL."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/profile-picture/{contact_id}")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"url": None}, "profile-picture", e)


async def _bridge_post(path: str, payload: dict, timeout: float = 30.0):
    """POST to the WhatsApp bridge, surfacing a clean 502 when it is down."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(f"{WA_BRIDGE_URL}{path}", json=payload)
            return resp.json()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"bridge_unreachable: {e.__class__.__name__}")


async def _bridge_get(path: str, timeout: float = 15.0):
    """GET from the WhatsApp bridge, surfacing a clean 502 when it is down."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}{path}")
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"bridge_unreachable: {e.__class__.__name__}")


@router.post("/send-voice")
async def send_voice_note(payload: dict):
    """Send a voice note (PTT) to a contact."""
    return await _bridge_post("/send-voice", payload)


@router.post("/send-location")
async def send_location(payload: dict):
    """Send a GPS location to a contact."""
    return await _bridge_post("/send-location", payload, timeout=15.0)


@router.post("/send-contact")
async def send_contact_vcard(payload: dict):
    """Send a contact card (vCard) to a chat."""
    return await _bridge_post("/send-contact", payload, timeout=15.0)


@router.post("/send-sticker")
async def send_sticker(payload: dict):
    """Send a sticker image to a chat."""
    return await _bridge_post("/send-sticker", payload)


@router.get("/message-status/{message_id}")
async def get_message_status(message_id: str):
    """Check message delivery/read status (ACK)."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{WA_BRIDGE_URL}/message-status/{message_id}")
            return resp.json()
    except Exception as e:
        return _bridge_failure({"found": False}, "message-status", e)



@router.get("/whitelist")
async def get_whitelist_groups():
    """Return all whitelist broadcast groups."""
    data = _load_whitelist()
    return {"groups": data.get("groups", [])}


@router.post("/whitelist")
async def create_whitelist_group(group: WhitelistGroup):
    """Create a new whitelist broadcast group."""
    data = _load_whitelist()
    new_group = {
        "name": group.name,
        "members": [m.dict() for m in group.members],
        "id": cg.normalize_group({})["id"],
        "auto_reply": group.auto_reply,
        "allow_reply": group.allow_reply,
        "allow_send": group.allow_send,
        "display_name": group.display_name,
        "personality": group.personality,
        "custom_prompt": group.custom_prompt
    }
    data["groups"].append(new_group)
    _save_whitelist(data)
    return {"status": "success", "index": len(data["groups"]) - 1, "group": new_group}


@router.put("/whitelist/{group_id}")
async def update_whitelist_group(group_id: int, update: UpdateGroupRequest):
    """Update name or members of an existing whitelist group."""
    data = _load_whitelist()
    groups = data.get("groups", [])
    if group_id < 0 or group_id >= len(groups):
        raise HTTPException(status_code=404, detail="Group not found")
    
    if update.name is not None:
        groups[group_id]["name"] = update.name
    if update.members is not None:
        groups[group_id]["members"] = [m.dict() for m in update.members]
    if update.auto_reply is not None:
        groups[group_id]["auto_reply"] = update.auto_reply
    if update.allow_reply is not None:
        groups[group_id]["allow_reply"] = update.allow_reply
    if update.allow_send is not None:
        groups[group_id]["allow_send"] = update.allow_send
    if update.display_name is not None:
        groups[group_id]["display_name"] = update.display_name
    if update.personality is not None:
        groups[group_id]["personality"] = update.personality
    if update.custom_prompt is not None:
        groups[group_id]["custom_prompt"] = update.custom_prompt
    
    _save_whitelist(data)
    return {"status": "success", "group": groups[group_id]}


@router.delete("/whitelist/{group_id}")
async def delete_whitelist_group(group_id: int):
    """Delete a whitelist broadcast group."""
    data = _load_whitelist()
    groups = data.get("groups", [])
    if group_id < 0 or group_id >= len(groups):
        raise HTTPException(status_code=404, detail="Group not found")
    
    removed = groups.pop(group_id)
    _save_whitelist(data)
    return {"status": "success", "removed": removed}


@router.post("/whitelist/{group_id}/send")
async def send_to_whitelist_group(group_id: int, req: BulkSendRequest):
    """Send a message to all members of a whitelist group."""
    data = _load_whitelist()
    groups = data.get("groups", [])
    if group_id < 0 or group_id >= len(groups):
        raise HTTPException(status_code=404, detail="Group not found")
    
    group = groups[group_id]
    problem = cg.check_approval(group, req.message, req.approval_token or "", req.media_path or "")
    if problem:
        raise HTTPException(status_code=403, detail=problem)
    targets = [{"type": m["type"], "id": m["id"]} for m in group["members"]]
    
    payload = {"targets": targets, "body": req.message}
    if req.media_path:
        payload["media_path"] = req.media_path
    return await _bridge_post("/send-bulk", payload, timeout=60.0)


class WaSettings(BaseModel):
    paused: bool


@router.get("/settings")
async def get_settings():
    """Master switch state. paused=true means Rafiq sends no automatic WhatsApp replies."""
    return {"paused": cg.replies_paused()}


@router.put("/settings")
async def put_settings(body: WaSettings):
    return {"paused": cg.set_paused(body.paused)}


@router.get("/groups/resolve")
async def resolve_group(name: str):
    """Who is in group X? (read only, sends nothing)"""
    found = cg.resolve_group(_load_whitelist(), name)
    if "group" not in found:
        raise HTTPException(status_code=404, detail=found["error"])
    g = found["group"]
    return {"id": g["id"], "name": g.get("name", ""), "allow_reply": g["allow_reply"],
            "allow_send": g["allow_send"], "members": g.get("members", [])}


@router.post("/groups/send-preview")
async def group_send_preview(req: GroupSendPreviewRequest):
    """Show the exact text and recipients. Sends nothing. Returns a one-time approval token."""
    found = cg.resolve_group(_load_whitelist(), req.group)
    if "group" not in found:
        raise HTTPException(status_code=404, detail=found["error"])
    prev = cg.make_preview(found["group"], req.message, req.media_path or "")
    if "error" in prev:
        raise HTTPException(status_code=403, detail=prev["error"])
    return prev


@router.post("/groups/send")
async def group_send(req: GroupSendRequest):
    """Send to a group. Only works with the token from /groups/send-preview for this exact text."""
    found = cg.resolve_group(_load_whitelist(), req.group)
    if "group" not in found:
        raise HTTPException(status_code=404, detail=found["error"])
    g = found["group"]
    problem = cg.check_approval(g, req.message, req.approval_token, req.media_path or "")
    if problem:
        raise HTTPException(status_code=403, detail=problem)
    targets = [{"type": m.get("type", "contact"), "id": m["id"]} for m in g.get("members", []) if m.get("id")]
    payload = {"targets": targets, "body": req.message.strip()}
    if req.media_path:
        payload["media_path"] = req.media_path
    return await _bridge_post("/send-bulk", payload, timeout=60.0)


@router.get("/groups/send-status/{batch_id}")
async def group_send_status(batch_id: str):
    """Real outcome of a bulk group send: how many went out, how many failed and why."""
    return await _bridge_get(f"/batch/{batch_id}")


@router.get("/directory")
async def contacts_directory(q: str = ""):
    """Saved contacts with live search by name or number. Each contact lists its group names."""
    saved = cdir.load()["contacts"]
    groups = _load_whitelist().get("groups", [])
    found = cdir.search(saved, q, groups)
    return {"contacts": found, "shown": len(found), "total": len(saved)}


@router.post("/directory/sync-preview")
async def contacts_sync_preview(req: ContactSyncRequest):
    """Compare the source with saved contacts. Changes nothing."""
    source = await _source_contacts(req)
    diff = cdir.diff_contacts(cdir.load()["contacts"], source, "vcf" if req.source == "vcf" else "whatsapp")
    return {**diff, "source": req.source, "source_count": len(source)}


@router.post("/directory/sync-apply")
async def contacts_sync_apply(req: ContactSyncRequest):
    """Import only the contacts that are not saved yet. Saved contacts and group members stay as they are."""
    source = await _source_contacts(req)
    data = cdir.load()
    diff = cdir.diff_contacts(data["contacts"], source, "vcf" if req.source == "vcf" else "whatsapp")
    new = diff["new"]
    if req.numbers is not None:
        keep = [cg.digits(n) for n in req.numbers]
        new = [c for c in new if any(cg.same_number(c["number"], k) for k in keep)]
    merged = cdir.merge_new(data, new)
    if merged["added_count"]:
        cdir.save(merged["data"])
    return {"added_count": merged["added_count"], "added": merged["added"],
            "total": len(merged["data"]["contacts"])}


@router.get("/summary")
async def get_whatsapp_summary():
    """
    Summary for Rafiq's context: contacts, WA groups, and whitelist groups.
    Rafiq uses this to understand who the user can message.
    """
    whitelist = _load_whitelist()
    
    contacts = []
    wa_groups = []
    # A count of zero must not be mistaken for "the bridge could not be read":
    # say which it was.
    bridge_errors = []
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            c_resp = await client.get(f"{WA_BRIDGE_URL}/contacts")
        if c_resp.status_code != 200:
            bridge_errors.append(f"contacts: bridge_http_{c_resp.status_code}")
        else:
            contacts = c_resp.json().get("contacts", [])
    except Exception as e:
        bridge_errors.append(f"contacts: {type(e).__name__}")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            g_resp = await client.get(f"{WA_BRIDGE_URL}/groups")
        if g_resp.status_code != 200:
            bridge_errors.append(f"groups: bridge_http_{g_resp.status_code}")
        else:
            wa_groups = g_resp.json().get("groups", [])
    except Exception as e:
        bridge_errors.append(f"groups: {type(e).__name__}")

    return {
        "bridge": "unreachable" if bridge_errors else "ok",
        "bridge_errors": bridge_errors,
        "contacts_count": len(contacts),
        "wa_groups_count": len(wa_groups),
        "whitelist_groups": [
            {
                "name": g["name"],
                "member_count": len(g["members"]),
                "members_preview": [m["name"] for m in g["members"][:5]],
                "auto_reply": g.get("auto_reply", True),
                "allow_reply": g.get("allow_reply", False),
                "allow_send": g.get("allow_send", False),
                "display_name": g.get("display_name", "رفيق"),
                "personality": g.get("personality", "default"),
                "has_custom_prompt": bool(g.get("custom_prompt", ""))
            }
            for g in whitelist.get("groups", [])
        ]
    }
