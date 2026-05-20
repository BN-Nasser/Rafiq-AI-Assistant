import logging
import json
from datetime import datetime
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings

logger = logging.getLogger(__name__)

class MemoryCore:
    """
    Pure business logic for Rafiq Memory System.
    Handles Multi-layer memory access (Profile, ChromaDB, Document RAG).
    No LangGraph dependencies.
    """

    def __init__(self):
        self._manager = None

    def get_manager(self):
        if self._manager:
            return self._manager
        
        from agents.memory_agent.tools.memory_manager import MemoryManager
        from utils.helpers import get_embedding_model
        
        client = chromadb.PersistentClient(
            path="./data/memory",
            settings=Settings(anonymized_telemetry=False)
        )
        self._manager = MemoryManager(client, get_embedding_model())
        return self._manager

    # ── Router-Based Context Selection (Zero-Cost) ──────────────────────
    # Instead of an extra LLM call, we reuse the Router's decision
    # (selected_block + intent_detail) that was already computed
    # before the Memory node runs.

    _DEFAULT_NEEDS = {
        "need_facts": False,
        "need_relevant": True,
        "need_prefs": True,
        "need_docs": False,
    }

    # Mapping: block -> which memory layers to load
    _BLOCK_CONTEXT_MAP = {
        # Heavy pipelines — load everything
        "daily_briefing": {"need_facts": True,  "need_relevant": True,  "need_prefs": True,  "need_docs": True},
        "deep_report":    {"need_facts": True,  "need_relevant": True,  "need_prefs": True,  "need_docs": True},
        "topic_report":   {"need_facts": True,  "need_relevant": True,  "need_prefs": True,  "need_docs": True},

        # File work — docs + semantic match
        "file_intelligence": {"need_facts": False, "need_relevant": True,  "need_prefs": False, "need_docs": True},

        # Code / System — profile is enough
        "code_execution": {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},
        "computer_use":   {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},
        "github":         {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},

        # Communication — prefs for language/style
        "email":   {"need_facts": False, "need_relevant": False, "need_prefs": True, "need_docs": False},
        "meeting": {"need_facts": False, "need_relevant": False, "need_prefs": True, "need_docs": False},

        # Task execution — relevant context helps
        "task_execution": {"need_facts": False, "need_relevant": True,  "need_prefs": True,  "need_docs": False},
        "task_approve":   {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},
        "task_edit":      {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},
    }

    # Intent overrides (applied on top of block mapping)
    _INTENT_OVERRIDES = {
        # Greeting — profile only, skip everything
        "greeting": {"need_facts": False, "need_relevant": False, "need_prefs": False, "need_docs": False},
    }

    def _classify_from_router(self, block: str, intent: str,
                               has_files: bool = False) -> Dict[str, bool]:
        """
        Zero-cost context classification using the Router's existing decision.
        No extra LLM call needed — just a dict lookup.
        """
        # 1. Check intent-level overrides first (e.g. greeting skips everything)
        if intent in self._INTENT_OVERRIDES:
            return dict(self._INTENT_OVERRIDES[intent])

        # 2. Look up block-level mapping
        if block in self._BLOCK_CONTEXT_MAP:
            needs = dict(self._BLOCK_CONTEXT_MAP[block])
        else:
            # Unknown block — use safe default (chat-like)
            needs = dict(self._DEFAULT_NEEDS)

        # 3. If files are attached, always enable docs
        if has_files:
            needs["need_docs"] = True

        return needs

    # ── Smart Context Recall ───────────────────────────────────────────

    def recall_full_context(self, user_input: str, session_id: str = None,
                            has_files: bool = False,
                            block: str = "chat",
                            intent: str = "qa") -> Dict[str, Any]:
        """
        Smart Context Selection using the Router's decision.
        Zero extra LLM calls. Reduces context from ~2100 tokens
        (all layers every time) down to 200-800 tokens for typical messages.
        """
        manager = self.get_manager()

        # Bind the LLM to the manager for compression and dependency classification
        from utils.model_router import get_model_router
        try:
            llm = get_model_router().get_llm_for_task("memory")
            manager.set_llm(llm)
        except Exception as e:
            logger.debug(f"Could not bind LLM to memory manager: {e}")

        if session_id and hasattr(manager, "_check_session"):
            manager._check_session(session_id)
            if not getattr(manager, '_prev_session_loaded', False):
                manager.lazy_load_previous_session(user_input)

        needs = self._classify_from_router(block, intent, has_files)
        logger.info(
            f"Smart Context [{block}/{intent}]: "
            f"facts={needs['need_facts']} relevant={needs['need_relevant']} "
            f"prefs={needs['need_prefs']} docs={needs['need_docs']}"
        )

        # ── 1. User Profile (always, ~200 tokens) ──
        from agents.memory_agent.tools.user_profile import UserProfile
        profile = UserProfile()
        profile_data = profile.load()
        profile_text = profile.to_prompt_string()

        # ── 2. Conditional layers ──
        critical_facts = []
        relevant_context = None
        prefs = {}
        doc_results = []

        if needs["need_facts"]:
            critical_facts = manager.recall_by_importance(min_importance=4, n=5)

        if needs["need_relevant"]:
            relevant_context = manager.recall_relevant(query=user_input, n=5)

        if needs["need_prefs"]:
            prefs = manager.recall_preferences()

        if needs["need_docs"]:
            from agents.memory_agent.tools.document_rag import DocumentRAG
            doc_rag = DocumentRAG(manager.client)
            doc_results = doc_rag.search(query=user_input, n_results=3)

        # ── 3. Assemble Context String ──
        parts = []
        if profile_text:
            parts.append(profile_text)
        if critical_facts:
            f_lines = "\n".join(f"- {f['text']}" for f in critical_facts)
            parts.append(f"=== KEY FACTS ===\n{f_lines}")
        if relevant_context and relevant_context.context_summary:
            parts.append(f"=== RELEVANT CONTEXT ===\n{relevant_context.context_summary}")
        if prefs:
            p_lines = "\n".join(f"- {k}: {v}" for k, v in prefs.items() if v and k != "user_id")
            if p_lines:
                parts.append(f"=== PREFERENCES ===\n{p_lines}")
        if doc_results:
            d_lines = "\n\n".join(f"[{r['doc_name']}]\n{r['text'][:300]}" for r in doc_results)
            parts.append(f"=== FROM DOCUMENTS ===\n{d_lines}")

        return {
            "context_string": "\n\n".join(parts),
            "profile_data": profile_data,
            "preferences": prefs,
            "doc_results": doc_results,
            "critical_facts": critical_facts
        }

    def store_conversation(self, user_input: str, response: str, session_id: str = None):
        """Stores conversation and triggers background fact extraction.
        NOTE: Buffer writes are handled synchronously by the pipeline's memory_store_node.
        This method only handles heavy LLM extraction."""
        manager = self.get_manager()
        from utils.model_router import get_model_router
        llm = get_model_router().get_llm_for_task("memory")
        try:
            manager.set_llm(llm)
        except Exception as e:
            logger.debug(f"Could not bind LLM to memory manager in store_conversation: {e}")

        if session_id and hasattr(manager, "_check_session"):
            manager._check_session(session_id)

        # Extraction Logic
        conversation = f"User: {user_input}\nRafiq: {response}"
        
        # In a real core, we might return the callable to be run in a thread by the agent
        def task():
            try:
                manager.extract_and_store(conversation, llm)
            except Exception as e:
                logger.error(f"Background extraction failed: {e}")
        
        return task

    def log_event(self, event_type: str, description: str, metadata: Dict[str, Any]):
        manager = self.get_manager()
        manager.store_event(event_type, description, metadata)

    def index_documents(self, file_paths: List[str]):
        from agents.memory_agent.tools.document_rag import DocumentRAG
        doc_rag = DocumentRAG(self.get_manager().client)
        results = []
        for fp in file_paths:
            results.append(doc_rag.index_file(fp))
        return results
