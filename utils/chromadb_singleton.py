"""
utils/chromadb_singleton.py — Unified ChromaDB client for all Rafiq subsystems.

One PersistentClient per storage path. Opening the same path twice with
different settings makes ChromaDB raise an error, so every part of Rafiq
should call get_chroma_client() instead of chromadb.PersistentClient().
"""

import os
import chromadb
from chromadb.config import Settings
import logging

logger = logging.getLogger(__name__)

_clients: dict = {}


def get_chroma_client(path: str = "./data/memory") -> chromadb.ClientAPI:
    """
    Returns the shared ChromaDB PersistentClient for `path`.
    The same path always gives the same client; a new path gets its own client.
    """
    key = os.path.abspath(path)
    client = _clients.get(key)
    if client is None:
        client = chromadb.PersistentClient(
            path=path,
            settings=Settings(anonymized_telemetry=False)
        )
        _clients[key] = client
        logger.info(f"[ChromaDB] Shared client initialized at '{path}'")
    return client


def reset_client():
    """Forget all shared clients (useful for testing)."""
    _clients.clear()
