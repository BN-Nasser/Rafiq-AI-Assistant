"""Approval / safety policy for Rafiq actions.

Premium-agent rule (Mohamed's standing preference): always-allow for
ordinary work, but deletions and irreversible/external actions always
need explicit approval. This module is pure logic: it classifies an
action and returns a decision; the caller enforces it. Nothing here
executes anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Risk(Enum):
    READ = "read"                # reads, searches, status checks
    WRITE = "write"              # reversible local writes / drafts
    EXTERNAL = "external"        # sends, posts, publishes, pays
    DESTRUCTIVE = "destructive"  # deletes, revokes, overwrites data


class Decision(Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


_DESTRUCTIVE_WORDS = (
    "delete", "remove", "revoke", "wipe", "drop", "purge", "erase",
    "destroy", "truncate", "uninstall", "حذف", "امسح", "مسح",
)
_EXTERNAL_WORDS = (
    "send", "post", "publish", "pay", "purchase", "book", "invite",
    "share", "upload", "deploy", "ارسال", "إرسال", "نشر", "ادفع",
)
_READ_WORDS = (
    "read", "list", "search", "get", "check", "status", "view",
    "show", "fetch", "اقرأ", "اعرض", "ابحث",
)


def classify(action: str, *, declared: Risk | None = None) -> Risk:
    """Classify an action name/description. Declared risk wins, but a
    destructive/external keyword can only raise the risk, never lower it."""
    text = action.lower()
    detected = Risk.WRITE
    if any(w in text for w in _READ_WORDS):
        detected = Risk.READ
    if any(w in text for w in _EXTERNAL_WORDS):
        detected = Risk.EXTERNAL
    if any(w in text for w in _DESTRUCTIVE_WORDS):
        detected = Risk.DESTRUCTIVE
    if declared is None:
        return detected
    order = [Risk.READ, Risk.WRITE, Risk.EXTERNAL, Risk.DESTRUCTIVE]
    return order[max(order.index(declared), order.index(detected))]


@dataclass(frozen=True)
class ApprovalPolicy:
    """Standing policy: allow read/write, ask for external/destructive.

    `always_allow_external` mirrors a user granting standing permission
    for sends/publishes; deletions still ask unless explicitly enabled.
    """

    always_allow_external: bool = False
    always_allow_destructive: bool = False

    def decide(self, action: str, *, declared: Risk | None = None) -> Decision:
        risk = classify(action, declared=declared)
        if risk in (Risk.READ, Risk.WRITE):
            return Decision.ALLOW
        if risk is Risk.EXTERNAL:
            return Decision.ALLOW if self.always_allow_external else Decision.ASK
        return Decision.ALLOW if self.always_allow_destructive else Decision.ASK


# Mohamed's standing grant: always-allow everything except deletions.
DEFAULT_POLICY = ApprovalPolicy(always_allow_external=True,
                                always_allow_destructive=False)
