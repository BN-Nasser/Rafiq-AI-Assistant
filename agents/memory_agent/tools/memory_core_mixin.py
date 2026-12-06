import json
import logging
import os

from agents.memory_agent.tools.collections import COLLECTIONS, get_or_create_collection
from agents.memory_agent.tools.memory_types import MODEL_CONTEXT_LIMITS
from agents.memory_agent.tools import conversation_store

logger = logging.getLogger(__name__)


class MemoryCoreMixin:
    @property
    def _CONTEXT_BUDGET_TOTAL(self) -> int:
        return self._budget.get("total", 1100)

    @property
    def _BUDGET_PROFILE(self) -> int:
        return self._budget.get("profile", 200)

    @property
    def _BUDGET_KEY_FACTS(self) -> int:
        return self._budget.get("key_facts", 120)

    @property
    def _BUDGET_SEMANTIC(self) -> int:
        return self._budget.get("semantic", 150)

    @property
    def _BUDGET_PREFERENCES(self) -> int:
        return self._budget.get("prefs", 60)

    @property
    def _BUDGET_DOCUMENTS(self) -> int:
        return self._budget.get("documents", 200)

    @property
    def _BUDGET_BUFFER(self) -> int:
        return self._budget.get("buffer", 370)

    def __init__(self, client, embedding_function):
        self.client = client
        self.ef = embedding_function
        self.collections = {}
        self._init_collections()
        self._conversation_buffer = []

        self.model_name = "default"
        try:
            from config.config import get_active_profile

            profile = get_active_profile()
            self.model_name = profile.get("model_name", "default")
        except Exception:
            pass

        if self.model_name == "default" or not self.model_name:
            try:
                config_path = os.path.join(
                    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
                    "config",
                    "config.json",
                )
                with open(config_path, encoding="utf-8") as f:
                    config = json.load(f)
                self.model_name = (
                    config["model_config"].get("api_model")
                    or config["model_config"].get("local_model")
                    or "default"
                )
            except Exception:
                self.model_name = "default"

        self._budget = self._compute_context_budget(self.model_name)
        self._max_buffer_turns = 20
        self._buffer_token_cap = self._budget["buffer"]
        self._prev_session_loaded = False
        self._current_session_id = None
        self._llm = None

    def _estimate_tokens(self, text: str) -> int:
        if not text:
            return 0
        return max(1, len(text) // 4)

    def _truncate_to_budget(self, text: str, budget: int) -> str:
        if self._estimate_tokens(text) <= budget:
            return text

        char_limit = budget * 4
        truncated = text[:char_limit]
        last_break = max(
            truncated.rfind("\n"),
            truncated.rfind(". "),
            truncated.rfind("?"),
            truncated.rfind("!"),
        )
        if last_break > char_limit * 0.6:
            truncated = truncated[:last_break]

        return truncated + "\n[... Context truncated to save space]"

    def _check_session(self, session_id: str):
        if not session_id or session_id == self._current_session_id:
            return

        logger.info(f"Session changed: {self._current_session_id} -> {session_id}")
        self.clear_buffer()
        self._current_session_id = session_id
        self._prev_session_loaded = False

        try:
            history = conversation_store.load_session_history(
                session_id,
                max_turns=self._max_buffer_turns,
            )
            for turn in history:
                self._conversation_buffer.append(
                    {
                        "role": turn["role"],
                        "content": turn["content"],
                        "timestamp": turn.get("timestamp", ""),
                    }
                )
            if history:
                logger.info(f"Resumed session: loaded {len(history)} turns.")
        except Exception as e:
            logger.debug(f"Session history load skipped: {e}")

    def _init_collections(self):
        for key in COLLECTIONS:
            self.collections[key] = get_or_create_collection(self.client, key)

    def set_llm(self, llm):
        self._llm = llm
        try:
            if hasattr(llm, "model"):
                self.model_name = getattr(llm, "model")
            elif hasattr(llm, "model_name"):
                self.model_name = getattr(llm, "model_name")
            elif hasattr(llm, "llm") and hasattr(llm.llm, "model"):
                self.model_name = getattr(llm.llm, "model")
            elif hasattr(llm, "llm") and hasattr(llm.llm, "model_name"):
                self.model_name = getattr(llm.llm, "model_name")
        except Exception:
            pass
        self._update_budget()

    def _update_budget(self):
        self._budget = self._compute_context_budget(self.model_name)
        self._max_buffer_turns = 20 if self.model_name != "default" else 15
        self._buffer_token_cap = self._budget["buffer"]

    def _compute_context_budget(self, model_name: str) -> dict:
        total_ctx = MODEL_CONTEXT_LIMITS.get(model_name, MODEL_CONTEXT_LIMITS["default"])
        reserved = int(total_ctx * 0.40)
        available = total_ctx - reserved

        if total_ctx <= 4_096:
            buffer = max(100, available - 450)
            return {
                "total": available,
                "profile": 120,
                "key_facts": 80,
                "semantic": 100,
                "prefs": 40,
                "documents": 110,
                "buffer": buffer,
            }

        if total_ctx <= 16_384:
            buffer = max(500, available - 1_350)
            return {
                "total": available,
                "profile": 200,
                "key_facts": 200,
                "semantic": 300,
                "prefs": 100,
                "documents": 550,
                "buffer": buffer,
            }

        if total_ctx <= 256_000:
            buffer = max(3_000, available - 8_000)
            return {
                "total": min(available, 30_000),
                "profile": 500,
                "key_facts": 2_000,
                "semantic": 2_500,
                "prefs": 500,
                "documents": 3_000,
                "buffer": buffer,
            }

        return {
            "total": 50_000,
            "profile": 800,
            "key_facts": 5_000,
            "semantic": 8_000,
            "prefs": 1_000,
            "documents": 15_000,
            "buffer": 20_000,
        }

    def get_budget_info(self) -> dict:
        total_ctx = MODEL_CONTEXT_LIMITS.get(self.model_name, MODEL_CONTEXT_LIMITS["default"])
        return {
            "model": self.model_name,
            "total_ctx": total_ctx,
            "budget": self._budget,
            "buffer_cap": self._buffer_token_cap,
            "buffer_used": self._estimate_tokens(" ".join(t["content"] for t in self._conversation_buffer)),
            "buffer_turns": len(self._conversation_buffer),
        }

    def clear_buffer(self):
        self._conversation_buffer = []
