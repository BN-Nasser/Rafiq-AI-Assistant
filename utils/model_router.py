import json
import os
from typing import Dict, Any
from pathlib import Path


import time
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)
import logging

logger = logging.getLogger("Rafiq.ModelRouter")

class SafeLLMWrapper:
  """Wrap an LLM instance and strip provider-incompatible kwargs before calling.

  Includes automatic retry logic for rate limits and temporary failures.
  """
  def __init__(self, llm, provider: str | None = None):
    self.llm = llm
    self.provider = provider

  def _sanitize_kwargs(self, kwargs: dict) -> dict:
    if not kwargs:
      return {}
    forbidden = {"logprobs", "logit_bias"}
    return {k: v for k, v in kwargs.items() if k not in forbidden}

  def _is_rate_limit_error(self, exception):
    """Detect if the exception is a rate limit or resource exhausted error."""
    err_str = str(exception).lower()
    return "429" in err_str or "resource_exhausted" in err_str or "rate_limit" in err_str

  def invoke(self, *args, **kwargs):
    kwargs = self._sanitize_kwargs(kwargs)
    
    @retry(
        retry=retry_if_exception_type(Exception),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry_error_callback=lambda state: state.outcome.result(), # type: ignore
        before_sleep=before_sleep_log(logger, logging.WARNING)
    )
    def _do_invoke():
      try:
        return self.llm.invoke(*args, **kwargs)
      except Exception as e:
        if self._is_rate_limit_error(e):
          logger.warning(f"Rate limit hit for {self.provider}. Retrying...")
          raise e
        raise e
    
    try:
      return _do_invoke()
    except Exception as e:
      # If still failing after retries, wrap in a friendly message if it's a quota issue
      if self._is_rate_limit_error(e):
        raise Exception(f"Quota Exceeded: {self.provider} API rate limit reached. Please try again in a few minutes.") from e
      raise e

  def stream(self, *args, **kwargs):
    kwargs = self._sanitize_kwargs(kwargs)
    # Streaming retries are trickier, but we can retry the initial connection
    try:
      return self.llm.stream(*args, **kwargs)
    except Exception as e:
      if self._is_rate_limit_error(e):
        raise Exception(f"Quota Exceeded: {self.provider} API rate limit reached.") from e
      raise e


SUPPORTED_API_PROVIDERS = {
  "groq": {
    "models": [
      "llama-3.1-8b-instant",
      "llama-3.3-70b-versatile",
      "mixtral-8x7b-32768",
      "gemma2-9b-it"
    ],
    "base_url": "https://api.groq.com/openai/v1",
    "free": True
  },
  "gemini": {
    "models": [
      "gemini-2.0-flash",
      "gemini-1.5-flash",
      "gemini-1.5-flash-8b",
      "gemini-2.0-flash-exp"
    ],
    "base_url": "https://generativelanguage.googleapis.com",
    "free": True
  },
  "openai": {
    "models": [
      "gpt-4o-mini",
      "gpt-4o",
      "gpt-3.5-turbo"
    ],
    "base_url": "https://api.openai.com/v1",
    "free": False
  },
  "anthropic": {
    "models": [
      "claude-3-haiku-20240307",
      "claude-3-5-sonnet-20241022"
    ],
    "base_url": "https://api.anthropic.com",
    "free": False
  }
}

HEAVY_TASKS = ["scout_synthesis", "report", "dynamic_planner"]
LIGHT_TASKS = ["chat", "router", "memory"]

