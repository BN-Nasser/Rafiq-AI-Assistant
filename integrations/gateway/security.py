"""
security.py — Security layer for Rafiq Gateway.
Implements DM pairing, rate limiting, and sender authorization.
Inspired by OpenClaw's DM security model.
"""
import os
import json
import time
import uuid
import logging
from pathlib import Path
from typing import Dict, Optional, Set
from collections import defaultdict

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class RateLimiter:
    """Simple in-memory rate limiter per sender."""

    def __init__(self, max_requests: int = 30, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window = window_seconds
        self._requests: Dict[str, list] = defaultdict(list)

    def is_allowed(self, sender_id: str) -> bool:
        now = time.time()
        cutoff = now - self.window
        self._requests[sender_id] = [
            t for t in self._requests[sender_id] if t > cutoff
        ]
        if len(self._requests[sender_id]) >= self.max_requests:
            return False
        self._requests[sender_id].append(now)
        return True

    def remaining(self, sender_id: str) -> int:
        now = time.time()
        cutoff = now - self.window
        active = [t for t in self._requests.get(sender_id, []) if t > cutoff]
        return max(0, self.max_requests - len(active))


class DMPairing:
    """
    DM Pairing system — unknown senders receive a pairing code.
    The owner must approve the code before the bot processes their messages.
    """

    def __init__(self, store_path: Optional[Path] = None):
        self._store_path = store_path or (BASE_DIR / "data" / "dm_pairing.json")
        self._approved: Dict[str, Set[str]] = {}  # channel -> set of approved sender_ids
        self._pending: Dict[str, Dict[str, str]] = {}  # "channel:sender" -> pairing code
        self._load()

    def _load(self):
        if self._store_path.exists():
            try:
                data = json.loads(self._store_path.read_text(encoding="utf-8"))
                self._approved = {k: set(v) for k, v in data.get("approved", {}).items()}
            except Exception as e:
                logger.warning(f"[DMPairing] Failed to load store: {e}")

    def _save(self):
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
            data = {"approved": {k: list(v) for k, v in self._approved.items()}}
            self._store_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error(f"[DMPairing] Failed to save store: {e}")

    def is_approved(self, channel: str, sender_id: str) -> bool:
        return sender_id in self._approved.get(channel, set())

    def generate_code(self, channel: str, sender_id: str) -> str:
        """Generate a 6-digit pairing code for an unknown sender."""
        key = f"{channel}:{sender_id}"
        if key in self._pending:
            return self._pending[key]
        code = str(uuid.uuid4().int)[:6]
        self._pending[key] = code
        logger.info(f"[DMPairing] Generated code {code} for {key}")
        return code

    def approve_code(self, channel: str, code: str) -> Optional[str]:
        """Approve a pairing code. Returns the sender_id if successful."""
        for key, stored_code in list(self._pending.items()):
            if stored_code == code and key.startswith(f"{channel}:"):
                sender_id = key.split(":", 1)[1]
                if channel not in self._approved:
                    self._approved[channel] = set()
                self._approved[channel].add(sender_id)
                del self._pending[key]
                self._save()
                logger.info(f"[DMPairing] Approved sender {sender_id} on {channel}")
                return sender_id
        return None

    def revoke(self, channel: str, sender_id: str) -> bool:
        if channel in self._approved:
            self._approved[channel].discard(sender_id)
            self._save()
            return True
        return False


class SecurityGuard:
    """
    Central security layer — combines authorization, rate limiting, and DM pairing.
    """

    def __init__(self, config: dict):
        self.dm_policy = config.get("security", {}).get("dm_policy", "owner_only")
        self.rate_limiter = RateLimiter(
            max_requests=config.get("security", {}).get("rate_limit", 30),
            window_seconds=config.get("security", {}).get("rate_window", 60),
        )
        self.dm_pairing = DMPairing()
        self._owner_ids = self._load_owner_ids(config)

    def _load_owner_ids(self, config: dict) -> Dict[str, list]:
        """Load owner IDs from config and environment."""
        owners = {}
        channels = config.get("channels", {})

        tg_allowed = os.getenv("TELEGRAM_ALLOWED_USERS", "")
        if tg_allowed:
            owners["telegram"] = [u.strip() for u in tg_allowed.split(",") if u.strip()]

        # The owner's own number comes from the env var the webhook path already uses.
        # (whatsapp_whitelist.json holds groups, not an "allowed" list, so reading
        # that key always produced an empty owner set.)
        wa_owner = os.getenv("WHATSAPP_OWNER_NUMBER", "").strip()
        if wa_owner:
            owners["whatsapp"] = [wa_owner]

        wa_whitelist_path = BASE_DIR / "data" / "whatsapp_whitelist.json"
        if wa_whitelist_path.exists():
            try:
                data = json.loads(wa_whitelist_path.read_text(encoding="utf-8"))
                legacy = data.get("allowed") or []
                if legacy:
                    owners["whatsapp"] = list(owners.get("whatsapp", [])) + [
                        a for a in legacy if a not in owners.get("whatsapp", [])
                    ]
            except Exception:
                pass

        discord_owner = os.getenv("DISCORD_OWNER_ID", "")
        if discord_owner:
            owners["discord"] = [discord_owner]

        return owners

    def _is_owner(self, channel: str, sender_id: str) -> bool:
        """Owner check that also matches a phone number with a WhatsApp suffix."""
        for owner in self._owner_ids.get(channel, []):
            if owner == sender_id:
                return True
            if channel == "whatsapp":
                try:
                    from utils.contact_groups import same_number
                    if same_number(owner, sender_id):
                        return True
                except Exception:
                    pass
        return False

    def check_access(self, channel: str, sender_id: str) -> tuple:
        """
        Check if a sender has access. Returns (allowed: bool, reason: str).
        If DM pairing is needed, returns (False, "pairing:<code>").
        """
        if not self.rate_limiter.is_allowed(sender_id):
            return False, "rate_limited"

        if self.dm_policy == "open":
            return True, "open_policy"

        channel_owners = self._owner_ids.get(channel, [])
        if self._is_owner(channel, sender_id):
            return True, "owner"

        # Fail closed: a channel with no configured owner IDs must NOT silently
        # become open to everyone. Apply the DM policy to every sender instead.
        if not channel_owners:
            logger.warning(
                f"[Security] No owner IDs configured for channel '{channel}'; "
                f"applying dm_policy '{self.dm_policy}' to all senders"
            )

        if self.dm_policy == "pairing":
            if self.dm_pairing.is_approved(channel, sender_id):
                return True, "paired"
            code = self.dm_pairing.generate_code(channel, sender_id)
            return False, f"pairing:{code}"

        return False, "unauthorized"
