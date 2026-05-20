import json
import logging
from datetime import datetime, timedelta
from uuid import uuid4
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed

from agents.memory_agent.tools.collections import get_or_create_collection, COLLECTIONS
from agents.memory_agent.tools import conversation_store

logger = logging.getLogger(__name__)

@dataclass
class MemoryContext:
    facts: List[str]
    preferences: Dict[str, str]
    recent_events: List[str]
    conversation_buffer: List[str] = field(default_factory=list)
    context_summary: str = ""

MODEL_CONTEXT_LIMITS = {
    # ── API Models ───────────────────────────────────────────────────────────
    # Google Gemini — 1M context window, but we set a practical cap for memory efficiency
    "gemini-2.5-flash-lite":   1_000_000,
    "gemini-3.1-flash-lite":   1_000_000,  # Current active project model
    "gemini-2.0-flash-lite":   1_000_000,
    "gemini-2.0-flash":        1_000_000,

    # Groq — Llama 3.3 70B
    "llama-3.3-70b-versatile": 128_000,
    "llama-3.1-8b-instant":    128_000,

    # ── Local Models (Ollama) ────────────────────────────────────────────────
    # Note: These values reflect practical limits on 4GB VRAM (RTX 3050).
    # The models theoretically support 32K but memory limits impose a lower cap.

    # Qwen3 4B — supports 32K theoretically but safe at 8K on 4GB VRAM
    "qwen3:4b":                       8_192,
    "qwen3:1.7b":                     4_096,

    # Qwen2.5 3B — safe at 8K on 4GB VRAM
    "qwen2.5:3b-instruct-q5_K_M":    8_192,
    "qwen2.5:3b-instruct":            8_192,
    "qwen2.5:1.5b-instruct":          4_096,

    # Qwen2.5 Coder 3B
    "qwen2.5-coder:3b":               8_192,
    "qwen2.5-coder:1.5b":             4_096,

    # Gemma4 2B — e2b means 2B, safe at 4K on 4GB VRAM
    "gemma4:e2b-it-q4_K_M":           4_096,
    "gemma4:e2b-it":                   4_096,

    # IBM Granite4 — safe starting value for VRAM limits
    "granite4:latest":                 4_096,

    # Phi3 3.8B — supports 128K theoretically, but 8K is the practical limit on 4GB VRAM
    "phi3:3.8b":                       8_192,
    "phi3:mini":                       8_192,

    # ── Fallback ─────────────────────────────────────────────────────────────
    "default":                         4_096,
}

