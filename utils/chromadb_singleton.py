"""
utils/chromadb_singleton.py — Unified ChromaDB client for all Rafiq subsystems.
Prevents duplicate PersistentClient instances and potential file-locking conflicts.
"""

import chromadb
from chromadb.config import Settings
import logging

logger = logging.getLogger(__name__)

_client = None

def get_chroma_client(path: str = "./data/memory") -> chromadb.ClientAPI:
    """
    Returns a shared ChromaDB PersistentClient singleton.
    All subsystems (MemoryAgent, SkillManager, DocumentRAG) should use this.
    """
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(
            path=path,
            settings=Settings(anonymized_telemetry=False)
        )
        logger.info(f"[ChromaDB] Singleton client initialized at '{path}'")
    return _client


def reset_client():
    """Reset the singleton (useful for testing)."""
    global _client
    _client = None
