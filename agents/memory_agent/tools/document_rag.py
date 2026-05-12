import os
import hashlib
import logging
from datetime import datetime

class DocumentRAG:
    """
    Stores and retrieves content from uploaded documents.
    Supports: PDF, DOCX, XLSX, TXT, CSV, MD
    Documents persist in ChromaDB collection: rafiq_documents
    """

    COLLECTION_NAME = "rafiq_documents"
    CHUNK_SIZE = 500           # chars per chunk
    CHUNK_OVERLAP = 50         # overlap between chunks
    MAX_CHUNKS_PER_DOC = 100   # safety limit
    SUPPORTED_TYPES = [
        ".pdf", ".docx", ".txt", ".md",
        ".csv", ".xlsx", ".xls"
    ]

    def __init__(self, chroma_client):
        self.client = chroma_client
        self.collection = self.client.get_or_create_collection(
            self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"}
        )

    # ── INDEXING ─────────────────────────────────────────

    def index_file(self, filepath: str, doc_name: str = "") -> dict:
        """
        Parse file, chunk text, embed, store in ChromaDB.
        Returns: {doc_id, chunks_stored, doc_name}
        """
        ext = os.path.splitext(filepath)[1].lower()
        if ext not in self.SUPPORTED_TYPES:
            return {"error": f"Unsupported file type: {ext}"}

        # Generate unique doc_id from file content
        try:
            with open(filepath, 'rb') as f:
                doc_id = hashlib.md5(f.read()).hexdigest()[:12]
        except Exception as e:
            return {"error": f"Failed to read file: {e}"}

        # Check if already indexed
        existing = self.collection.get(
            where={"doc_id": doc_id}
        )
        if existing["ids"]:
            return {
                "doc_id": doc_id,
                "status": "already_indexed",
                "chunks": len(existing["ids"])
            }

        # Extract text
        text = self._extract_text(filepath, ext)
        if not text or len(text.strip()) < 50:
            return {"error": "Could not extract text or text too short"}

        # Chunk text
        chunks = self._chunk_text(text)
        chunks = chunks[:self.MAX_CHUNKS_PER_DOC]

        if not doc_name:
            doc_name = os.path.basename(filepath)

        # Store chunks
        ids = []
        documents = []
        metadatas = []

        for i, chunk in enumerate(chunks):
            chunk_id = f"{doc_id}_chunk_{i}"
            ids.append(chunk_id)
            documents.append(chunk)
            metadatas.append({
                "doc_id": doc_id,
                "doc_name": doc_name,
                "chunk_index": i,
                "total_chunks": len(chunks),
                "filepath": filepath,
                "indexed_at": datetime.now().isoformat(),
                "file_type": ext
            })

        self.collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )

        return {
            "doc_id": doc_id,
            "doc_name": doc_name,
            "chunks_stored": len(chunks),
            "status": "indexed"
        }

    def _extract_text(self, filepath: str, ext: str) -> str:
        """Extract raw text from different file types."""
        try:
            if ext == ".txt" or ext == ".md":
                with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()

            elif ext == ".pdf":
                import pdfplumber
                text = ""
                with pdfplumber.open(filepath) as pdf:
                    for page in pdf.pages:
                        text += (page.extract_text() or "") + "\n"
                return text

            elif ext == ".docx":
                from docx import Document
                doc = Document(filepath)
                return "\n".join(p.text for p in doc.paragraphs)

            elif ext in (".xlsx", ".xls"):
                import pandas as pd
                df = pd.read_excel(filepath)
                return df.to_string(index=False)

            elif ext == ".csv":
                import pandas as pd
                df = pd.read_csv(filepath, encoding='utf-8', errors='ignore')
                return df.to_string(index=False)

        except Exception as e:
            logging.getLogger(__name__).error(f"Text extraction failed for {filepath}: {e}")
        return ""

    def _chunk_text(self, text: str) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        text = text.strip()

        while start < len(text):
            end = start + self.CHUNK_SIZE
            chunk = text[start:end]

            # Try to break at sentence boundary
            if end < len(text):
                last_period = max(
                    chunk.rfind('. '),
                    chunk.rfind('.\n'),
                    chunk.rfind('! '),
                    chunk.rfind('? '),
                    chunk.rfind('\n\n')
                )
                if last_period > self.CHUNK_SIZE * 0.5:
                    chunk = chunk[:last_period + 1]
                    end = start + last_period + 1

            if chunk.strip():
                chunks.append(chunk.strip())

            start = end - self.CHUNK_OVERLAP

        return chunks

    # ── RETRIEVAL ────────────────────────────────────────

    def search(self, query: str, n_results: int = 5, doc_id: str = None) -> list[dict]:
        """
        Search documents by semantic similarity.
        Optionally filter by specific doc_id.
        Returns ranked list of relevant chunks.
        """
        if self.collection.count() == 0:
            return []

        where_filter = {}
        if doc_id:
            where_filter = {"doc_id": doc_id}

        try:
            kwargs = {
                "query_texts": [query],
                "n_results": min(n_results, self.collection.count()),
                "include": ["documents", "metadatas", "distances"]
            }
            if where_filter:
                kwargs["where"] = where_filter

            results = self.collection.query(**kwargs)

            chunks = []
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0]
            ):
                similarity = round(1.0 - dist, 3)
                if similarity > 0.3:  # relevance threshold
                    chunks.append({
                        "text": doc,
                        "doc_name": meta.get("doc_name", "Unknown"),
                        "doc_id": meta.get("doc_id"),
                        "chunk_index": meta.get("chunk_index", 0),
                        "similarity": similarity,
                        "file_type": meta.get("file_type", "")
                    })

            chunks.sort(key=lambda x: x["similarity"], reverse=True)
            return chunks

        except Exception as e:
            logging.getLogger(__name__).error(f"DocumentRAG search failed: {e}")
            return []

    # ── MANAGEMENT ───────────────────────────────────────

    def list_documents(self) -> list[dict]:
        """List all indexed documents with metadata."""
        if self.collection.count() == 0:
            return []

        all_meta = self.collection.get(
            include=["metadatas"]
        )["metadatas"]

        docs = {}
        for meta in all_meta:
            doc_id = meta.get("doc_id")
            if doc_id not in docs:
                docs[doc_id] = {
                    "doc_id": doc_id,
                    "doc_name": meta.get("doc_name"),
                    "file_type": meta.get("file_type"),
                    "indexed_at": meta.get("indexed_at"),
                    "chunks": 0
                }
            docs[doc_id]["chunks"] += 1

        return list(docs.values())

    def delete_document(self, doc_id: str) -> bool:
        """Remove all chunks of a document."""
        try:
            self.collection.delete(
                where={"doc_id": doc_id}
            )
            return True
        except Exception:
            return False
