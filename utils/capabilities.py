import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

def get_system_capabilities():
    """
    Returns a dictionary of active integrations and system capabilities.
    This is used by the router and agents to know what tools are available.
    """
    caps = {
        "gmail": bool(os.environ.get("GMAIL_USER") or os.path.exists("data/gmail_token.json")),
        "calendar": False,
        "notion": bool(os.environ.get("NOTION_API_KEY") and os.environ.get("NOTION_DATABASE_ID")),
        "telegram": bool(os.environ.get("TELEGRAM_BOT_TOKEN")),
        "whatsapp": os.path.exists("external/whatsapp_session.json"),
        "github": bool(os.environ.get("GITHUB_TOKEN")),
    }

    # Deep check for Calendar scope in token
    token_path = Path("data/gmail_token.json")
    if token_path.exists():
        try:
            import json
            with open(token_path, encoding="utf-8") as f:
                token_data = json.load(f)
                scopes = token_data.get("scopes", [])
                caps["calendar"] = any("calendar" in s for s in scopes)
        except Exception as e:
            logger.error(f"Error checking calendar scope: {e}")

    return caps

def is_capable(feature: str) -> bool:
    """Check if a specific feature is enabled and configured."""
    return get_system_capabilities().get(feature, False)
