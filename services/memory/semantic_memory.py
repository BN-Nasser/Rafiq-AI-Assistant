import chromadb
from chromadb.utils import embedding_functions
import os

class SemanticMemory:
    def __init__(self):
        # Using PersistentClient for local data as per existing rafiq setup
        # but could be HttpClient if Chroma is a separate container
        from utils.chromadb_singleton import get_chroma_client
        self.client = get_chroma_client("./data/memory")
        self.ef = embedding_functions.DefaultEmbeddingFunction()
        self.collection = self.client.get_or_create_collection(
            name="rafiq_semantic_memory",
            embedding_function=self.ef
        )
    
    def save_message(self, message_id: str, content: str, metadata: dict):
        """Save a message into Chroma for later semantic search."""
        self.collection.add(
            documents=[content],
            ids=[message_id],
            metadatas=[metadata]
        )
    
    def search_similar(self, query: str, user_id: str, n_results: int = 5):
        """Search for semantically similar conversations."""
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where={"user_id": user_id}
        )
        return results

semantic_memory = SemanticMemory()
