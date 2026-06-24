import logging
from datetime import datetime, timedelta

from agents.memory_agent.tools.collections import COLLECTIONS

logger = logging.getLogger(__name__)


class MemoryMaintenanceMixin:
    def cleanup_expired(self):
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
        stats = {}
        for key in self.collections:
            try:
                stats[key] = {
                    "count": self.collections[key].count(),
                    "ttl_days": COLLECTIONS[key]["ttl_days"],
                    "max_docs": COLLECTIONS[key]["max_docs"],
                }
            except Exception:
                stats[key] = {"count": 0, "ttl_days": None, "max_docs": 0}

        stats["conversation_buffer"] = {
            "count": len(self._conversation_buffer),
            "max_turns": self._max_buffer_turns,
        }
        return stats