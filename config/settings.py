"""
Rafiq AI Assistant — Central Configuration
==========================================
To switch models, change MODEL_PROVIDER to:
  "qwen"   → local Qwen2.5 via Ollama
  "phi3"   → local Phi3 via Ollama  
  "grok"   → Groq cloud API
  "gemini" → Google Gemini API
"""

from dotenv import load_dotenv
from openai import OpenAI
from groq import Groq
import os

# ============================================
#  Default provider (can be overridden at runtime)
MODEL_PROVIDER = "qwen"
# ============================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

ENV_FILES = {
    "qwen"  : "envs/qwen.env",
    "phi3"  : "envs/phi3.env",
    "grok"  : "envs/grok.env",
    "gemini": "envs/gemini.env",
    "granite4": "envs/granite4.env",
    "qwen_coder": "envs/qwen_coder.env",
}



API_KEY = ""
BASE_URL = ""
MODEL_NAME = ""
CLIENT_TYPE = ""


def _load_provider_env(provider: str) -> None:
    global MODEL_PROVIDER, API_KEY, BASE_URL, MODEL_NAME, CLIENT_TYPE

    if provider not in ENV_FILES:
        raise ValueError(
            f"Unknown MODEL_PROVIDER: '{provider}'. "
            f"Choose from: {list(ENV_FILES.keys())}"
        )

    env_path = os.path.join(BASE_DIR, ENV_FILES[provider])
    load_dotenv(dotenv_path=env_path, override=True)
    
    # Load shared services env
    services_env = os.path.join(BASE_DIR, "envs/services.env")
    if os.path.exists(services_env):
        load_dotenv(dotenv_path=services_env, override=True)


    MODEL_PROVIDER = provider
    API_KEY = os.getenv("OPENAI_API_KEY", "")
    BASE_URL = os.getenv("BASE_URL", "")
    MODEL_NAME = os.getenv("MODEL_NAME", "")
    CLIENT_TYPE = os.getenv("CLIENT_TYPE", "")


def set_model_provider(provider: str) -> dict:
    """Switch active model provider during runtime."""
    _load_provider_env(provider)
    return {
        "provider": MODEL_PROVIDER,
        "model": MODEL_NAME,
        "base_url": BASE_URL,
        "client_type": CLIENT_TYPE,
    }


def get_model_providers() -> list:
    return list(ENV_FILES.keys())


_load_provider_env(MODEL_PROVIDER)


def get_client():
    """
    Returns the correct AI client based on MODEL_PROVIDER.
    All agents must call this — never instantiate client directly.
    """
    if CLIENT_TYPE == "api" and MODEL_PROVIDER == "grok":
        return Groq(api_key=API_KEY)
    return OpenAI(
        api_key=API_KEY or "local-key",
        base_url=BASE_URL
    )

# Project paths
CHROMA_DB_PATH    = os.path.join(BASE_DIR, "../data/chroma_db")
UPLOAD_PATH       = os.path.join(BASE_DIR, "../data/uploads")
REPORTS_PATH      = os.path.join(BASE_DIR, "../data/reports")
CHATS_PATH        = os.path.join(BASE_DIR, "../data/chats")
SCOUT_PATH        = os.path.join(BASE_DIR, "../data/scout")
TAVILY_API_KEY    = os.getenv("TAVILY_API_KEY", "")
GMAIL_CREDENTIALS = os.path.join(BASE_DIR, "../data/gmail_credentials.json")

# OCR settings
PARALLEL_DEVICES = False


