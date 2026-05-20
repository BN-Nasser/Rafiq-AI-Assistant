import chromadb
from chromadb.config import Settings
from typing import Dict, Any, Optional

# Multi-layer Memory Collections Configuration
COLLECTIONS = {
    "semantic": {
        "name": "rafiq_semantic",
        "description": "Fixed facts about the user",
        "ttl_days": None,          # Never expires
        "max_docs": 500
    },
    "episodic": {
        "name": "rafiq_episodic",
        "description": "Events and executed tasks",
        "ttl_days": 30,            # Expire after 30 days
        "max_docs": 1000
    },
    "preferences": {
        "name": "rafiq_preferences",
        "description": "User preferences and settings",
        "ttl_days": None,
        "max_docs": 100
    },
    "working": {
        "name": "rafiq_working",
        "description": "Current conversation context",
        "ttl_days": 1,             # Clear daily
        "max_docs": 50
    }
}

def get_or_create_collection(client: chromadb.PersistentClient, collection_key: str):
    """
    Retrieves or creates a ChromaDB collection based on the central COLLECTIONS config.
    """
    if collection_key not in COLLECTIONS:
        raise ValueError(f"Invalid collection key: {collection_key}")
        
    config = COLLECTIONS[collection_key]
    
    return client.get_or_create_collection(
        name=config["name"],
        metadata={
            "description": config["description"],
            "ttl_days": str(config["ttl_days"]) if config["ttl_days"] else "None",
            "max_docs": config["max_docs"]
        }
    )