class MemoryManager:
    """
    The central memory management system for Rafiq.
    Handles semantic, episodic, preferences, and working memory.
    
    Improvements:
    - Parallel recall (ThreadPoolExecutor)
    - Max docs enforcement
    - Working memory / conversation buffer
    - Smart extraction filtering
    """
    # Properties that dynamically wrap self._budget for backwards compatibility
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
        # In-memory conversation buffer (sliding window, last N turns)
        self._conversation_buffer: List[dict] = []

        # Load model name from config.json to dynamically compute context budget
        self.model_name = "default"
        try:
            from config.config import get_active_profile
            profile = get_active_profile()
            self.model_name = profile.get("model_name", "default")
        except Exception:
            pass

        # If not found in profile, try loading from config.json
        if self.model_name == "default" or not self.model_name:
            try:
                import os
                config_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "config", "config.json")
                with open(config_path) as f:
                    import json
                    config = json.load(f)
                self.model_name = config["model_config"].get("api_model") or config["model_config"].get("local_model") or "default"
            except Exception:
                self.model_name = "default"

        self._budget = self._compute_context_budget(self.model_name)
        self._max_buffer_turns = 20    # max turns before compression
        self._buffer_token_cap = self._budget["buffer"]   # max buffer size in tokens
        self._prev_session_loaded = False
        self._current_session_id = None
        self._llm = None

    def _estimate_tokens(self, text: str) -> int:
        """
        Estimate token count without external libraries.
        Rule: Every 4 characters ≈ 1 token (acceptable for both Arabic and English).
        """
        if not text:
            return 0
        return max(1, len(text) // 4)

    def _truncate_to_budget(self, text: str, budget: int) -> str:
        """
        Truncate text to fit specified budget in tokens.
        Truncates at the last sentence break to avoid mid-sentence cuts.
        """
        if self._estimate_tokens(text) <= budget:
            return text

        char_limit = budget * 4
        truncated = text[:char_limit]

        # Find the last sentence/paragraph break to avoid cutting mid-sentence
        last_break = max(
            truncated.rfind('\n'),
            truncated.rfind('. '),
            truncated.rfind('?'),
            truncated.rfind('!')
        )
        if last_break > char_limit * 0.6:
            truncated = truncated[:last_break]

        return truncated + "\n[... Context truncated to save space]"

    def _check_session(self, session_id: str):
        """
        On session change:
        - Clear the buffer
        - Load current session history if resuming
        - Do not load the previous session automatically
        """
        if not session_id or session_id == self._current_session_id:
            return

        logger.info(
            f"Session changed: {self._current_session_id} -> {session_id}"
        )
        self.clear_buffer()
        self._current_session_id = session_id
        self._prev_session_loaded = False  # Reset lazy-loading tracker

        # Load history of CURRENT session only (resuming session)
        try:
            history = conversation_store.load_session_history(
                session_id,
                max_turns=self._max_buffer_turns
            )
            for turn in history:
                # Add directly without filtering (stored history is trusted)
                self._conversation_buffer.append({
                    "role": turn["role"],
                    "content": turn["content"],
                    "timestamp": turn.get("timestamp", "")
                })
            if history:
                logger.info(f"Resumed session: loaded {len(history)} turns.")
        except Exception as e:
            logger.debug(f"Session history load skipped: {e}")

    def _init_collections(self):
        for key in COLLECTIONS:
            self.collections[key] = get_or_create_collection(self.client, key)

    # ── Store Methods ─────────────────────────────────────────────────────────

    def store_fact(self, key: str, value: str, category: str, user_id: str = "default_user", source: str = "conversation"):
        """
        Stores a persistent fact about the user. Updates if key exists or semantically similar.
        Categories: "personal"|"professional"|"location"|"contact"
        """
        collection = self.collections["semantic"]
        
        # 1. Key-based normalization
        key = key.lower().strip().replace(" ", "_")
        
        # 2. Semantic deduplication
        existing_by_key = collection.get(where={"key": key})
        
        target_id = None
        if existing_by_key["ids"]:
            target_id = existing_by_key["ids"][0]
        else:
            similar = collection.query(query_texts=[value], n_results=1)
            DEDUP_DISTANCE_THRESHOLD = 0.15
            if similar["distances"] and similar["distances"][0] and similar["distances"][0][0] < DEDUP_DISTANCE_THRESHOLD:
                target_id = similar["ids"][0][0]
                logger.debug(f"Duplicate fact skipped (distance={similar['distances'][0][0]:.3f}): {value[:50]}")
                return

        importance = self._score_importance(value)
        
        metadata = {
            "user_id": user_id or "default_user",
            "importance": importance,
            "key": key or "",
            "category": category,
            "source": source or "conversation",
            "updated_at": datetime.utcnow().isoformat()
        }
        
        if target_id:
            collection.update(
                ids=[target_id],
                documents=[value],
                metadatas=[metadata]
            )
        else:
            metadata["created_at"] = datetime.utcnow().isoformat()
            collection.add(
                ids=[f"fact_{key}_{uuid4().hex[:8]}"],
                documents=[value],
                metadatas=[metadata]
            )
            # Enforce max docs after adding
            self._enforce_max_docs("semantic")

    def store_event(self, event_type: str, summary: str, metadata: dict):
        """
        Stores an event in episodic memory.
        Event types: "report_generated"|"file_analyzed"|"email_sent"|"search_done"|"chat_session"
        """
        collection = self.collections["episodic"]
        collection.add(
            ids=[f"event_{uuid4().hex}"],
            documents=[summary],
            metadatas={
                "event_type": event_type,
                "timestamp": datetime.utcnow().isoformat(),
                "date": datetime.utcnow().strftime("%Y-%m-%d"),
                **metadata
            }
        )
        self._enforce_max_docs("episodic")

    def store_preference(self, key: str, value: str):
        """
        Stores or updates a user preference.
        """
        collection = self.collections["preferences"]
        
        # Normalize key for deduplication
        key = key.lower().strip().replace(" ", "_")
        
        existing = collection.get(where={"key": key})
        
        metadata = {
            "key": key,
            "updated_at": datetime.utcnow().isoformat()
        }
        
        if existing["ids"]:
            collection.update(
                ids=existing["ids"][0],
                documents=[value],
                metadatas=[metadata]
            )
        else:
            metadata["created_at"] = datetime.utcnow().isoformat()
            collection.add(
                ids=[f"pref_{key}_{uuid4().hex[:8]}"],
                documents=[value],
                metadatas=[metadata]
            )
            self._enforce_max_docs("preferences")

    # ── Conversation Buffer (Working Memory) ─────────────────────────────────

    def add_to_buffer(self, role: str, content: str):
        """
        Add a message to the conversation buffer with smart filtering by importance.
        Triple-write: RAM + SQLite + ChromaDB.
        Filters trivial messages and links session_id in ChromaDB.
        """
        if not content or not content.strip():
            return

        # ── Trivial messages filter ──────────────────
        if not self._should_keep_in_buffer(role, content):
            logger.debug(f"Buffer: skipped trivial message ({len(content.split())} words).")
            # Still persist to SQLite and ChromaDB for full history
            self._persist_turn_to_stores(role, content)
            return

        now = datetime.utcnow().isoformat()

        # 1. RAM buffer
        self._conversation_buffer.append({
            "role": role,
            "content": content,
            "timestamp": now
        })

        # 2. SQLite + ChromaDB
        self._persist_turn_to_stores(role, content)

        # 3. Check if compression is needed after adding
        self._check_buffer_limits()

    def _should_keep_in_buffer(self, role: str, content: str) -> bool:
        """
        Determine if this message is important enough for the RAM buffer.
        Based on length and importance score.
        """
        word_count = len(content.split())

        # Messages with less than 4 words have no rich context
        if word_count < 4:
            return False

        # Short assistant messages (e.g., confirmations) are skipped
        if role in ("assistant", "Rafiq") and word_count < 8:
            return False

        importance = self._score_importance(content)
        return importance >= 2

    def _persist_turn_to_stores(self, role: str, content: str):
        """
        Persist turn to SQLite and ChromaDB working memory regardless of importance.
        Centralized to prevent code duplication.
        """
        now = datetime.utcnow().isoformat()

        # SQLite
        try:
            session_id = self._current_session_id or "default_session"
            conversation_store.store_turn(session_id, role, content)
        except Exception as e:
            logger.debug(f"SQLite persist failed: {e}")

        # ChromaDB working memory
        try:
            collection = self.collections["working"]
            importance = 1
            if role == "User" and len(content.split()) > 10:
                importance = 3

            collection.add(
                ids=[f"turn_{uuid4().hex[:12]}"],
                documents=[f"{role}: {content}"],
                metadatas={
                    "role": role,
                    "timestamp": now,
                    "date": datetime.utcnow().strftime("%Y-%m-%d"),
                    "importance": importance,
                    "session_id": self._current_session_id or "default"
                }
            )
            self._smart_evict_working_memory(collection, max_docs=50)
        except Exception as e:
            logger.debug(f"ChromaDB working persist skipped: {e}")

    def _check_buffer_limits(self):
        """
        Check if the RAM buffer limits are exceeded.
        Triggers summary-based compression before falling back to eviction.
        """
        # Check turn count limit
        over_count = len(self._conversation_buffer) > self._max_buffer_turns

        # Check token size limit
        buffer_text = " ".join(t["content"] for t in self._conversation_buffer)
        over_tokens = self._estimate_tokens(buffer_text) > self._buffer_token_cap

        if over_count or over_tokens:
            logger.info(
                f"Buffer limit reached "
                f"(turns={len(self._conversation_buffer)}, "
                f"tokens≈{self._estimate_tokens(buffer_text)}). "
                f"Compressing..."
            )
            self._compress_buffer()

    def _compress_buffer(self):
        """
        Compress the RAM buffer when full:
        - First 10 turns are summarized into 2 sentences via LLM.
        - The rest remain as they are.
        - Fallback: Evict oldest if LLM is unavailable or fails.
        """
        if len(self._conversation_buffer) < 10:
            # Safe fallback: keep last 8 turns
            self._conversation_buffer = self._conversation_buffer[-8:]
            return

        old_turns = self._conversation_buffer[:10]
        keep_turns = self._conversation_buffer[10:]

        old_text = "\n".join(
            f"{t['role']}: {t['content']}" for t in old_turns
        )

        prompt = f"""/no_think
Summarize this conversation segment in maximum 2 sentences.
Focus ONLY on: decisions made, facts agreed upon, tasks assigned, problems solved.
Ignore greetings, filler words, and small talk.

Conversation:
{old_text}

JSON only, no explanation:
{{"summary": "..."}}"""

        try:
            from langchain_core.messages import HumanMessage

            if not hasattr(self, '_llm') or self._llm is None:
                raise ValueError("No LLM available for compression")

            response = self._llm.invoke([HumanMessage(content=prompt)])
            content = response.content

            if isinstance(content, list):
                content = " ".join(
                    i.get("text", "") if isinstance(i, dict) else str(i)
                    for i in content
                )

            import re, json
            match = re.search(r'\{.*?\}', content, re.DOTALL)
            if not match:
                raise ValueError("No JSON in LLM response")

            result = json.loads(match.group())
            summary = result.get("summary", "").strip()

            if not summary:
                raise ValueError("Empty summary")

            summary_turn = {
                "role": "System",
                "content": f"[Summary of previous conversation]: {summary}",
                "timestamp": old_turns[-1]["timestamp"]
            }

            self._conversation_buffer = [summary_turn] + keep_turns
            logger.info(
                f"Buffer compressed: 10 turns -> 1 summary turn. "
                f"Buffer size now: {len(self._conversation_buffer)}"
            )

        except Exception as e:
            logger.warning(f"Buffer compression failed ({e}). Falling back to trim.")
            # Safe fallback: keep last 10 turns
            self._conversation_buffer = self._conversation_buffer[-10:]

    def set_llm(self, llm):
        """
        Register an LLM instance for buffer compression and intent classification.
        """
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
        """
        Update context budget and buffer parameters dynamically based on model_name.
        """
        self._budget = self._compute_context_budget(self.model_name)
        self._max_buffer_turns = 20 if self.model_name != "default" else 15
        self._buffer_token_cap = self._budget["buffer"]

    def _compute_context_budget(self, model_name: str) -> dict:
        """
        Computes the budget for each memory layer dynamically
        based on the actual context window limit of the model.
        - 40% reserved for model reply + user message.
        - 60% distributed among memory layers.
        """
        total_ctx = MODEL_CONTEXT_LIMITS.get(
            model_name,
            MODEL_CONTEXT_LIMITS["default"]
        )

        reserved  = int(total_ctx * 0.40)
        available = total_ctx - reserved

        # ── Category 1: Extremely tight (<= 4K) — small local models ────────
        # gemma4:e2b, granite4, qwen3:1.7b, qwen2.5:1.5b
        if total_ctx <= 4_096:
            buffer = max(100, available - 450)
            return {
                "total":     available,
                "profile":   120,
                "key_facts":  80,
                "semantic":  100,
                "prefs":      40,
                "documents": 110,
                "buffer":    buffer,
            }

        # ── Category 2: Moderate (4K – 16K) — local 3-4B models ─────────────
        # qwen3:4b, qwen2.5:3b, qwen2.5-coder:3b, phi3:3.8b
        if total_ctx <= 16_384:
            buffer = max(500, available - 1_350)
            return {
                "total":     available,
                "profile":   200,
                "key_facts": 200,
                "semantic":  300,
                "prefs":     100,
                "documents": 550,
                "buffer":    buffer,
            }

        # ── Category 3: Wide (16K – 256K) — Groq Llama models ──────────────
        # llama-3.3-70b-versatile
        if total_ctx <= 256_000:
            buffer = max(3_000, available - 8_000)
            return {
                "total":     min(available, 30_000),
                "profile":   500,
                "key_facts": 2_000,
                "semantic":  2_500,
                "prefs":     500,
                "documents": 3_000,
                "buffer":    buffer,
            }

        # ── Category 4: Semi-infinite (> 256K) — Gemini models ──────────────
        # gemini-3.1-flash-lite, gemini-2.0-flash
        # No need for strict throttling — set a reasonable practical cap
        return {
            "total":      50_000,
            "profile":      800,
            "key_facts":  5_000,
            "semantic":   8_000,
            "prefs":      1_000,
            "documents": 15_000,
            "buffer":    20_000,
        }

    def get_budget_info(self) -> dict:
        """
        Returns the current budget details for debugging.
        Can be called anywhere to inspect context allocation.
        """
        total_ctx = MODEL_CONTEXT_LIMITS.get(
            self.model_name,
            MODEL_CONTEXT_LIMITS["default"]
        )
        return {
            "model":       self.model_name,
            "total_ctx":   total_ctx,
            "budget":      self._budget,
            "buffer_cap":  self._buffer_token_cap,
            "buffer_used": self._estimate_tokens(
                " ".join(t["content"] for t in self._conversation_buffer)
            ),
            "buffer_turns": len(self._conversation_buffer),
        }

    def _classify_context_dependency(self, user_message: str) -> bool:
        """
        Classify whether the user message depends on previous conversation history.
        Uses a lightweight LLM check returning JSON.
        Defaults to False on failure.
        """
        if not hasattr(self, '_llm') or self._llm is None:
            return False

        prompt = f"""/no_think
User sent this message at the START of a NEW chat session:
"{user_message}"

Does this message REQUIRE knowing what was said in a PREVIOUS conversation to be answered correctly?

Answer YES if:
- References something unspecified ("continue", "كمّل", "as I said", "زي ما قولت")
- Uses pronouns pointing to unknown entities ("it", "that", "هو", "ده") with no definition here
- Asks to modify/fix/continue something not described in this message
- Mentions "last time", "before", "المشروع اللي فات", "اللي عملناه"

Answer NO if:
- Starts a clearly new topic with full context
- Is a greeting or general question
- Contains everything needed to answer it within the message itself

JSON only: {{"depends_on_history": true}} or {{"depends_on_history": false}}"""

        try:
            from langchain_core.messages import HumanMessage
            import re, json

            response = self._llm.invoke([HumanMessage(content=prompt)])
            content = response.content

            if isinstance(content, list):
                content = " ".join(
                    i.get("text", "") if isinstance(i, dict) else str(i)
                    for i in content
                )

            match = re.search(r'\{.*?\}', content, re.DOTALL)
            if match:
                result = json.loads(match.group())
                decision = bool(result.get("depends_on_history", False))
                logger.info(
                    f"Context classification: "
                    f"{'depends on history' if decision else 'fresh topic'}"
                )
                return decision

        except Exception as e:
            logger.debug(f"Context classification failed: {e}")

        return False  # Safe default: fresh topic

    def lazy_load_previous_session(self, user_message: str):
        """
        Triggered once at the beginning of a new session.
        Lazy-loads semantically relevant history only if the user message requires it.
        """
        if getattr(self, '_prev_session_loaded', False):
            return

        self._prev_session_loaded = True  # Prevent duplicate triggers

        if not self._classify_context_dependency(user_message):
            logger.info("Lazy load: fresh topic — no previous history needed.")
            return

        logger.info("Lazy load: context dependency detected — searching relevant history.")

        try:
            collection = self.collections["working"]
            if collection.count() == 0:
                return

            # Semantic search in previous sessions' working memory turns
            results = collection.query(
                query_texts=[user_message],
                n_results=8,
                where={"session_id": {"$ne": self._current_session_id or "default"}},
                include=["documents", "metadatas", "distances"]
            )

            if not results["documents"] or not results["documents"][0]:
                return

            relevant_turns = []
            for doc, dist, meta in zip(
                results["documents"][0],
                results["distances"][0],
                results["metadatas"][0]
            ):
                # Filter by distance threshold (distance < 15.0 for squared L2 space)
                if dist < 15.0:
                    relevant_turns.append({
                        "role": meta.get("role", ""),
                        "content": doc,
                        "timestamp": meta.get("timestamp", "")
                    })

            if not relevant_turns:
                logger.info("Lazy load: no semantically relevant history found.")
                return

            # Sort by timestamp (oldest first)
            relevant_turns.sort(key=lambda x: x["timestamp"])

            # Prepend to the active buffer
            self._conversation_buffer = relevant_turns + self._conversation_buffer

            logger.info(
                f"Lazy load: injected {len(relevant_turns)} "
                f"semantically relevant turns from previous sessions."
            )

        except Exception as e:
            logger.debug(f"Lazy history load failed: {e}")

    def get_conversation_buffer(self, token_budget: int = None) -> List[str]:
        """
        Returns the conversation buffer restricted to a specific token budget.
        Retrieves turns from newest to oldest (LIFO) until the budget is depleted.
        """
        budget = token_budget or self._buffer_token_cap
        turns = list(reversed(self._conversation_buffer))  # Newest first

        selected = []
        used_tokens = 0

        for turn in turns:
            turn_tokens = self._estimate_tokens(turn["content"])
            if used_tokens + turn_tokens > budget:
                break
            selected.append(turn)
            used_tokens += turn_tokens

        # Re-sort to chronological order (oldest first) before returning
        selected.reverse()

        return [f"{m['role']}: {m['content']}" for m in selected]

    def clear_buffer(self):
        """Clears the in-memory conversation buffer (called on new session)."""
        self._conversation_buffer = []

    # ── Recall Methods ────────────────────────────────────────────────────────

    def recall_relevant(self, query: str, n: int = 5) -> MemoryContext:
        """
        Intelligent recall across all memory layers.
        Uses parallel queries for speed.
        """
        # Run all 3 searches in parallel using ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as executor:
            future_facts = executor.submit(self._search_collection, "semantic", query, 3)
            future_events = executor.submit(self._search_collection, "episodic", query, 3)
            future_prefs = executor.submit(self.recall_preferences)
            
            facts = future_facts.result()
            events = future_events.result()
            prefs = future_prefs.result()
        
        # Get conversation buffer (in-memory, instant)
        buffer = self.get_conversation_buffer()
        
        context_summary = self._build_memory_context(facts, events, prefs)
        
        return MemoryContext(
            facts=facts,
            preferences=prefs,
            recent_events=events,
            conversation_buffer=buffer,
            context_summary=context_summary
        )

    def recall_preferences(self) -> dict:
        """
        Retrieves all user preferences as a dictionary.
        """
        collection = self.collections["preferences"]
        results = collection.get()
        
        prefs = {}
        if results["documents"]:
            for i, doc in enumerate(results["documents"]):
                key = results["metadatas"][i]["key"]
                prefs[key] = doc
        
        return prefs

    def recall_recent_events(self, event_type: str = None, days: int = 7) -> list:
        """
        Retrieves recent events, optionally filtered by type.
        """
        collection = self.collections["episodic"]
        since = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
        
        # Fetch more to ensure we have enough after filtering
        results = collection.get()
        if not results["documents"]:
            return []
            
        events = []
        for i in range(len(results["documents"])):
            meta = results["metadatas"][i]
            doc = results["documents"][i]
            
            # Filter by date in Python
            if meta.get("date") >= since:
                if not event_type or meta.get("event_type") == event_type:
                    events.append({"summary": doc, "metadata": meta})
        
        # Sort by timestamp descending
        events.sort(key=lambda x: x["metadata"].get("timestamp", ""), reverse=True)
        
        return events[:5]

    # ── Extraction & Maintenance ─────────────────────────────────────────────

    # Words that indicate no useful personal info to extract
    _SKIP_PATTERNS = {
        "مرحبا", "اهلا", "شكرا", "تمام", "اوك", "ok", "hi", "hello",
        "thanks", "thank you", "bye", "سلام", "صباح الخير", "مساء الخير",
        "نعم", "لا", "yes", "no", "ماشي", "حاضر", "طيب"
    }

    def extract_and_store(self, conversation: str, llm):
        """
        Uses LLM to extract facts, preferences, and events from a conversation.
        Skips short/trivial messages to save LLM calls.
        """
        # Smart filter: skip trivial conversations
        if self._is_trivial_conversation(conversation):
            logger.debug("Skipping extraction for trivial conversation.")
            return
        
        prompt = f"""/no_think
Extract info from this conversation as JSON ONLY:
{{"facts":[{{"key":"...","value":"...","category":"personal|professional|location|contact"}}],"preferences":[{{"key":"...","value":"..."}}],"events":[{{"type":"...","summary":"..."}}]}}
Rules: Only extract explicit info. If none, return empty lists. JSON ONLY.

{conversation}
"""
        
        try:
            from langchain_core.messages import HumanMessage
        except ImportError:
            try:
                from langchain.schema import HumanMessage
            except ImportError:
                logger.error("Could not import HumanMessage from langchain_core.messages or langchain.schema")
                return
        
        response = llm.invoke([HumanMessage(content=prompt)])
        
        try:
            content = response.content
            # Handle cases where content might be a list (some providers)
            if isinstance(content, list):
                parts = []
                for item in content:
                    if isinstance(item, dict):
                        parts.append(item.get("text") or item.get("content") or json.dumps(item))
                    else:
                        parts.append(str(item))
                content = "\n".join(parts)
            elif not isinstance(content, str):
                content = str(content)
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()
            
            # Find JSON in response
            import re
            json_match = re.search(r'\{.*\}', content, re.DOTALL)
            if json_match:
                content = json_match.group()
            
            extracted = json.loads(content)
            
            for fact in extracted.get("facts", []):
                if fact.get("key") and fact.get("value"):
                    self.store_fact(fact["key"], fact["value"], fact.get("category", "personal"))
            
            for pref in extracted.get("preferences", []):
                if pref.get("key") and pref.get("value"):
                    self.store_preference(pref["key"], pref["value"])
            
            for event in extracted.get("events", []):
                if event.get("summary"):
                    self.store_event(event.get("type", "general"), event["summary"], {})

            # Auto-sync critical facts to UserProfile JSON
            self._sync_to_user_profile(extracted.get("facts", []))
                
        except Exception as e:
            logger.warning(f"Memory extraction failed: {e}")

    def _sync_to_user_profile(self, facts: list):
        """Auto-sync extracted facts to the persistent UserProfile JSON.
        Maps common fact keys to profile fields so the profile stays up-to-date."""
        if not facts:
            return
        try:
            from agents.memory_agent.tools.user_profile import UserProfile
            profile_mgr = UserProfile()
            profile = profile_mgr.load()
            changed = False

            # Mapping: extracted key → profile field
            KEY_MAP = {
                "name": "name",
                "full_name": "full_name",
                "nickname": "nickname",
                "laqab": "nickname",
                "preferred_name": "nickname",
                "age": "age",
                "occupation": "occupation",
                "job": "occupation",
                "work": "occupation",
                "education": "education",
                "degree": "education",
                "university": "education",
                "location": "location",
                "city": "location",
                "country": "location",
                "health": "health_notes",
                "communication_style": "communication_style",
            }

            for fact in facts:
                key = (fact.get("key") or "").lower().strip().replace(" ", "_")
                value = fact.get("value", "")
                if not value:
                    continue

                profile_field = KEY_MAP.get(key)
                if profile_field:
                    current = profile.get(profile_field, "")
                    if not current or len(value) > len(str(current)):
                        profile[profile_field] = value
                        changed = True
                        logger.info(f"Profile auto-updated: {profile_field} = {value[:50]}")
                elif fact.get("category") in ("personal", "professional"):
                    # Store as custom fact if not a known field
                    custom = profile.get("custom_facts", [])
                    fact_str = f"{key}: {value}"
                    if fact_str not in custom and len(custom) < 20:
                        custom.append(fact_str)
                        profile["custom_facts"] = custom
                        changed = True

            if changed:
                profile_mgr.save(profile)
        except Exception as e:
            logger.debug(f"Profile auto-sync failed: {e}")

    def _is_trivial_conversation(self, conversation: str) -> bool:
        """Check if conversation is too short or trivial to extract from."""
        # Strip the "User:" and "Rafiq:" prefixes
        lines = conversation.strip().split("\n")
        total_words = 0
        for line in lines:
            # Remove role prefix
            if ":" in line:
                line = line.split(":", 1)[1].strip()
            total_words += len(line.split())
        
        # Too short
        if total_words < 8:
            return True
        
        # Check if user message is just a greeting/filler
        user_part = ""
        for line in lines:
            if line.lower().startswith("user:"):
                user_part = line.split(":", 1)[1].strip().lower()
                break
        
        if user_part in self._SKIP_PATTERNS:
            return True
        
        return False

    def cleanup_expired(self):
        """
        Deletes expired memory items based on TTL.
        """
        for key, config in COLLECTIONS.items():
            if config["ttl_days"] is None:
                continue
                
            collection = self.collections[key]
            cutoff = (datetime.utcnow() - timedelta(days=config["ttl_days"])).strftime("%Y-%m-%d")
            
            try:
                old_items = collection.get(where={"date": {"$lt": cutoff}})
                if old_items["ids"]:
                    collection.delete(ids=old_items["ids"])
                    logger.info(f"Deleted {len(old_items['ids'])} expired items from {key} memory.")
            except Exception as e:
                logger.debug(f"Cleanup skipped for {key}: {e}")

    def get_memory_stats(self) -> dict:
        """
        Returns stats for each memory layer.
        """
        stats = {}
        for key in self.collections:
            try:
                stats[key] = {
                    "count": self.collections[key].count(),
                    "ttl_days": COLLECTIONS[key]["ttl_days"],
                    "max_docs": COLLECTIONS[key]["max_docs"]
                }
            except:
                stats[key] = {"count": 0, "ttl_days": None, "max_docs": 0}
        stats["conversation_buffer"] = {
            "count": len(self._conversation_buffer),
            "max_turns": self._max_buffer_turns
        }
        return stats

    def _score_importance(self, text: str) -> int:
        """
        Score fact importance 1-5 using keyword heuristics.
        Zero LLM calls — runs in microseconds.

        5 = Critical personal info (name, job, health)
        4 = Strong preferences and recurring patterns
        3 = General interests and context
        2 = Minor mentions
        1 = Noise
        """
        text_lower = text.lower()

        critical_keywords = [
            "name", "age", "job", "work", "live", "health",
            "education", "degree", "family", "born",
            "occupation", "location", "city", "country",
            "graduate", "university", "disease", "condition",
            "mohamed", "nasser", "rafiq"
        ]
        if any(k in text_lower for k in critical_keywords):
            return 5

        strong_keywords = [
            "always", "prefer", "never", "important",
            "project", "skill", "language", "contact",
            "usually", "every", "habit", "goal", "team",
            "client", "deadline", "meeting", "schedule"
        ]
        if any(k in text_lower for k in strong_keywords):
            return 4

        general_keywords = [
            "like", "enjoy", "use", "tool", "interested",
            "topic", "read", "watch", "follow", "software",
            "framework", "library", "platform", "device"
        ]
        if any(k in text_lower for k in general_keywords):
            return 3

        word_count = len(text.split())
        if word_count >= 10:
            return 3
        if word_count >= 5:
            return 2
        return 1

    def recall_by_importance(self,
                              min_importance: int = 4,
                              n: int = 10) -> list:
        """
        Retrieve facts by importance threshold.
        Uses metadata filter — not vector similarity.
        Always returns most important facts regardless of query.
        """
        try:
            col = self.collections["semantic"]
            if col.count() == 0:
                return []

            results = col.get(
                where={"importance": {"$gte": min_importance}},
                include=["documents", "metadatas"],
                limit=n
            )

            facts = []
            docs = results.get("documents") or []
            metas = results.get("metadatas") or []

            for doc, meta in zip(docs, metas):
                facts.append({
                    "text": doc,
                    "importance": meta.get("importance", 3),
                    "key": meta.get("key", ""),
                    "source": meta.get("source", "")
                })

            facts.sort(
                key=lambda x: x["importance"],
                reverse=True
            )
            return facts[:n]

        except Exception as e:
            import logging
            logging.getLogger(__name__).error(
                f"recall_by_importance failed: {e}"
            )
            return []

    # ── Private Helpers ───────────────────────────────────────────────────────

    def _search_collection(self, key: str, query: str, n: int = 3) -> List[Any]:
        count = self.collections[key].count()
        if count == 0:
            return []
            
        include = ["documents", "metadatas", "distances"]
        results = self.collections[key].query(
            query_texts=[query],
            n_results=min(n, count),
            include=include
        )
        
        # Filter results by distance threshold to prevent garbage context
        # Lower distance = more similar. Default 0.6 as a safe cut-off.
        THRESHOLD = 0.6
        filtered_docs = []
        
        if results["documents"] and results["distances"]:
            docs = results["documents"][0]
            dists = results["distances"][0]
            metas = results["metadatas"][0] if results.get("metadatas") else [{} for _ in docs]
            
            for doc, dist, meta in zip(docs, dists, metas):
                if dist < THRESHOLD:
                    if key == "semantic":
                        # Return formatted dict for reranking
                        filtered_docs.append({
                            "text": doc,
                            "metadata": meta,
                            "distance": dist,
                            "importance": meta.get("importance", 3)
                        })
                    else:
                        filtered_docs.append(doc)
                else:
                    logger.debug(f"Memory: Ignored irrelevant result from {key} (dist={dist:.3f}): {doc[:30]}...")

        if key == "semantic":
            return self._rerank_by_importance_list(filtered_docs)
            
        return filtered_docs

    def _rerank_by_importance_list(self, filtered_items: list) -> list:
        """
        Re-rank pre-filtered items combining similarity + importance.
        Higher score is better.
        """
        items = []
        for item in filtered_items:
            # distance is 0 to 1 (0 is identical)
            dist = item.get("distance", 0.5)
            similarity = 1.0 - dist
            importance_val = item.get("importance", 3)
            importance_norm = importance_val / 5.0
            
            # Weighted average: 60% similarity, 40% importance
            final_score = similarity * 0.6 + importance_norm * 0.4
            
            items.append({
                "text": item["text"],
                "metadata": item["metadata"],
                "score": round(final_score, 3),
                "similarity": round(similarity, 3),
                "importance": importance_val
            })

        items.sort(key=lambda x: x["score"], reverse=True)
        return items

    def _smart_evict_working_memory(self, collection, max_docs: int = 50):
        """
        Evict working memory items by priority:
        1. Keep all items marked important=True in metadata
        2. Among non-important items, drop oldest first
        3. Never drop more than needed
        """
        all_items = collection.get(
            include=["documents", "metadatas", "ids"]
        )
        total = len(all_items["ids"])

        if total <= max_docs:
            return  # No eviction needed

        to_delete_count = total - max_docs

        # Separate important from non-important
        evictable = []

        for i, (doc_id, meta) in enumerate(
            zip(all_items["ids"], all_items["metadatas"])
        ):
            # Items with importance >= 4 or explicit important=True are kept
            if meta.get("important") or meta.get("importance", 1) >= 4:
                continue
            else:
                # Track with timestamp for sorting
                ts = meta.get("timestamp", "0")
                evictable.append((ts, doc_id))

        # Sort evictable by timestamp ascending (oldest first)
        evictable.sort(key=lambda x: x[0])

        # Delete oldest non-important items
        ids_to_delete = [
            doc_id for _, doc_id in evictable[:to_delete_count]
        ]

        if ids_to_delete:
            collection.delete(ids=ids_to_delete)
            logger.info(
                f"[Memory] Evicted {len(ids_to_delete)} old working memory items"
            )

    def _build_memory_context(
        self,
        semantic_results: list,
        episodic_results: list,
        preferences: dict,
        context_flags: dict = None
    ) -> str:
        """
        Build a structured memory context string respecting the token budget per layer.
        context_flags: Optional dict specifying which layers are active.
        """
        flags = context_flags or {
            "key_facts":  True,
            "semantic":   True,
            "prefs":      True,
            "documents":  False
        }

        sections = []

        # ── Layer 1: Critical facts (importance >= 4) ───────────────────────
        if flags.get("key_facts", True):
            critical = [r for r in semantic_results if r.get("importance", 0) >= 4]
            if critical:
                facts_text = "\n".join(f"- {r['text']}" for r in critical[:5])
                facts_text = self._truncate_to_budget(facts_text, self._BUDGET_KEY_FACTS)
                sections.append(f"=== KEY FACTS ===\n{facts_text}")

        # ── Layer 2: Preferences ───────────────────────────────────────────────
        if flags.get("prefs", True) and preferences:
            prefs_text = "\n".join(f"- {k}: {v}" for k, v in preferences.items())
            prefs_text = self._truncate_to_budget(prefs_text, self._BUDGET_PREFERENCES)
            sections.append(f"=== PREFERENCES ===\n{prefs_text}")

        # ── Layer 3: General semantic context (importance 1-3) ──────────────────
        if flags.get("semantic", True):
            general = [r for r in semantic_results if r.get("importance", 0) < 4]
            if general:
                context_text = "\n".join(f"- {r['text']}" for r in general[:5])
                context_text = self._truncate_to_budget(
                    context_text, self._BUDGET_SEMANTIC
                )
                sections.append(f"=== RELEVANT CONTEXT ===\n{context_text}")

        # ── Layer 4: Recent activity (Episodic) ───────────────────────────────
        if episodic_results:
            episodes_text = "\n".join(f"- {e}" for e in episodic_results[:3])
            sections.append(f"=== RECENT ACTIVITY ===\n{episodes_text}")

        if not sections:
            return ""

        full_context = (
            "=== RAFIQ MEMORY ===\n"
            + "\n\n".join(sections)
            + "\n=================="
        )

        # Final sanity check on total budget
        total_budget = (
            self._BUDGET_KEY_FACTS
            + self._BUDGET_SEMANTIC
            + self._BUDGET_PREFERENCES
            + self._BUDGET_DOCUMENTS
        )
        return self._truncate_to_budget(full_context, total_budget)

    def _build_context_summary(self, facts, prefs, events, buffer=None) -> str:
        parts = []
        if facts:
            parts.append("User Facts: " + " | ".join(facts))
        if prefs:
            prefs_str = " | ".join([f"{k}: {v}" for k, v in prefs.items()])
            parts.append("Preferences: " + prefs_str)
        if events:
            parts.append("Recent Events: " + " | ".join(events))
        if buffer:
            # Include last 3 turns max to keep context window small
            recent = buffer[-6:] if len(buffer) > 6 else buffer
            parts.append("Recent Conversation:\n" + "\n".join(recent))
        return "\n".join(parts) if parts else ""

    def _enforce_max_docs(self, collection_key: str):
        """
        Enforces the max_docs limit by deleting the oldest documents
        when the collection exceeds its configured maximum.
        """
        config = COLLECTIONS.get(collection_key)
        if not config or not config.get("max_docs"):
            return
        
        collection = self.collections[collection_key]
        count = collection.count()
        max_docs = config["max_docs"]
        
        if count <= max_docs:
            return
        
        # Need to delete (count - max_docs) oldest items
        excess = count - max_docs
        
        try:
            all_items = collection.get()
            if not all_items["ids"]:
                return
            
            # Sort by timestamp/created_at (oldest first)
            paired = list(zip(all_items["ids"], all_items["metadatas"]))
            paired.sort(key=lambda x: x[1].get("timestamp", x[1].get("created_at", x[1].get("updated_at", ""))))
            
            # Delete the oldest N items
            ids_to_delete = [p[0] for p in paired[:excess]]
            if ids_to_delete:
                collection.delete(ids=ids_to_delete)
                logger.info(f"Enforced max_docs: deleted {len(ids_to_delete)} oldest items from {collection_key}.")
        except Exception as e:
            logger.warning(f"Max docs enforcement failed for {collection_key}: {e}")
