import uuid

import chromadb
from sentence_transformers import SentenceTransformer

from config.settings import CHROMA_DB_PATH

from chromadb.config import Settings

class FileMemoryTool:
    def __init__(self):
        self.client = chromadb.PersistentClient(
            path="./data/memory",
            settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(name="rafiq_files")
        from utils.helpers import get_sentence_transformer
        self.model = get_sentence_transformer()

    def save(self, file_name: str, content: str) -> str:
        doc_id = str(uuid.uuid4())
        text = (content or "").strip()
        if not text:
            text = "empty"
        embedding = self.model.encode([text], normalize_embeddings=True).tolist()
        self.collection.add(
            ids=[doc_id],
            documents=[text],
            metadatas=[{"file_name": file_name}],
            embeddings=embedding,
        )
        return doc_id

    def search(self, query: str, n_results: int = 3) -> list:
        text = (query or "").strip()
        if not text:
            return []
        embedding = self.model.encode([text], normalize_embeddings=True).tolist()
        result = self.collection.query(query_embeddings=embedding, n_results=n_results)
        ids = result.get("ids", [[]])[0]
        docs = result.get("documents", [[]])[0]
        metas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        rows = []
        for i in range(len(ids)):
            rows.append(
                {
                    "id": ids[i],
                    "content": docs[i],
                    "file_name": (metas[i] or {}).get("file_name", ""),
                    "score": 1 - float(distances[i]) if i < len(distances) else 0.0,
                }
            )
        return rows