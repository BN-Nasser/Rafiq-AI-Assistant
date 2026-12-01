
import chromadb
import os
from agents.memory_agent.tools.user_profile import UserProfile
from agents.memory_agent.tools.document_rag import DocumentRAG

class MemoryService:
    def __init__(self, path="data/memory"):
        self.path = path
        from utils.chromadb_singleton import get_chroma_client
        self.client = get_chroma_client(path)

    def get_stats(self):
        stats = {"collections": {}, "profile": {}}
        for col in self.client.list_collections():
            c = self.client.get_collection(col.name)
            stats["collections"][col.name] = {"count": c.count()}
        stats["profile"] = UserProfile().load()
        return stats

    def index_document(self, filepath: str, doc_name: str = ""):
        if not os.path.exists(filepath):
            return {"error": "File not found"}
        rag = DocumentRAG(self.client)
        return rag.index_file(filepath, doc_name)

    def delete_document(self, doc_id: str):
        rag = DocumentRAG(self.client)
        return rag.delete_document(doc_id)
