import os
import logging
from datetime import datetime
from uuid import uuid4

from agents.memory_agent.tools.collections import COLLECTIONS

logger = logging.getLogger(__name__)


class MemoryStorageMixin:
    def store_fact(self, key: str, value: str, category: str, user_id: str = "default_user", source: str = "conversation"):
        collection = self.collections["semantic"]
        key = key.lower().strip().replace(" ", "_")

        existing_by_key = collection.get(where={"key": key})
        target_id = None
        if existing_by_key["ids"]:
            target_id = existing_by_key["ids"][0]
        else:
            similar = collection.query(query_texts=[value], n_results=1)
            dedup_distance_threshold = 0.15
            if similar["distances"] and similar["distances"][0] and similar["distances"][0][0] < dedup_distance_threshold:
                logger.debug(f"Duplicate fact skipped (distance={similar['distances'][0][0]:.3f}): {value[:50]}")
                return
            target_id = None

        importance = self._score_importance(value)
        metadata = {
            "user_id": user_id or "default_user",
            "importance": importance,
            "key": key or "",
            "category": category,
            "source": source or "conversation",
            "updated_at": datetime.utcnow().isoformat(),
        }

        if target_id:
            collection.update(ids=[target_id], documents=[value], metadatas=[metadata])
        else:
            metadata["created_at"] = datetime.utcnow().isoformat()
            collection.add(
                ids=[f"fact_{key}_{uuid4().hex[:8]}"],
                documents=[value],
                metadatas=[metadata],
            )
            self._enforce_max_docs("semantic")

    def store_event(self, event_type: str, summary: str, metadata: dict):
        collection = self.collections["episodic"]
        collection.add(
            ids=[f"event_{uuid4().hex}"],
            documents=[summary],
            metadatas={
                "event_type": event_type,
                "timestamp": datetime.utcnow().isoformat(),
                "date": datetime.utcnow().strftime("%Y-%m-%d"),
                **metadata,
            },
        )
        self._enforce_max_docs("episodic")

    def store_preference(self, key: str, value: str):
        collection = self.collections["preferences"]
        key = key.lower().strip().replace(" ", "_")
        existing = collection.get(where={"key": key})

        metadata = {
            "key": key,
            "updated_at": datetime.utcnow().isoformat(),
        }

        if existing["ids"]:
            collection.update(ids=existing["ids"][0], documents=[value], metadatas=[metadata])
        else:
            metadata["created_at"] = datetime.utcnow().isoformat()
            collection.add(
                ids=[f"pref_{key}_{uuid4().hex[:8]}"],
                documents=[value],
                metadatas=[metadata],
            )
            self._enforce_max_docs("preferences")

    def _score_importance(self, text: str) -> int:
        text_lower = text.lower()

        critical_keywords = [
            "name", "age", "job", "work", "live", "health",
            "education", "degree", "family", "born",
            "occupation", "location", "city", "country",
            "graduate", "university", "disease", "condition",
            "rafiq",
        ] + [k.strip().lower() for k in os.getenv("OWNER_KEYWORDS", "").split(",") if k.strip()]
        if any(k in text_lower for k in critical_keywords):
            return 5

        strong_keywords = [
            "always", "prefer", "never", "important",
            "project", "skill", "language", "contact",
            "usually", "every", "habit", "goal", "team",
            "client", "deadline", "meeting", "schedule",
        ]
        if any(k in text_lower for k in strong_keywords):
            return 4

        general_keywords = [
            "like", "enjoy", "use", "tool", "interested",
            "topic", "read", "watch", "follow", "software",
            "framework", "library", "platform", "device",
        ]
        if any(k in text_lower for k in general_keywords):
            return 3

        word_count = len(text.split())
        if word_count >= 10:
            return 3
        if word_count >= 5:
            return 2
        return 1

    def _enforce_max_docs(self, collection_key: str):
        config = COLLECTIONS.get(collection_key)
        if not config or not config.get("max_docs"):
            return

        collection = self.collections[collection_key]
        count = collection.count()
        max_docs = config["max_docs"]
        if count <= max_docs:
            return

        excess = count - max_docs
        try:
            all_items = collection.get()
            if not all_items["ids"]:
                return

            paired = list(zip(all_items["ids"], all_items["metadatas"]))
            paired.sort(key=lambda x: x[1].get("timestamp", x[1].get("created_at", x[1].get("updated_at", ""))))

            ids_to_delete = [p[0] for p in paired[:excess]]
            if ids_to_delete:
                collection.delete(ids=ids_to_delete)
                logger.info(f"Enforced max_docs: deleted {len(ids_to_delete)} oldest items from {collection_key}.")
        except Exception as e:
            logger.warning(f"Max docs enforcement failed for {collection_key}: {e}")