class ModelRouter:
  def __init__(self, config: dict):
    self.config = config["model_config"]
    self._llm_cache = {}  # Cache LLM instances to avoid re-creating HTTP clients

  def get_llm_for_task(self, task: str):
    """
    الوظيفة الرئيسية — كل agent يستدعيها بدل ما يبني الـ LLM مباشرة.
    task: "chat"|"router"|"memory"|"scout_synthesis"|"report"|"dynamic_planner"|"github"
    يرجع: LLM instance جاهز للاستخدام (cached)
    """
    mode = self.config["mode"]

    # Determine cache key
    if mode == "local_only":
      cache_key = "local"
    elif mode == "api_only":
      cache_key = "api"
    elif mode == "hybrid":
      task_destination = self.config["task_routing"].get(task, "local")
      cache_key = f"api" if task_destination == "api" else "local"
    else:
      cache_key = "local"

    # Return cached instance if available
    if cache_key in self._llm_cache:
      return self._llm_cache[cache_key]

    # Create and cache
    if cache_key == "api":
      llm = self._get_api_llm()
    else:
      llm = self._get_local_llm()
    
    self._llm_cache[cache_key] = llm
    return llm

  def _get_local_llm(self):
    from config.config import get_active_profile
    profile = get_active_profile()

    # نستخدم الموديل المحدد في الـ config.json لو موجود، وإلا نستخدم الافتراضي من البروفايل
    model = self.config.get("local_model") or profile.get("model_name")
    base_url = profile.get("base_url") or ""

    # Validate: only accept local/Ollama models (no fallback to OpenAI or other providers)
    if isinstance(model, str) and ":" in model:
      # Format like 'qwen3:4b' or 'mistral:7b' is only valid for Ollama
      if "localhost:11434" not in base_url:
        raise ValueError(
          f"Invalid model '{model}' for local-only mode. "
          f"Model names with ':' are only supported for Ollama (localhost:11434). "
          f"Configure a valid local model or switch to Groq/Gemini provider."
        )

    # If user configured a Google Generative base_url, prefer the Gemini adapter
    if "generativelanguage.googleapis.com" in base_url:
      try:
        from langchain_google_genai import ChatGoogleGenerativeAI
      except ImportError as exc:
        raise ImportError(
          "Gemini provider requires the 'langchain-google-genai' package. "
          "Install dependencies from requirements.txt before selecting Gemini."
        ) from exc

      llm = ChatGoogleGenerativeAI(
        model=model,
        google_api_key=profile.get("api_key"),
        temperature=0.7,
        request_timeout=30
      )
      return SafeLLMWrapper(llm, provider="gemini")

    # Standard OpenAI-compatible adapter (default for local)
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(
        model=model,
        api_key=profile.get("api_key") or "local-key",
        base_url=base_url or None,
        temperature=0.7,
        timeout=30
    )
    return SafeLLMWrapper(llm, provider="openai")

  def _get_api_llm(self):
    provider = self.config["api_provider"]
    model    = self.config["api_model"]
    api_key  = self.config.get("api_key") or ""

    # Also get the active profile's api_key as fallback
    try:
      from config.config import get_active_profile
      profile_key = get_active_profile().get("api_key", "")
    except Exception:
      profile_key = ""

    # Normalize grok -> groq (common user mistake)
    if provider == "grok":
      provider = "groq"

    if provider == "groq":
      # Try environment variable, then config, then profile
      resolved_key = os.getenv("GROQ_API_KEY") or api_key or profile_key
      # Also check OPENAI_API_KEY if it starts with gsk_ (Groq format)
      if not resolved_key:
        env_oai = os.getenv("OPENAI_API_KEY", "")
        if env_oai.startswith("gsk_"):
          resolved_key = env_oai
      if not resolved_key:
        raise ValueError(
          "Groq API key not found. Set GROQ_API_KEY environment variable or "
          "configure api_key in UI settings."
        )
      from langchain_openai import ChatOpenAI
      llm = ChatOpenAI(
        model=model,
        api_key=resolved_key,
        base_url=SUPPORTED_API_PROVIDERS["groq"]["base_url"],
        temperature=0.7,
        max_tokens=2048,
        timeout=30
      )
      return SafeLLMWrapper(llm, provider="openai")

    if provider == "gemini":
      # Read key from config/envs/gemini.env as a stable source of truth.
      file_key = ""
      try:
        env_file = Path(__file__).resolve().parent.parent / "config" / "envs" / "gemini.env"
        if env_file.exists():
          for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
              continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k in {"GOOGLE_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"} and v:
              file_key = v
              break
      except Exception:
        file_key = ""

      # Prefer explicit configured key first, then file key, then env vars.
      # This avoids broken shells/env sessions overriding valid saved keys.
      resolved_key = (
        api_key
        or file_key
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or profile_key
      )
      # Fallback: OPENAI_API_KEY might hold a Gemini key (starts with AIza)
      if not resolved_key:
        env_oai = os.getenv("OPENAI_API_KEY", "")
        if env_oai.startswith("AIza"):
          resolved_key = env_oai
      if not resolved_key:
        raise ValueError(
          "Gemini API key not found. Set GOOGLE_API_KEY or GEMINI_API_KEY "
          "environment variable or configure api_key in UI settings."
        )
      try:
        from langchain_google_genai import ChatGoogleGenerativeAI
      except ImportError as exc:
        raise ImportError(
          "Gemini provider requires the 'langchain-google-genai' package. "
          "Install dependencies from requirements.txt before selecting Gemini."
        ) from exc
      
      # Validate model is specified
      if not model:
        model = "gemini-2.0-flash"
      if ":" in model:
        raise ValueError(f"Invalid Gemini model '{model}'. Use one of: {SUPPORTED_API_PROVIDERS['gemini']['models']}")
      
      llm = ChatGoogleGenerativeAI(
        model=model,
        google_api_key=resolved_key,
        temperature=0.7,
        request_timeout=30
      )
      return SafeLLMWrapper(llm, provider="gemini")

    if provider == "openai":
      # Try environment variable first, then config, then profile
      resolved_key = os.getenv("OPENAI_API_KEY") or api_key or profile_key
      if not resolved_key:
        raise ValueError(
          "OpenAI API key not found. Set OPENAI_API_KEY environment variable or "
          "configure api_key in UI settings."
        )
      from langchain_openai import ChatOpenAI
      llm = ChatOpenAI(
        model=model,
        api_key=resolved_key,
        temperature=0.7,
        timeout=30
      )
      return SafeLLMWrapper(llm, provider="openai")

    if provider == "anthropic":
      # Try environment variable first, then config, then profile
      resolved_key = os.getenv("ANTHROPIC_API_KEY") or api_key or profile_key
      if not resolved_key:
        raise ValueError(
          "Anthropic API key not found. Set ANTHROPIC_API_KEY environment variable or "
          "configure api_key in UI settings."
        )
      from langchain_anthropic import ChatAnthropic
      llm = ChatAnthropic(
        model=model,
        api_key=resolved_key,
        temperature=0.7,
        timeout=30
      )
      return SafeLLMWrapper(llm, provider="anthropic")

    raise ValueError(f"Unsupported API provider: '{provider}'. Supported: {list(SUPPORTED_API_PROVIDERS.keys())}")

  def validate_api_connection(self) -> dict:
    """
    يختبر الاتصال بالـ API قبل الحفظ.
    يُستدعى من الـ UI عند الضغط على زر Test.
    """
    try:
      llm = self._get_api_llm()
      response = llm.invoke("قل مرحبا فقط")
      return {"success": True, "response": response.content[:50]}
    except Exception as e:
      return {"success": False, "error": str(e)}

  def get_current_status(self) -> dict:
    return {
      "mode": self.config.get("mode", "local_only"),
      "local_model": self.config.get("local_model", ""),
      "api_model": self.config.get("api_model", ""),
      "api_provider": self.config.get("api_provider", ""),
      "task_routing": self.config.get("task_routing", {}),
      "supported_providers": SUPPORTED_API_PROVIDERS
    }

# Singleton with reload support
_instance = None
def get_model_router(force_reload=False) -> ModelRouter:
  global _instance
  if _instance is None or force_reload:
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "config.json")
    with open(config_path) as f:
      config = json.load(f)
    _instance = ModelRouter(config)
  return _instance

def reload_model_router():
  """Force reload the model router (called when config changes).
  Clears all cached LLM instances so the next request builds fresh ones."""
  global _instance
  # Clear old cache if it exists
  if _instance is not None:
    _instance._llm_cache.clear()
  _instance = None
  return get_model_router(force_reload=True)

