from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

from config.settings import BASE_DIR


SETTINGS_PATH = os.path.join(BASE_DIR, "../data", "email_settings.json")


@dataclass
class EmailSettings:
    signature: str = ""
    default_from_name: str = ""
    reply_style: str = "professional"
    auto_mark_read: bool = True
    pinned_labels: list[str] = field(default_factory=list)


class SettingsStore:
    def load(self) -> EmailSettings:
        if not os.path.exists(SETTINGS_PATH):
            return EmailSettings()
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            return EmailSettings(
                signature=str(raw.get("signature") or ""),
                default_from_name=str(raw.get("default_from_name") or ""),
                reply_style=str(raw.get("reply_style") or "professional"),
                auto_mark_read=bool(raw.get("auto_mark_read", True)),
                pinned_labels=list(raw.get("pinned_labels") or []),
            )
        except Exception:
            return EmailSettings()

    def save(self, payload: dict[str, Any]) -> EmailSettings:
        settings = EmailSettings(
            signature=str(payload.get("signature") or ""),
            default_from_name=str(payload.get("default_from_name") or ""),
            reply_style=str(payload.get("reply_style") or "professional"),
            auto_mark_read=bool(payload.get("auto_mark_read", True)),
            pinned_labels=list(payload.get("pinned_labels") or []),
        )
        os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
        with open(SETTINGS_PATH, "w", encoding="utf-8") as fh:
            json.dump(settings.__dict__, fh, ensure_ascii=False, indent=2)
        return settings
