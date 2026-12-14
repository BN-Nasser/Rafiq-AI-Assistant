import os
from config.config import get_active_profile
from agents.memory_agent.agent import get_memory_manager

from fastapi import APIRouter

router = APIRouter()

def context_usage_pcts(context_window: int, system_prompt_tokens: int, semantic_tokens: int,
                       episodic_tokens: int, prefs_tokens: int, buffer_tokens: int) -> dict:
    """Percentages of the model context window, under the names the UI badge reads.

    The UI looks for context_usage.total_pct and the per-layer *_pct keys; without
    them the badge sits at 0% no matter how much memory is loaded.
    """
    window = int(context_window or 0)

    def pct(tokens: int) -> float:
        if window <= 0:
            return 0.0
        return round((float(tokens or 0) / window) * 100, 1)

    total_tokens = int(system_prompt_tokens or 0) + int(semantic_tokens or 0) + int(episodic_tokens or 0) \
        + int(prefs_tokens or 0) + int(buffer_tokens or 0)
    return {
        "total_pct": pct(total_tokens),
        "system_prompt_pct": pct(system_prompt_tokens),
        "facts_memory_pct": pct(semantic_tokens),
        "events_memory_pct": pct(episodic_tokens),
        "preferences_pct": pct(prefs_tokens),
        "conversation_buffer_pct": pct(buffer_tokens),
    }


@router.get("/api/memory/stats")
async def get_memory_stats():
    """Returns real-time memory usage statistics with real context window from active model."""
    try:
        from agents.memory_agent.agent import get_memory_manager
        import httpx
        
        manager = get_memory_manager()
        
        # ── 1. Get active model name ──
        from config.config import get_active_profile
        from utils.model_router import get_model_router
        import json as json_mod
        
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "config.json")
        with open(config_path, encoding="utf-8") as f:
            cfg = json_mod.load(f)
        
        mode = cfg["model_config"]["mode"]
        model_name = cfg["model_config"].get("local_model", "")
        profile = get_active_profile()
        
        if not model_name:
            model_name = profile.get("model_name", "unknown")
        
        # ── 2. Get REAL context window from Ollama ──
        context_window = 4096  # fallback
        is_local = mode in ("local_only", "hybrid")
        
        if is_local:
            try:
                async with httpx.AsyncClient(timeout=3) as client:
                    resp = await client.post(
                        "http://localhost:11434/api/show",
                        json={"name": model_name}
                    )
                    if resp.status_code == 200:
                        model_info = resp.json().get("model_info", {})
                        # Search for context_length in model_info keys
                        for key, val in model_info.items():
                            if "context_length" in key:
                                context_window = int(val)
                                break
            except Exception:
                # Known context windows fallback
                KNOWN_CTX = {
                    "qwen3:4b": 32768,
                    "qwen2.5:3b": 32768,
                    "qwen2.5-coder:3b": 32768,
                    "phi3:3.8b": 4096,
                    "gemma4": 32768,
                    "llama3.2": 131072,
                    "granite4": 8192,
                    "tinyllama": 2048,
                }
                for k, v in KNOWN_CTX.items():
                    if k in model_name:
                        context_window = v
                        break
        else:
            # API model context windows
            API_CTX = {
                "gemini": 1000000,
                "gpt-4": 128000,
                "gpt-3.5": 16384,
                "claude": 200000,
                "llama": 131072,
            }
            api_model = cfg["model_config"].get("api_model", "")
            for k, v in API_CTX.items():
                if k in api_model.lower():
                    context_window = v
                    break
        
        # ── 3. Count REAL tokens from actual memory content ──
        stats = manager.get_memory_stats()
        
        # Get actual text content sizes
        semantic_col = manager.collections.get("semantic")
        episodic_col = manager.collections.get("episodic")
        prefs_col = manager.collections.get("preferences")
        
        def count_collection_tokens(col):
            """Estimate tokens from actual stored documents (1 token ≈ 4 chars)."""
            if not col or col.count() == 0:
                return 0
            try:
                all_docs = col.get()
                total_chars = sum(len(d) for d in all_docs.get("documents", []))
                return total_chars // 4
            except Exception:
                return 0
        
        semantic_tokens = count_collection_tokens(semantic_col)
        episodic_tokens = count_collection_tokens(episodic_col)
        prefs_tokens = count_collection_tokens(prefs_col)
        
        # Buffer tokens (from actual in-memory content)
        buffer = manager.get_conversation_buffer()
        buffer_tokens = sum(len(m) for m in buffer) // 4
        
        # System prompt baseline (measured from actual chat_node system prompt)
        system_prompt_tokens = 85  # actual system prompt is ~340 chars
        
        # Counts
        semantic_count = stats.get("semantic", {}).get("count", 0)
        episodic_count = stats.get("episodic", {}).get("count", 0)
        prefs_count = stats.get("preferences", {}).get("count", 0)
        buffer_turns = stats.get("conversation_buffer", {}).get("count", 0)
        
        # Total
        used_tokens = system_prompt_tokens + semantic_tokens + episodic_tokens + prefs_tokens + buffer_tokens
        free_tokens = max(0, context_window - used_tokens)
        usage_pct = round((used_tokens / context_window) * 100, 1) if context_window > 0 else 0
        
        return {
            "model_name": model_name,
            "mode": mode,
            "context_window": context_window,
            "semantic": {"count": semantic_count, "max": 500, "tokens": semantic_tokens},
            "episodic": {"count": episodic_count, "max": 1000, "tokens": episodic_tokens},
            "preferences": {"count": prefs_count, "max": 100, "tokens": prefs_tokens},
            "buffer": {"turns": buffer_turns, "tokens": buffer_tokens},
            "system_prompt": {"tokens": system_prompt_tokens},
            "used_tokens": used_tokens,
            "free_tokens": free_tokens,
            "usage_percent": usage_pct,
            "context_usage": context_usage_pcts(
                context_window, system_prompt_tokens, semantic_tokens,
                episodic_tokens, prefs_tokens, buffer_tokens,
            ),
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": str(e)}

@router.post("/api/memory/compact")
async def compact_memory():
    """Compacts memory by clearing conversation buffer and working memory."""
    try:
        from agents.memory_agent.agent import get_memory_manager
        manager = get_memory_manager()
        
        # Clear conversation buffer
        manager.clear_buffer()
        
        # Clear working memory collection
        working = manager.collections.get("working")
        if working and working.count() > 0:
            all_items = working.get()
            if all_items["ids"]:
                working.delete(ids=all_items["ids"])
        
        return {"status": "success", "message": "Context compacted successfully."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ─── Task Planner API ─────────────────────────────────────────────
