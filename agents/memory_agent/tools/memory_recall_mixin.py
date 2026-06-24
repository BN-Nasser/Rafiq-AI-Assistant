import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from agents.memory_agent.tools.memory_types import MemoryContext

logger = logging.getLogger(__name__)


class MemoryRecallMixin:
    def recall_relevant(self, query: str, n: int = 5) -> MemoryContext:
        with ThreadPoolExecutor(max_workers=3) as executor:
            future_facts = executor.submit(self._search_collection, "semantic", query, 3)
            future_events = executor.submit(self._search_collection, "episodic", query, 3)
            future_prefs = executor.submit(self.recall_preferences)

            facts = future_facts.result()
            events = future_events.result()
            prefs = future_prefs.result()

        buffer = self.get_conversation_buffer()
        context_summary = self._build_memory_context(facts, events, prefs)
        return MemoryContext(
            facts=facts,
            preferences=prefs,
            recent_events=events,
            conversation_buffer=buffer,
            context_summary=context_summary,
        )

    def recall_preferences(self) -> dict:
        collection = self.collections["preferences"]
        results = collection.get()
        prefs = {}
        if results["documents"]:
            for i, doc in enumerate(results["documents"]):
                key = results["metadatas"][i]["key"]
                prefs[key] = doc
        return prefs

    def recall_recent_events(self, event_type: str = None, days: int = 7) -> list:
        collection = self.collections["episodic"]
        since = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
        results = collection.get()
        if not results["documents"]:
            return []

        events = []
        for i in range(len(results["documents"])):
            meta = results["metadatas"][i]
            doc = results["documents"][i]
            if meta.get("date") >= since:
                if not event_type or meta.get("event_type") == event_type:
                    events.append({"summary": doc, "metadata": meta})

        events.sort(key=lambda x: x["metadata"].get("timestamp", ""), reverse=True)
        return events[:5]

    def recall_by_importance(self, min_importance: int = 4, n: int = 10) -> list:
        try:
            col = self.collections["semantic"]
            if col.count() == 0:
                return []

            results = col.get(where={"importance": {"$gte": min_importance}}, include=["documents", "metadatas"], limit=n)
            facts = []
            docs = results.get("documents") or []
            metas = results.get("metadatas") or []
            for doc, meta in zip(docs, metas):
                facts.append({
                    "text": doc,
                    "importance": meta.get("importance", 3),
                    "key": meta.get("key", ""),
                    "source": meta.get("source", ""),
                })

            facts.sort(key=lambda x: x["importance"], reverse=True)
            return facts[:n]
        except Exception as e:
            logging.getLogger(__name__).error(f"recall_by_importance failed: {e}")
            return []

    def _search_collection(self, key: str, query: str, n: int = 3):
        count = self.collections[key].count()
        if count == 0:
            return []

        results = self.collections[key].query(query_texts=[query], n_results=min(n, count), include=["documents", "metadatas", "distances"])
        threshold = 0.6
        filtered_docs = []

        if results["documents"] and results["distances"]:
            docs = results["documents"][0]
            dists = results["distances"][0]
            metas = results["metadatas"][0] if results.get("metadatas") else [{} for _ in docs]

            for doc, dist, meta in zip(docs, dists, metas):
                if dist < threshold:
                    if key == "semantic":
                        filtered_docs.append({
                            "text": doc,
                            "metadata": meta,
                            "distance": dist,
                            "importance": meta.get("importance", 3),
                        })
                    else:
                        filtered_docs.append(doc)
                else:
                    logger.debug(f"Memory: Ignored irrelevant result from {key} (dist={dist:.3f}): {doc[:30]}...")

        if key == "semantic":
            return self._rerank_by_importance_list(filtered_docs)
        return filtered_docs

    def _rerank_by_importance_list(self, filtered_items: list) -> list:
        items = []
        for item in filtered_items:
            dist = item.get("distance", 0.5)
            similarity = 1.0 - dist
            importance_val = item.get("importance", 3)
            importance_norm = importance_val / 5.0
            final_score = similarity * 0.6 + importance_norm * 0.4
            items.append({
                "text": item["text"],
                "metadata": item["metadata"],
                "score": round(final_score, 3),
                "similarity": round(similarity, 3),
                "importance": importance_val,
            })

        items.sort(key=lambda x: x["score"], reverse=True)
        return items

    def _smart_evict_working_memory(self, collection, max_docs: int = 50):
        all_items = collection.get(include=["documents", "metadatas", "ids"])
        total = len(all_items["ids"])
        if total <= max_docs:
            return

        to_delete_count = total - max_docs
        evictable = []
        for doc_id, meta in zip(all_items["ids"], all_items["metadatas"]):
            if meta.get("important") or meta.get("importance", 1) >= 4:
                continue
            evictable.append((meta.get("timestamp", "0"), doc_id))

        evictable.sort(key=lambda x: x[0])
        ids_to_delete = [doc_id for _, doc_id in evictable[:to_delete_count]]
        if ids_to_delete:
            collection.delete(ids=ids_to_delete)
            logger.info(f"[Memory] Evicted {len(ids_to_delete)} old working memory items")

    def _build_memory_context(self, semantic_results: list, episodic_results: list, preferences: dict, context_flags: dict = None) -> str:
        flags = context_flags or {"key_facts": True, "semantic": True, "prefs": True, "documents": False}
        sections = []

        if flags.get("key_facts", True):
            critical = [r for r in semantic_results if r.get("importance", 0) >= 4]
            if critical:
                facts_text = "\n".join(f"- {r['text']}" for r in critical[:5])
                facts_text = self._truncate_to_budget(facts_text, self._BUDGET_KEY_FACTS)
                sections.append(f"=== KEY FACTS ===\n{facts_text}")

        if flags.get("prefs", True) and preferences:
            prefs_text = "\n".join(f"- {k}: {v}" for k, v in preferences.items())
            prefs_text = self._truncate_to_budget(prefs_text, self._BUDGET_PREFERENCES)
            sections.append(f"=== PREFERENCES ===\n{prefs_text}")

        if flags.get("semantic", True):
            general = [r for r in semantic_results if r.get("importance", 0) < 4]
            if general:
                context_text = "\n".join(f"- {r['text']}" for r in general[:5])
                context_text = self._truncate_to_budget(context_text, self._BUDGET_SEMANTIC)
                sections.append(f"=== RELEVANT CONTEXT ===\n{context_text}")

        if episodic_results:
            episodes_text = "\n".join(f"- {e}" for e in episodic_results[:3])
            sections.append(f"=== RECENT ACTIVITY ===\n{episodes_text}")

        if not sections:
            return ""

        full_context = "=== RAFIQ MEMORY ===\n" + "\n\n".join(sections) + "\n=================="
        total_budget = self._BUDGET_KEY_FACTS + self._BUDGET_SEMANTIC + self._BUDGET_PREFERENCES + self._BUDGET_DOCUMENTS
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
            recent = buffer[-6:] if len(buffer) > 6 else buffer
            parts.append("Recent Conversation:\n" + "\n".join(recent))
        return "\n".join(parts) if parts else ""