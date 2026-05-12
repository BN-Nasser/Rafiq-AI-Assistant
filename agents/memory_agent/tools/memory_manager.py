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

    def __init__(self, client, embedding_function):
        self.client = client
        self.ef = embedding_function
        self.collections = {}
        self._init_collections()
        # In-memory conversation buffer (sliding window, last N turns)
        self._conversation_buffer: List[dict] = []
        self._max_buffer_turns = 15
        self._current_session_id = None

    def _check_session(self, session_id: str):
        """On session change: clear RAM buffer, then reload from SQLite."""
        if session_id and session_id != self._current_session_id:
            logger.info(f"Session changed from {self._current_session_id} to {session_id}. Loading history.")
            self.clear_buffer()
            self._current_session_id = session_id
            # Load previous turns from SQLite for this session
            try:
                history = conversation_store.load_session_history(session_id, max_turns=self._max_buffer_turns)
                if not history:
                    # New session — load last turns from the previous session for continuity
                    prev_id = conversation_store.get_last_session_id()
                    if prev_id and prev_id != session_id:
                        history = conversation_store.load_session_history(prev_id, max_turns=5)
                for turn in history:
                    self._conversation_buffer.append({
                        "role": turn["role"],
                        "content": turn["content"],
                        "timestamp": turn.get("timestamp", "")
                    })
                if history:
                    logger.info(f"Loaded {len(history)} turns from persistent store.")
            except Exception as e:
                logger.debug(f"History load skipped: {e}")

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
        Adds a message to the conversation buffer.
        Triple-write: RAM (instant) + SQLite (durable) + ChromaDB (searchable).
        """
        if not content or not content.strip():
            return

        now = datetime.utcnow().isoformat()

        # 1. RAM buffer (instant, for current session context)
        self._conversation_buffer.append({
            "role": role,
            "content": content,
            "timestamp": now
        })
        if len(self._conversation_buffer) > self._max_buffer_turns * 2:
            self._conversation_buffer = self._conversation_buffer[-(self._max_buffer_turns * 2):]

        # 2. SQLite (durable, survives restarts)
        try:
            session_id = self._current_session_id or "default_session"
            conversation_store.store_turn(session_id, role, content)
        except Exception as e:
            logger.debug(f"SQLite persist failed: {e}")

        # 3. ChromaDB working memory (searchable across sessions)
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
                    "importance": importance
                }
            )
            self._smart_evict_working_memory(collection, max_docs=50)
        except Exception as e:
            logger.debug(f"ChromaDB working persist skipped: {e}")

    def get_conversation_buffer(self) -> List[str]:
        """Returns the current conversation buffer as formatted strings."""
        return [f"{m['role']}: {m['content']}" for m in self._conversation_buffer]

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

    def _build_memory_context(self,
                             semantic_results: list,
                             episodic_results: list,
                             preferences: dict) -> str:
        """
        Build a structured memory context string for the LLM.
        Sections ordered by reliability and importance.
        """
        sections = []

        # Section 1: Critical user profile (importance 4-5)
        critical = [
            r for r in semantic_results
            if r.get("importance", 0) >= 4
        ]
        if critical:
            facts_text = "\n".join(
                f"- {r['text']}" for r in critical[:5]
            )
            sections.append(
                f"[معلومات أساسية عن المستخدم]\n{facts_text}"
            )

        # Section 2: Preferences
        if preferences:
            prefs_text = "\n".join(
                f"- {k}: {v}" for k, v in preferences.items()
            )
            sections.append(
                f"[تفضيلات المستخدم]\n{prefs_text}"
            )

        # Section 3: Relevant context (importance 1-3)
        general = [
            r for r in semantic_results
            if r.get("importance", 0) < 4
        ]
        if general:
            context_text = "\n".join(
                f"- {r['text']}" for r in general[:5]
            )
            sections.append(
                f"[سياق ذو صلة]\n{context_text}"
            )

        # Section 4: Recent activity
        if episodic_results:
            episodes_text = "\n".join(
                f"- {e}" for e in episodic_results[:3]
            )
            sections.append(
                f"[نشاط حديث]\n{episodes_text}"
            )

        if not sections:
            return ""

        return (
            "=== ذاكرة رافق ===\n"
            + "\n\n".join(sections)
            + "\n=================="
        )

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
