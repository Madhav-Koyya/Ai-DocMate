from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.models.schemas import (
    ApplicationCreateRequest,
    ConsentGrantRequest,
    FormFieldUpdateRequest,
    ProgressStepUpdateRequest,
)
from app.services.rag import knowledge_engine
from app.services.store import store

router = APIRouter(prefix="/api/applications", tags=["applications"])


def _sync_application_with_vault(app: Dict[str, Any], user_id: str) -> Dict[str, Any]:
    docs = store.list_documents(user_id)
    eval_res = knowledge_engine.evaluate_checklist(app["application_type"], docs)
    store.upsert_application_documents(
        app["id"],
        [
            {
                "requirement_code": item["requirement_code"],
                "document_id": item["matched_document"]["id"] if item["matched_document"] else None,
                "match_status": item["match_status"],
                "notes": item["notes"],
            }
            for item in eval_res["checklist"]
        ],
    )
    store.update_application(app["id"], {"readiness_score": eval_res["readiness_score"]})

    # Pre-populate form fields from extracted document fields (never overwriting user-confirmed values)
    existing_fields = {f["field_key"]: f for f in app.get("form_fields", [])}
    extracted_lookup: Dict[str, Dict[str, Any]] = {}
    for d in docs:
        for ef in d.get("extracted_fields", []):
            if ef["field_key"] not in extracted_lookup:
                extracted_lookup[ef["field_key"]] = {
                    "value": ef["field_value_masked"],
                    "doc_id": d["id"],
                }

    form_schema = knowledge_engine.get_form_schema()
    updates: List[Dict[str, Any]] = []
    for schema_field in form_schema:
        fk = schema_field["field_key"]
        ex = existing_fields.get(fk)
        if ex and ex.get("status") == "confirmed":
            continue

        suggested = None
        src_doc_id = None
        if fk == "applying_for":
            suggested = f"{app['application_type'].title()} Passport"
        elif fk == "present_address" and "address" in extracted_lookup:
            suggested = extracted_lookup["address"]["value"]
            src_doc_id = extracted_lookup["address"]["doc_id"]
        elif fk in extracted_lookup:
            suggested = extracted_lookup[fk]["value"]
            src_doc_id = extracted_lookup[fk]["doc_id"]

        updates.append(
            {
                "field_key": fk,
                "field_label": schema_field["field_label"],
                "suggested_value": suggested,
                "confirmed_value": ex.get("confirmed_value") if ex else None,
                "source_document_id": src_doc_id,
                "status": "suggested" if suggested else "missing",
            }
        )
    if updates:
        store.upsert_form_fields(app["id"], updates)

    # Auto-advance step 3 if documents assessed
    if docs:
        store.update_progress_step(app["id"], "document_assessment", "completed")
        if eval_res["readiness_score"] == 100:
            store.update_progress_step(app["id"], "missing_docs_resolved", "completed")

    refreshed = store.get_application(app["id"]) or app
    refreshed["checklist_evaluation"] = eval_res
    refreshed["form_schema"] = form_schema
    return refreshed


@router.get("")
async def list_applications(user: Dict[str, Any] = Depends(get_current_user)):
    apps = store.list_applications(user["id"])
    return {"applications": apps}


@router.post("")
async def create_application(payload: ApplicationCreateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.create_application(
        user_id=user["id"],
        service_key=payload.service_key,
        application_type=payload.application_type,
        applicant_category=payload.applicant_category,
    )
    enriched = _sync_application_with_vault(app, user["id"])
    store.log_audit(user["id"], "application_created", "application", app["id"], {"type": payload.application_type})
    return {"application": enriched}


@router.get("/{app_id}")
async def get_application(app_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    enriched = _sync_application_with_vault(app, user["id"])
    return {"application": enriched}


@router.post("/{app_id}/evaluate")
async def evaluate_application(app_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    enriched = _sync_application_with_vault(app, user["id"])
    return {"application": enriched}


@router.patch("/{app_id}/form-fields")
async def update_form_field(app_id: str, payload: FormFieldUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    schema_map = {f["field_key"]: f["field_label"] for f in knowledge_engine.get_form_schema()}
    label = schema_map.get(payload.field_key, payload.field_key.replace("_", " ").title())
    store.upsert_form_fields(
        app_id,
        [
            {
                "field_key": payload.field_key,
                "field_label": label,
                "confirmed_value": payload.confirmed_value,
                "status": payload.status,
            }
        ],
    )
    store.update_progress_step(app_id, "form_guidance", "in_progress")
    return {"application": _sync_application_with_vault(store.get_application(app_id) or app, user["id"])}


@router.patch("/{app_id}/progress")
async def update_progress(app_id: str, payload: ProgressStepUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    store.update_progress_step(app_id, payload.step_key, payload.status)
    return {"application": store.get_application(app_id)}


@router.get("/{app_id}/readiness-report")
async def get_readiness_report(app_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    enriched = _sync_application_with_vault(app, user["id"])
    eval_res = enriched["checklist_evaluation"]
    confirmed_fields = [f for f in enriched["form_fields"] if f["status"] == "confirmed"]
    missing_fields = [f for f in enriched["form_fields"] if f["status"] == "missing"]
    missing_docs = [c for c in eval_res["checklist"] if c["mandatory"] and c["match_status"] != "available"]

    return {
        "report": {
            "application_id": app_id,
            "service": "Passport Seva (India)",
            "application_type": enriched["application_type"],
            "readiness_score": eval_res["readiness_score"],
            "is_ready_for_official_portal": len(missing_docs) == 0 and len(missing_fields) == 0,
            "missing_or_unconfirmed_documents": missing_docs,
            "confirmed_form_fields_count": len(confirmed_fields),
            "missing_form_fields": missing_fields,
            "official_submission_steps": [
                "1. Visit the official Passport Seva portal: https://www.passportindia.gov.in/",
                "2. Register or log in and choose 'Apply for Fresh Passport / Re-issue of Passport'.",
                "3. Enter your confirmed details from the AI DocMate Form Copilot (AI DocMate never auto-submits).",
                "4. Pay the applicable fee online and schedule your PSK/POPSK appointment.",
                "5. Carry ALL original documents + self-attested photocopies to the PSK appointment.",
            ],
            "disclaimer": "AI DocMate provides guidance and readiness verification only. Official submission and verification occur exclusively on passportindia.gov.in and at the Passport Seva Kendra.",
        }
    }


@router.post("/{app_id}/consent")
async def manage_staff_consent(app_id: str, payload: ConsentGrantRequest, user: Dict[str, Any] = Depends(get_current_user)):
    app = store.get_application(app_id)
    if not app or app["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Application not found.")
    grant = store.set_consent_grant(user["id"], payload.staff_id, app_id, payload.granted)
    store.log_audit(
        user["id"],
        "staff_consent_granted" if payload.granted else "staff_consent_revoked",
        "citizen_consent_grants",
        app_id,
        {"staff_id": payload.staff_id},
    )
    return {"consent": grant}
