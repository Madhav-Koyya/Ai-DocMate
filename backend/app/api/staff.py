from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import require_approved_staff
from app.models.schemas import StaffGuidanceSessionRequest
from app.services.ai_engine import generate_assistant_reply
from app.services.rag import knowledge_engine
from app.services.store import store

router = APIRouter(prefix="/api/staff", tags=["staff"])


@router.get("/overview")
async def staff_overview(staff: Dict[str, Any] = Depends(require_approved_staff)):
    staff_profile = store.get_staff_profile(staff["id"])
    consented_cases = store.list_consented_applications_for_staff(staff["id"])
    recent_logs = store.list_audit_logs(staff["id"], limit=15)
    return {
        "staff_profile": staff_profile,
        "consented_cases": consented_cases,
        "recent_activity": recent_logs,
        "official_sources_count": len(knowledge_engine.sources),
    }


@router.post("/guidance")
async def staff_guidance_session(
    payload: StaffGuidanceSessionRequest,
    staff: Dict[str, Any] = Depends(require_approved_staff),
):
    docs = []
    if payload.application_id:
        if not store.has_active_consent(staff["id"], payload.application_id):
            raise HTTPException(
                status_code=403,
                detail="Citizen consent is required before accessing application documents.",
            )
        app = store.get_application(payload.application_id)
        if app:
            docs = store.list_documents(app["user_id"])

    ai_res = await generate_assistant_reply(
        user_text=payload.citizen_query,
        language=payload.language,
        state={"service": payload.service_key, "application_type": payload.application_type, "preferred_language": payload.language},
        user_documents=docs,
        is_staff_mode=True,
    )
    checklist = knowledge_engine.evaluate_checklist(payload.application_type, docs)
    store.log_audit(staff["id"], "staff_guidance_generated", "staff_session", payload.application_id, {"language": payload.language})

    return {
        "guidance": ai_res["reply"],
        "citations": ai_res["citations"],
        "checklist": checklist,
        "llm_mode": ai_res["llm_mode"],
        "printable_report": {
            "generated_by": staff["full_name"],
            "service": payload.service_key,
            "application_type": payload.application_type,
            "language": payload.language,
            "summary": ai_res["reply"],
            "official_sources": ai_res["citations"],
        },
    }


@router.get("/applications/{app_id}")
async def get_consented_application(app_id: str, staff: Dict[str, Any] = Depends(require_approved_staff)):
    if not store.has_active_consent(staff["id"], app_id):
        raise HTTPException(
            status_code=403,
            detail="Access denied. Citizen has not granted consent for this application.",
        )
    app = store.get_application(app_id)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")
    store.log_audit(staff["id"], "staff_viewed_consented_case", "application", app_id)
    return {"application": app}


@router.post("/applications/{app_id}/escalate")
async def escalate_case(app_id: str, reason: str = "Complex verification / exception", staff: Dict[str, Any] = Depends(require_approved_staff)):
    app = store.get_application(app_id)
    if not app:
        raise HTTPException(status_code=404, detail="Application not found.")
    if not store.has_active_consent(staff["id"], app_id):
        raise HTTPException(status_code=403, detail="Citizen consent required to escalate this case.")
    updated = store.update_application(app_id, {"status": "escalated"})
    store.log_audit(staff["id"], "case_escalated_to_officer", "application", app_id, {"reason": reason})
    return {"application": updated, "message": "Case escalated to Senior Passport Officer / Supervisor."}
