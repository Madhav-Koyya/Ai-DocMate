import uuid
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.core.security import get_current_user, rate_limit
from app.models.schemas import DocumentConfirmRequest
from app.services.document_processor import (
    ALLOWED_MIME_TYPES,
    process_document_bytes,
    scan_form_bytes,
    validate_file_upload,
)
from app.services.store import store

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("")
async def list_my_documents(user: Dict[str, Any] = Depends(get_current_user)):
    docs = store.list_documents(user["id"])
    return {"documents": docs}


@router.post("/upload", dependencies=[Depends(rate_limit("doc_upload", 20, 60))])
async def upload_documents(
    request: Request,
    files: List[UploadFile] = File(...),
    consent_for_analysis: bool = Form(True),
    user: Dict[str, Any] = Depends(get_current_user),
):
    if not consent_for_analysis:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit consent is required before AI DocMate can store and analyse your document.",
        )

    results = []
    errors = []

    user_vault_dir = store.vault_dir / user["id"]
    user_vault_dir.mkdir(parents=True, exist_ok=True)

    for upload in files:
        filename = Path(upload.filename or "document").name
        mime_type = (upload.content_type or "").lower()
        content = await upload.read()

        try:
            validate_file_upload(filename, mime_type, content)
        except ValueError as exc:
            errors.append({"file_name": filename, "error": str(exc)})
            continue

        ext = ALLOWED_MIME_TYPES[mime_type]
        doc_id = str(uuid.uuid4())
        rel_path = f"{user['id']}/{doc_id}{ext}"
        dest_path = store.vault_dir / rel_path
        dest_path.write_bytes(content)

        doc = store.create_document(
            {
                "id": doc_id,
                "user_id": user["id"],
                "file_name": filename,
                "storage_path": rel_path,
                "mime_type": mime_type,
                "file_size_bytes": len(content),
                "upload_status": "uploaded",
                "processing_status": "processing",
                "consent_for_analysis": True,
            }
        )

        processed = await process_document_bytes(content, filename, mime_type)
        store.update_document(
            doc_id,
            {
                "doc_category": processed["doc_category"],
                "processing_status": processed["processing_status"],
                "processing_error": processed["processing_error"],
                "ocr_provider": processed["ocr_provider"],
                "raw_text_redacted": processed["raw_text_redacted"],
                "expiry_date": processed["expiry_date"],
            },
        )
        if processed["extracted_fields"]:
            store.upsert_extracted_fields(doc_id, user["id"], processed["extracted_fields"])

        store.log_audit(
            user["id"],
            "document_uploaded",
            "document",
            doc_id,
            {"category": processed["doc_category"], "status": processed["processing_status"]},
            request.client.host if request.client else None,
        )
        results.append(store.get_document(doc_id))

    if not results and errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=errors[0]["error"])

    return {"uploaded": results, "errors": errors}


@router.get("/{doc_id}")
async def get_document(doc_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied. You do not own this document.")
    return {"document": doc}


@router.get("/{doc_id}/preview")
async def preview_document(doc_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    doc = store.get_document(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    if doc["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Access denied. Private vault documents are strictly owner-only.")

    file_path = store.vault_dir / doc["storage_path"]
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing from private vault.")

    store.log_audit(user["id"], "document_previewed", "document", doc_id)
    return FileResponse(path=file_path, media_type=doc["mime_type"], filename=doc["file_name"])


@router.patch("/{doc_id}/confirm")
async def confirm_document(
    doc_id: str,
    payload: DocumentConfirmRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    doc = store.get_document(doc_id)
    if not doc or doc["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Document not found.")

    updates: Dict[str, Any] = {"user_confirmed": payload.user_confirmed}
    if payload.doc_category:
        updates["doc_category"] = payload.doc_category
    if payload.consent_for_analysis is not None:
        updates["consent_for_analysis"] = payload.consent_for_analysis
    if payload.user_confirmed and doc["processing_status"] == "needs_manual_review":
        updates["processing_status"] = "processed"

    store.update_document(doc_id, updates)

    if payload.fields is not None:
        clean_fields = []
        for f in payload.fields:
            if f.get("field_key") and f.get("field_value_masked") is not None:
                clean_fields.append(
                    {
                        "field_key": str(f["field_key"]),
                        "field_value_masked": str(f["field_value_masked"]),
                        "is_sensitive": bool(f.get("is_sensitive", False)),
                        "confidence": 1.0,
                        "user_confirmed": True,
                    }
                )
        if clean_fields:
            store.upsert_extracted_fields(doc_id, user["id"], clean_fields)

    store.log_audit(user["id"], "document_confirmed", "document", doc_id)
    return {"document": store.get_document(doc_id)}


@router.post("/{doc_id}/scan-form", dependencies=[Depends(rate_limit("scan_form", 20, 60))])
async def scan_form(
    doc_id: str,
    language: str = Form("en"),
    user: Dict[str, Any] = Depends(get_current_user),
):
    doc = store.get_document(doc_id)
    if not doc or doc["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Document not found.")

    file_path = store.vault_dir / doc["storage_path"]
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing from private vault.")

    content = file_path.read_bytes()
    result = await scan_form_bytes(content, doc["file_name"], doc["mime_type"], language=language)
    store.log_audit(user["id"], "form_scanned", "document", doc_id, {"status": result["scan_status"]})
    return {"document_id": doc_id, "file_name": doc["file_name"], **result}


@router.post("/{doc_id}/replace", dependencies=[Depends(rate_limit("doc_upload", 20, 60))])
async def replace_document(
    doc_id: str,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(get_current_user),
):
    doc = store.get_document(doc_id)
    if not doc or doc["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Document not found.")

    filename = Path(file.filename or "document").name
    mime_type = (file.content_type or "").lower()
    content = await file.read()

    try:
        validate_file_upload(filename, mime_type, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    # Remove old file if extension changed
    old_path = store.vault_dir / doc["storage_path"]
    if old_path.exists():
        old_path.unlink()

    ext = ALLOWED_MIME_TYPES[mime_type]
    rel_path = f"{user['id']}/{doc_id}{ext}"
    (store.vault_dir / rel_path).write_bytes(content)

    processed = await process_document_bytes(content, filename, mime_type)
    with store._conn() as conn:
        conn.execute(
            """
            UPDATE documents
            SET file_name = ?, storage_path = ?, mime_type = ?, file_size_bytes = ?, user_confirmed = 0
            WHERE id = ? AND user_id = ?
            """,
            (filename, rel_path, mime_type, len(content), doc_id, user["id"]),
        )
    store.update_document(
        doc_id,
        {
            "doc_category": processed["doc_category"],
            "processing_status": processed["processing_status"],
            "processing_error": processed["processing_error"],
            "ocr_provider": processed["ocr_provider"],
            "raw_text_redacted": processed["raw_text_redacted"],
            "expiry_date": processed["expiry_date"],
        },
    )
    if processed["extracted_fields"]:
        store.upsert_extracted_fields(doc_id, user["id"], processed["extracted_fields"])

    store.log_audit(user["id"], "document_replaced", "document", doc_id)
    return {"document": store.get_document(doc_id)}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, user: Dict[str, Any] = Depends(get_current_user)):
    deleted = store.delete_document(doc_id, user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found or access denied.")
    store.log_audit(user["id"], "document_deleted", "document", doc_id)
    return {"deleted": True, "id": doc_id}
