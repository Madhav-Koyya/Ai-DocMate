import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.security import hash_password, mask_aadhaar


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LocalSQLiteStore:
    """
    Production-structured persistence layer.
    Uses SQLite + private local vault when Supabase credentials are not configured,
    or Supabase PostgreSQL + Storage when SUPABASE_URL & keys are provided.
    """

    def __init__(self) -> None:
        self.db_path = settings.LOCAL_DATA_DIR / "docmate.db"
        self.vault_dir = settings.LOCAL_DATA_DIR / "vault"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.supabase = None
        if settings.supabase_configured:
            try:
                from supabase import create_client

                self.supabase = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
            except Exception:
                self.supabase = None
        self._init_sqlite()
        self._seed_demo_accounts()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_sqlite(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'citizen',
                    preferred_language TEXT NOT NULL DEFAULT 'en',
                    privacy_consent_at TEXT,
                    reset_token TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS staff_profiles (
                    id TEXT PRIMARY KEY,
                    user_id TEXT UNIQUE NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    department TEXT NOT NULL,
                    office_location TEXT NOT NULL,
                    employee_code_masked TEXT NOT NULL,
                    approval_status TEXT NOT NULL DEFAULT 'pending',
                    approved_by TEXT,
                    approved_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    file_name TEXT NOT NULL,
                    storage_path TEXT NOT NULL UNIQUE,
                    mime_type TEXT NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    doc_category TEXT NOT NULL DEFAULT 'other',
                    upload_status TEXT NOT NULL DEFAULT 'uploaded',
                    processing_status TEXT NOT NULL DEFAULT 'pending',
                    processing_error TEXT,
                    ocr_provider TEXT,
                    raw_text_redacted TEXT,
                    expiry_date TEXT,
                    user_confirmed INTEGER NOT NULL DEFAULT 0,
                    consent_for_analysis INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS extracted_fields (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    field_key TEXT NOT NULL,
                    field_value_masked TEXT NOT NULL,
                    is_sensitive INTEGER NOT NULL DEFAULT 0,
                    confidence REAL NOT NULL DEFAULT 0.0,
                    user_confirmed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(document_id, field_key)
                );

                CREATE TABLE IF NOT EXISTS applications (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    assisted_by_staff_id TEXT,
                    service_key TEXT NOT NULL DEFAULT 'passport',
                    application_type TEXT NOT NULL DEFAULT 'fresh',
                    applicant_category TEXT NOT NULL DEFAULT 'adult',
                    status TEXT NOT NULL DEFAULT 'in_progress',
                    current_step_index INTEGER NOT NULL DEFAULT 1,
                    readiness_score INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS application_documents (
                    id TEXT PRIMARY KEY,
                    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
                    requirement_code TEXT NOT NULL,
                    document_id TEXT REFERENCES documents(id) ON DELETE SET NULL,
                    match_status TEXT NOT NULL,
                    notes TEXT,
                    updated_at TEXT NOT NULL,
                    UNIQUE(application_id, requirement_code)
                );

                CREATE TABLE IF NOT EXISTS form_fields (
                    id TEXT PRIMARY KEY,
                    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
                    field_key TEXT NOT NULL,
                    field_label TEXT NOT NULL,
                    suggested_value TEXT,
                    confirmed_value TEXT,
                    source_document_id TEXT,
                    status TEXT NOT NULL DEFAULT 'missing',
                    updated_at TEXT NOT NULL,
                    UNIQUE(application_id, field_key)
                );

                CREATE TABLE IF NOT EXISTS progress_steps (
                    id TEXT PRIMARY KEY,
                    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
                    step_order INTEGER NOT NULL,
                    step_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    details TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL,
                    UNIQUE(application_id, step_key)
                );

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    application_id TEXT,
                    staff_id TEXT,
                    preferred_language TEXT NOT NULL DEFAULT 'en',
                    state_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    sender TEXT NOT NULL,
                    content TEXT NOT NULL,
                    language TEXT NOT NULL DEFAULT 'en',
                    input_mode TEXT NOT NULL DEFAULT 'text',
                    citations TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS citizen_consent_grants (
                    id TEXT PRIMARY KEY,
                    citizen_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    staff_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    application_id TEXT NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
                    granted INTEGER NOT NULL DEFAULT 0,
                    granted_at TEXT,
                    revoked_at TEXT,
                    UNIQUE(citizen_id, staff_id, application_id)
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id TEXT PRIMARY KEY,
                    actor_user_id TEXT,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    ip_address TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_demo_accounts(self) -> None:
        with self._conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM profiles").fetchone()[0]
            if count > 0:
                return
            now = _now_iso()
            accounts = [
                ("demo-citizen-001", "citizen@docmate.in", "DocMate@123", "Asha Rao", "citizen", "en"),
                ("demo-staff-001", "staff@docmate.in", "StaffMate@123", "Ramesh Kulkarni (PSK Staff)", "staff", "kn"),
                ("demo-staff-002", "pending.staff@docmate.in", "StaffMate@123", "Meena Nair (Pending Staff)", "staff", "en"),
                ("demo-admin-001", "admin@docmate.in", "AdminMate@123", "System Administrator", "admin", "en"),
            ]
            for uid, email, pw, name, role, lang in accounts:
                conn.execute(
                    """
                    INSERT INTO profiles (id, email, password_hash, full_name, role, preferred_language, privacy_consent_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (uid, email, hash_password(pw), name, role, lang, now, now, now),
                )
            conn.execute(
                """
                INSERT INTO staff_profiles (id, user_id, department, office_location, employee_code_masked, approval_status, approved_by, approved_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("sp-001", "demo-staff-001", "Passport Seva Kendra", "Bengaluru - Lalbagh", "PSK-XXXX-401", "approved", "demo-admin-001", now, now, now),
            )
            conn.execute(
                """
                INSERT INTO staff_profiles (id, user_id, department, office_location, employee_code_masked, approval_status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("sp-002", "demo-staff-002", "District Seva Centre", "Mysuru", "DSC-XXXX-118", "pending", now, now),
            )

    # --- Profiles & Auth ---
    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def get_profile_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE lower(email) = lower(?)", (email,)).fetchone()
            return dict(row) if row else None

    def create_profile(
        self,
        email: str,
        password_hash: str,
        full_name: str,
        role: str,
        preferred_language: str,
        department: Optional[str] = None,
        office_location: Optional[str] = None,
        employee_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        uid = str(uuid.uuid4())
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO profiles (id, email, password_hash, full_name, role, preferred_language, privacy_consent_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, email.lower(), password_hash, full_name, role, preferred_language, now, now, now),
            )
            if role == "staff":
                masked_code = mask_aadhaar(employee_code or "0000") if employee_code else "STAFF-XXXX"
                conn.execute(
                    """
                    INSERT INTO staff_profiles (id, user_id, department, office_location, employee_code_masked, approval_status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        uid,
                        department or "Public Service Centre",
                        office_location or "Unassigned",
                        masked_code,
                        now,
                        now,
                    ),
                )
        return self.get_profile(uid)  # type: ignore

    def update_profile(self, user_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        allowed = {k: v for k, v in updates.items() if k in ("full_name", "preferred_language", "reset_token", "password_hash") and v is not None}
        if allowed:
            allowed["updated_at"] = _now_iso()
            cols = ", ".join(f"{k} = ?" for k in allowed)
            vals = list(allowed.values()) + [user_id]
            with self._conn() as conn:
                conn.execute(f"UPDATE profiles SET {cols} WHERE id = ?", vals)
        return self.get_profile(user_id)  # type: ignore

    def get_staff_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM staff_profiles WHERE user_id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def list_staff_profiles(self) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT sp.*, p.email, p.full_name
                FROM staff_profiles sp
                JOIN profiles p ON p.id = sp.user_id
                ORDER BY sp.created_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def update_staff_approval(self, staff_user_id: str, status_val: str, approved_by: str) -> Optional[Dict[str, Any]]:
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE staff_profiles
                SET approval_status = ?, approved_by = ?, approved_at = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (status_val, approved_by, now, now, staff_user_id),
            )
        return self.get_staff_profile(staff_user_id)

    # --- Audit Logs ---
    def log_audit(
        self,
        actor_user_id: Optional[str],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (id, actor_user_id, action, resource_type, resource_id, metadata, ip_address, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), actor_user_id, action, resource_type, resource_id, json.dumps(metadata or {}), ip_address, _now_iso()),
            )

    def list_audit_logs(self, user_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            if user_id:
                rows = conn.execute(
                    "SELECT * FROM audit_logs WHERE actor_user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["metadata"] = json.loads(d.get("metadata") or "{}")
                out.append(d)
            return out

    # --- Documents & Extracted Fields ---
    def create_document(self, data: Dict[str, Any]) -> Dict[str, Any]:
        doc_id = data.get("id") or str(uuid.uuid4())
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, user_id, file_name, storage_path, mime_type, file_size_bytes,
                    doc_category, upload_status, processing_status, processing_error,
                    ocr_provider, raw_text_redacted, expiry_date, user_confirmed,
                    consent_for_analysis, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    data["user_id"],
                    data["file_name"],
                    data["storage_path"],
                    data["mime_type"],
                    data["file_size_bytes"],
                    data.get("doc_category", "other"),
                    data.get("upload_status", "uploaded"),
                    data.get("processing_status", "pending"),
                    data.get("processing_error"),
                    data.get("ocr_provider"),
                    data.get("raw_text_redacted"),
                    data.get("expiry_date"),
                    1 if data.get("user_confirmed") else 0,
                    1 if data.get("consent_for_analysis") else 0,
                    now,
                    now,
                ),
            )
        return self.get_document(doc_id)  # type: ignore

    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["user_confirmed"] = bool(d["user_confirmed"])
            d["consent_for_analysis"] = bool(d["consent_for_analysis"])
            fields = conn.execute("SELECT * FROM extracted_fields WHERE document_id = ? ORDER BY field_key", (doc_id,)).fetchall()
            d["extracted_fields"] = [
                {**dict(f), "is_sensitive": bool(f["is_sensitive"]), "user_confirmed": bool(f["user_confirmed"])}
                for f in fields
            ]
            return d

    def list_documents(self, user_id: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT id FROM documents WHERE user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()
        return [self.get_document(r["id"]) for r in rows if self.get_document(r["id"])]  # type: ignore

    def update_document(self, doc_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed_cols = {
            "doc_category",
            "processing_status",
            "processing_error",
            "ocr_provider",
            "raw_text_redacted",
            "expiry_date",
            "user_confirmed",
            "consent_for_analysis",
        }
        clean = {}
        for k, v in updates.items():
            if k in allowed_cols:
                if k in ("user_confirmed", "consent_for_analysis"):
                    clean[k] = 1 if v else 0
                else:
                    clean[k] = v
        if clean:
            clean["updated_at"] = _now_iso()
            cols = ", ".join(f"{k} = ?" for k in clean)
            vals = list(clean.values()) + [doc_id]
            with self._conn() as conn:
                conn.execute(f"UPDATE documents SET {cols} WHERE id = ?", vals)
        return self.get_document(doc_id)

    def upsert_extracted_fields(self, document_id: str, user_id: str, fields: List[Dict[str, Any]]) -> None:
        now = _now_iso()
        with self._conn() as conn:
            for f in fields:
                conn.execute(
                    """
                    INSERT INTO extracted_fields (id, document_id, user_id, field_key, field_value_masked, is_sensitive, confidence, user_confirmed, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(document_id, field_key) DO UPDATE SET
                        field_value_masked = excluded.field_value_masked,
                        is_sensitive = excluded.is_sensitive,
                        confidence = excluded.confidence,
                        user_confirmed = excluded.user_confirmed,
                        updated_at = excluded.updated_at
                    """,
                    (
                        str(uuid.uuid4()),
                        document_id,
                        user_id,
                        f["field_key"],
                        f["field_value_masked"],
                        1 if f.get("is_sensitive") else 0,
                        float(f.get("confidence", 0.7)),
                        1 if f.get("user_confirmed") else 0,
                        now,
                        now,
                    ),
                )

    def delete_document(self, doc_id: str, user_id: str) -> bool:
        doc = self.get_document(doc_id)
        if not doc or doc["user_id"] != user_id:
            return False
        file_path = self.vault_dir / doc["storage_path"]
        if file_path.exists():
            file_path.unlink()
        with self._conn() as conn:
            conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
        return True

    # --- Applications, Progress, Form Fields ---
    def create_application(self, user_id: str, service_key: str, application_type: str, applicant_category: str, assisted_by_staff_id: Optional[str] = None) -> Dict[str, Any]:
        app_id = str(uuid.uuid4())
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO applications (id, user_id, assisted_by_staff_id, service_key, application_type, applicant_category, status, current_step_index, readiness_score, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'in_progress', 1, 0, ?, ?)
                """,
                (app_id, user_id, assisted_by_staff_id, service_key, application_type, applicant_category, now, now),
            )
            default_steps = [
                (1, "service_selected", "Service Selected", "completed"),
                (2, "applicant_details", "Applicant Details Confirmed", "in_progress"),
                (3, "document_assessment", "Document Assessment", "pending"),
                (4, "missing_docs_resolved", "Missing Documents Resolved", "pending"),
                (5, "form_guidance", "Form Guidance & Review", "pending"),
                (6, "readiness_check", "Final Readiness Check", "pending"),
                (7, "portal_instructions", "Official Portal Submission Guide", "pending"),
                (8, "appointment_verification", "Appointment & Police Verification Guide", "pending"),
            ]
            for order, key, title, st in default_steps:
                conn.execute(
                    """
                    INSERT INTO progress_steps (id, application_id, step_order, step_key, title, status, details, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, '{}', ?)
                    """,
                    (str(uuid.uuid4()), app_id, order, key, title, st, now),
                )
        return self.get_application(app_id)  # type: ignore

    def get_application(self, app_id: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
            if not row:
                return None
            app = dict(row)
            steps = conn.execute("SELECT * FROM progress_steps WHERE application_id = ? ORDER BY step_order", (app_id,)).fetchall()
            app["progress_steps"] = [{**dict(s), "details": json.loads(s["details"] or "{}")} for s in steps]
            fields = conn.execute("SELECT * FROM form_fields WHERE application_id = ? ORDER BY field_key", (app_id,)).fetchall()
            app["form_fields"] = [dict(f) for f in fields]
            app_docs = conn.execute("SELECT * FROM application_documents WHERE application_id = ?", (app_id,)).fetchall()
            app["application_documents"] = [dict(d) for d in app_docs]
            return app

    def list_applications(self, user_id: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT id FROM applications WHERE user_id = ? ORDER BY updated_at DESC", (user_id,)).fetchall()
        return [self.get_application(r["id"]) for r in rows if self.get_application(r["id"])]  # type: ignore

    def update_application(self, app_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {k: v for k, v in updates.items() if k in ("status", "current_step_index", "readiness_score", "application_type", "applicant_category") and v is not None}
        if allowed:
            allowed["updated_at"] = _now_iso()
            cols = ", ".join(f"{k} = ?" for k in allowed)
            vals = list(allowed.values()) + [app_id]
            with self._conn() as conn:
                conn.execute(f"UPDATE applications SET {cols} WHERE id = ?", vals)
        return self.get_application(app_id)

    def upsert_application_documents(self, app_id: str, items: List[Dict[str, Any]]) -> None:
        now = _now_iso()
        with self._conn() as conn:
            for item in items:
                conn.execute(
                    """
                    INSERT INTO application_documents (id, application_id, requirement_code, document_id, match_status, notes, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(application_id, requirement_code) DO UPDATE SET
                        document_id = excluded.document_id,
                        match_status = excluded.match_status,
                        notes = excluded.notes,
                        updated_at = excluded.updated_at
                    """,
                    (str(uuid.uuid4()), app_id, item["requirement_code"], item.get("document_id"), item["match_status"], item.get("notes"), now),
                )

    def upsert_form_fields(self, app_id: str, fields: List[Dict[str, Any]]) -> None:
        now = _now_iso()
        with self._conn() as conn:
            for f in fields:
                conn.execute(
                    """
                    INSERT INTO form_fields (id, application_id, field_key, field_label, suggested_value, confirmed_value, source_document_id, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(application_id, field_key) DO UPDATE SET
                        field_label = excluded.field_label,
                        suggested_value = COALESCE(excluded.suggested_value, form_fields.suggested_value),
                        confirmed_value = COALESCE(excluded.confirmed_value, form_fields.confirmed_value),
                        source_document_id = COALESCE(excluded.source_document_id, form_fields.source_document_id),
                        status = excluded.status,
                        updated_at = excluded.updated_at
                    """,
                    (
                        str(uuid.uuid4()),
                        app_id,
                        f["field_key"],
                        f["field_label"],
                        f.get("suggested_value"),
                        f.get("confirmed_value"),
                        f.get("source_document_id"),
                        f.get("status", "missing"),
                        now,
                    ),
                )

    def update_progress_step(self, app_id: str, step_key: str, status_val: str) -> None:
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                "UPDATE progress_steps SET status = ?, updated_at = ? WHERE application_id = ? AND step_key = ?",
                (status_val, now, app_id, step_key),
            )
            conn.execute("UPDATE applications SET updated_at = ? WHERE id = ?", (now, app_id))

    # --- Conversations & Messages ---
    def create_conversation(self, user_id: str, preferred_language: str = "en", application_id: Optional[str] = None, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        cid = str(uuid.uuid4())
        now = _now_iso()
        init_state = state or {
            "service": None,
            "application_type": None,
            "preferred_language": preferred_language,
            "current_step": "greeting",
            "answered_questions": {},
        }
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO conversations (id, user_id, application_id, preferred_language, state_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, user_id, application_id, preferred_language, json.dumps(init_state), now, now),
            )
        return self.get_conversation(cid)  # type: ignore

    def get_conversation(self, cid: str) -> Optional[Dict[str, Any]]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM conversations WHERE id = ?", (cid,)).fetchone()
            if not row:
                return None
            conv = dict(row)
            conv["state"] = json.loads(conv.pop("state_json") or "{}")
            msgs = conn.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC", (cid,)).fetchall()
            conv["messages"] = [{**dict(m), "citations": json.loads(m["citations"] or "[]")} for m in msgs]
            return conv

    def list_conversations(self, user_id: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, user_id, application_id, preferred_language, state_json, created_at, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
                (user_id,),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["state"] = json.loads(d.pop("state_json") or "{}")
                out.append(d)
            return out

    def update_conversation_state(self, cid: str, state: Dict[str, Any], preferred_language: Optional[str] = None) -> None:
        now = _now_iso()
        with self._conn() as conn:
            if preferred_language:
                conn.execute(
                    "UPDATE conversations SET state_json = ?, preferred_language = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(state), preferred_language, now, cid),
                )
            else:
                conn.execute(
                    "UPDATE conversations SET state_json = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(state), now, cid),
                )

    def add_message(self, cid: str, sender: str, content: str, language: str, input_mode: str = "text", citations: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        mid = str(uuid.uuid4())
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO messages (id, conversation_id, sender, content, language, input_mode, citations, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (mid, cid, sender, content, language, input_mode, json.dumps(citations or []), now),
            )
            conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, cid))
        return {
            "id": mid,
            "conversation_id": cid,
            "sender": sender,
            "content": content,
            "language": language,
            "input_mode": input_mode,
            "citations": citations or [],
            "created_at": now,
        }

    # --- Citizen Consent Grants ---
    def set_consent_grant(self, citizen_id: str, staff_id: str, application_id: str, granted: bool) -> Dict[str, Any]:
        now = _now_iso()
        gid = str(uuid.uuid4())
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO citizen_consent_grants (id, citizen_id, staff_id, application_id, granted, granted_at, revoked_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(citizen_id, staff_id, application_id) DO UPDATE SET
                    granted = excluded.granted,
                    granted_at = CASE WHEN excluded.granted = 1 THEN excluded.granted_at ELSE citizen_consent_grants.granted_at END,
                    revoked_at = CASE WHEN excluded.granted = 0 THEN excluded.revoked_at ELSE NULL END
                """,
                (gid, citizen_id, staff_id, application_id, 1 if granted else 0, now if granted else None, None if granted else now),
            )
            row = conn.execute(
                "SELECT * FROM citizen_consent_grants WHERE citizen_id = ? AND staff_id = ? AND application_id = ?",
                (citizen_id, staff_id, application_id),
            ).fetchone()
            return {**dict(row), "granted": bool(row["granted"])}

    def has_active_consent(self, staff_id: str, application_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT granted, revoked_at FROM citizen_consent_grants WHERE staff_id = ? AND application_id = ?",
                (staff_id, application_id),
            ).fetchone()
            return bool(row and row["granted"] == 1 and row["revoked_at"] is None)

    def list_consented_applications_for_staff(self, staff_id: str) -> List[Dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT a.id, a.service_key, a.application_type, a.status, a.readiness_score, a.updated_at,
                       p.full_name as citizen_name, cg.granted_at
                FROM citizen_consent_grants cg
                JOIN applications a ON a.id = cg.application_id
                JOIN profiles p ON p.id = cg.citizen_id
                WHERE cg.staff_id = ? AND cg.granted = 1 AND cg.revoked_at IS NULL
                ORDER BY cg.granted_at DESC
                """,
                (staff_id,),
            ).fetchall()
            return [dict(r) for r in rows]


store = LocalSQLiteStore()
