import logging
from datetime import datetime
from uuid import uuid4

logger = logging.getLogger(__name__)


class MemoryBufferMixin:
    def add_to_buffer(self, role: str, content: str):
        if not content or not content.strip():
            return

        if not self._should_keep_in_buffer(role, content):
            logger.debug(f"Buffer: skipped trivial message ({len(content.split())} words).")
            self._persist_turn_to_stores(role, content)
            return

        now = datetime.utcnow().isoformat()
        self._conversation_buffer.append({"role": role, "content": content, "timestamp": now})
        self._persist_turn_to_stores(role, content)
        self._check_buffer_limits()

    def _should_keep_in_buffer(self, role: str, content: str) -> bool:
        word_count = len(content.split())
        if word_count < 4:
            return False
        if role in ("assistant", "Rafiq") and word_count < 8:
            return False
        return self._score_importance(content) >= 2

    def _persist_turn_to_stores(self, role: str, content: str):
        now = datetime.utcnow().isoformat()
        try:
            session_id = self._current_session_id or "default_session"
            from agents.memory_agent.tools import conversation_store

            conversation_store.store_turn(session_id, role, content)
        except Exception as e:
            logger.debug(f"SQLite persist failed: {e}")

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
                    "session_id": self._current_session_id or "default",
                },
            )
            self._smart_evict_working_memory(collection, max_docs=50)
        except Exception as e:
            logger.debug(f"ChromaDB working persist skipped: {e}")

    def _check_buffer_limits(self):
        over_count = len(self._conversation_buffer) > self._max_buffer_turns
        buffer_text = " ".join(t["content"] for t in self._conversation_buffer)
        over_tokens = self._estimate_tokens(buffer_text) > self._buffer_token_cap

        if over_count or over_tokens:
            logger.info(
                f"Buffer limit reached (turns={len(self._conversation_buffer)}, tokens≈{self._estimate_tokens(buffer_text)}). Compressing..."
            )
            self._compress_buffer()

    def _compress_buffer(self):
        if len(self._conversation_buffer) < 10:
            self._conversation_buffer = self._conversation_buffer[-8:]
            return

        old_turns = self._conversation_buffer[:10]
        keep_turns = self._conversation_buffer[10:]
        old_text = "\n".join(f"{t['role']}: {t['content']}" for t in old_turns)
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

            if not getattr(self, "_llm", None):
                raise ValueError("No LLM available for compression")

            response = self._llm.invoke([HumanMessage(content=prompt)])
            content = response.content
            if isinstance(content, list):
                content = " ".join(i.get("text", "") if isinstance(i, dict) else str(i) for i in content)

            import json
            import re

            match = re.search(r"\{.*?\}", content, re.DOTALL)
            if not match:
                raise ValueError("No JSON in LLM response")

            result = json.loads(match.group())
            summary = result.get("summary", "").strip()
            if not summary:
                raise ValueError("Empty summary")

            summary_turn = {
                "role": "System",
                "content": f"[Summary of previous conversation]: {summary}",
                "timestamp": old_turns[-1]["timestamp"],
            }
            self._conversation_buffer = [summary_turn] + keep_turns
            logger.info(f"Buffer compressed: 10 turns -> 1 summary turn. Buffer size now: {len(self._conversation_buffer)}")
        except Exception as e:
            logger.warning(f"Buffer compression failed ({e}). Falling back to trim.")
            self._conversation_buffer = self._conversation_buffer[-10:]

    def _classify_context_dependency(self, user_message: str) -> bool:
        if not getattr(self, "_llm", None):
            return False

        prompt = f"""/no_think
User sent this message at the START of a NEW chat session:
"{user_message}"

Does this message REQUIRE knowing what was said in a PREVIOUS conversation to be answered correctly?

JSON only: {{"depends_on_history": true}} or {{"depends_on_history": false}}"""

        try:
            from langchain_core.messages import HumanMessage
            import json
            import re

            response = self._llm.invoke([HumanMessage(content=prompt)])
            content = response.content
            if isinstance(content, list):
                content = " ".join(i.get("text", "") if isinstance(i, dict) else str(i) for i in content)

            match = re.search(r"\{.*?\}", content, re.DOTALL)
            if match:
                result = json.loads(match.group())
                decision = bool(result.get("depends_on_history", False))
                logger.info(f"Context classification: {'depends on history' if decision else 'fresh topic'}")
                return decision
        except Exception as e:
            logger.debug(f"Context classification failed: {e}")

        return False

    def lazy_load_previous_session(self, user_message: str):
        if getattr(self, "_prev_session_loaded", False):
            return

        self._prev_session_loaded = True
        if not self._classify_context_dependency(user_message):
            logger.info("Lazy load: fresh topic — no previous history needed.")
            return

        logger.info("Lazy load: context dependency detected — searching relevant history.")
        try:
            collection = self.collections["working"]
            if collection.count() == 0:
                return

            results = collection.query(
                query_texts=[user_message],
                n_results=8,
                where={"session_id": {"$ne": self._current_session_id or "default"}},
                include=["documents", "metadatas", "distances"],
            )

            if not results["documents"] or not results["documents"][0]:
                return

            relevant_turns = []
            for doc, dist, meta in zip(results["documents"][0], results["distances"][0], results["metadatas"][0]):
                if dist < 15.0:
                    relevant_turns.append({
                        "role": meta.get("role", ""),
                        "content": doc,
                        "timestamp": meta.get("timestamp", ""),
                    })

            if not relevant_turns:
                logger.info("Lazy load: no semantically relevant history found.")
                return

            relevant_turns.sort(key=lambda x: x["timestamp"])
            self._conversation_buffer = relevant_turns + self._conversation_buffer
            logger.info(f"Lazy load: injected {len(relevant_turns)} semantically relevant turns from previous sessions.")
        except Exception as e:
            logger.debug(f"Lazy history load failed: {e}")

    def get_conversation_buffer(self, token_budget: int = None):
        budget = token_budget or self._buffer_token_cap
        turns = list(reversed(self._conversation_buffer))
        selected = []
        used_tokens = 0

        for turn in turns:
            turn_tokens = self._estimate_tokens(turn["content"])
            if used_tokens + turn_tokens > budget:
                break
            selected.append(turn)
            used_tokens += turn_tokens

        selected.reverse()
        return [f"{m['role']}: {m['content']}" for m in selected]
