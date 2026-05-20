
from fastapi import APIRouter
from services.memory.vector_store import MemoryService

router = APIRouter(prefix="/api/memory", tags=["memory"])
memory_svc = MemoryService()

@router.get("/stats")
async def api_memory_stats():
    return memory_svc.get_stats()

@router.post("/index")
async def index_document(data: dict):
    return memory_svc.index_document(data.get("filepath", ""), data.get("doc_name", ""))

@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str):
    return {"deleted": memory_svc.delete_document(doc_id)}
