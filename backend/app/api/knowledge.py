import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, Query

from app.core.security import get_current_user, require_approved_staff
from app.models.schemas import KnowledgeSourceCreateRequest
from app.services.rag import knowledge_engine
from app.services.store import store

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/search")
async def search_knowledge(q: str = Query(..., min_length=1), top_k: int = 4):
    results = knowledge_engine.retrieve(q, top_k=top_k)
    return {"query": q, "results": results}


@router.get("/sources")
async def list_sources():
    return {"sources": knowledge_engine.sources}


@router.post("/sources")
async def add_knowledge_source(
    payload: KnowledgeSourceCreateRequest,
    staff_or_admin: Dict[str, Any] = Depends(require_approved_staff),
):
    new_src = {
        "id": f"src-custom-{uuid.uuid4().hex[:8]}",
        "service_key": payload.service_key,
        "title": payload.title,
        "authority": payload.authority,
        "official_url": payload.official_url,
        "category": payload.category,
        "last_verified_date": payload.last_verified_date,
        "conditions_exceptions": payload.conditions_exceptions,
        "is_sample_demo": payload.is_sample_demo,
        "chunks": payload.chunks,
    }
    created = knowledge_engine.add_source(new_src)
    store.log_audit(staff_or_admin["id"], "knowledge_source_added", "source_registry", created["id"])
    return {"source": created}
