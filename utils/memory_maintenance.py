"""Purge / Compact for the memory layers. Pure logic, no chromadb import.

Purge   = remove OLD or UNIMPORTANT memories:
          - past the layer's time limit (metadata "date" before the cutoff, same rule
            as the automatic cleanup), or
          - importance of 1 or lower (only when the memory carries an importance).
Compact = merge SIMILAR memories inside one layer: same text, or very close wording
          (word overlap 85% or more). One is kept (highest importance, then newest).

Nothing is deleted here. plan_* only reads. A signed token ties the preview to the
exact list of ids, so run only deletes what the user saw.
"""
import hashlib
import hmac
import os
import re
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

TOKEN_TTL_SECONDS = 600
SIMILARITY = 0.85
LOW_IMPORTANCE = 1
_SECRET = os.urandom(32)  # per-process; tokens die on restart


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", str(text or "").lower())).strip()


def _tokens(text: str) -> frozenset:
    return frozenset(_norm(text).split())


def _imp(meta: dict) -> Optional[float]:
    try:
        v = (meta or {}).get("importance")
        return None if v is None else float(v)
    except Exception:
        return None


def _date(meta: dict) -> str:
    return str((meta or {}).get("date") or (meta or {}).get("timestamp") or "")[:10]


def plan_purge(layers: Dict[str, List[dict]], ttl_days: Dict[str, Optional[int]],
               now: Optional[datetime] = None) -> Dict[str, List[dict]]:
    now = now or datetime.utcnow()
    out: Dict[str, List[dict]] = {}
    for key, items in layers.items():
        days = ttl_days.get(key)
        cutoff = (now - timedelta(days=days)).strftime("%Y-%m-%d") if days else None
        hits = []
        for it in items:
            meta = it.get("meta") or {}
            d = _date(meta)
            if cutoff and d and d < cutoff:
                hits.append({**it, "reason": f"older than {days} day" + ("s" if days != 1 else "")})
                continue
            imp = _imp(meta)
            if imp is not None and imp <= LOW_IMPORTANCE:
                hits.append({**it, "reason": "low importance"})
        out[key] = hits
    return out


def plan_compact(layers: Dict[str, List[dict]]) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    for key, items in layers.items():
        # best first: highest importance, then newest
        ranked = sorted(items, key=lambda it: _date(it.get("meta")), reverse=True)
        ranked = sorted(ranked, key=lambda it: -(_imp(it.get("meta")) or 0))
        kept: List[dict] = []
        hits = []
        for it in ranked:
            text = it.get("text") or ""
            if not _norm(text):
                continue
            tk = _tokens(text)
            twin = None
            for k in kept:
                kt = _tokens(k.get("text"))
                if _norm(k.get("text")) == _norm(text):
                    twin = k
                    break
                u = len(tk | kt)
                if u and len(tk & kt) / u >= SIMILARITY:
                    twin = k
                    break
            if twin is None:
                kept.append(it)
            else:
                hits.append({**it, "reason": "same as: " + str(twin.get("text") or "")[:60]})
        out[key] = hits
    return out


def plan(action: str, layers, ttl_days, now=None):
    if action == "purge":
        return plan_purge(layers, ttl_days, now)
    if action == "compact":
        return plan_compact(layers)
    raise ValueError("bad_action")


def digest(action: str, hits: Dict[str, List[dict]]) -> str:
    body = action + "|" + "|".join(f"{k}:{','.join(sorted(str(i['id']) for i in v))}"
                                   for k, v in sorted(hits.items()))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def sign(dig: str, exp: int) -> str:
    sig = hmac.new(_SECRET, f"{dig}.{exp}".encode(), hashlib.sha256).hexdigest()[:40]
    return f"{exp}.{sig}"


def make_preview(action: str, hits: Dict[str, List[dict]], totals: Dict[str, int],
                 now: Optional[float] = None) -> dict:
    n = sum(len(v) for v in hits.values())
    exp = int((now if now is not None else time.time()) + TOKEN_TTL_SECONDS)
    samples = []
    for key, v in hits.items():
        for it in v[:3]:
            samples.append({"layer": key, "text": str(it.get("text") or "")[:140], "reason": it.get("reason", "")})
    return {
        "action": action, "total": n,
        "per_layer": {k: len(v) for k, v in hits.items()},
        "stays": {k: max(0, int(totals.get(k, 0)) - len(hits.get(k, []))) for k in totals},
        "samples": samples[:6],
        "token": sign(digest(action, hits), exp) if n else "",
        "expires_in_seconds": TOKEN_TTL_SECONDS,
    }


def check_token(action: str, hits: Dict[str, List[dict]], token: str,
                now: Optional[float] = None) -> Optional[str]:
    try:
        exp = int(str(token).split(".", 1)[0])
    except Exception:
        return "bad_token"
    if (now if now is not None else time.time()) > exp:
        return "token_expired"
    if not hmac.compare_digest(sign(digest(action, hits), exp), str(token)):
        return "memory_changed"
    return None
