import io
import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_health_and_mode():
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    mode = client.get("/api/auth/mode")
    assert mode.status_code == 200
    langs = [l["code"] for l in mode.json()["supported_languages"]]
    assert {"en", "hi", "te", "kn", "ta", "ml", "bn", "mr", "gu", "pa", "ur", "or", "as"}.issubset(set(langs))


def test_staff_approval_gate_and_rbac():
    # Pending staff cannot access staff console
    pending_token = _login("pending.staff@docmate.in", "StaffMate@123")
    res = client.get("/api/staff/overview", headers={"Authorization": f"Bearer {pending_token}"})
    assert res.status_code == 403

    # Citizen cannot access staff console
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    res_cit = client.get("/api/staff/overview", headers={"Authorization": f"Bearer {citizen_token}"})
    assert res_cit.status_code == 403

    # Approved staff can access staff console
    staff_token = _login("staff@docmate.in", "StaffMate@123")
    res_staff = client.get("/api/staff/overview", headers={"Authorization": f"Bearer {staff_token}"})
    assert res_staff.status_code == 200


def test_document_upload_masking_and_ownership():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    staff_token = _login("staff@docmate.in", "StaffMate@123")

    # Reject invalid file type
    bad = client.post(
        "/api/documents/upload",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"files": ("script.exe", b"MZ123", "application/octet-stream")},
        data={"consent_for_analysis": "true"},
    )
    assert bad.status_code == 400

    # Valid minimal PDF with Aadhaar & PAN-like text (using pypdf or simple PDF)
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    pdf_bytes = buf.getvalue()

    up = client.post(
        "/api/documents/upload",
        headers={"Authorization": f"Bearer {citizen_token}"},
        files={"files": ("aadhaar_sample.pdf", pdf_bytes, "application/pdf")},
        data={"consent_for_analysis": "true"},
    )
    assert up.status_code == 200, up.text
    doc = up.json()["uploaded"][0]
    # Must NOT guess category from filename when PDF has no extracted text
    assert doc["doc_category"] == "other"

    # Staff cannot preview citizen's private document directly
    priv = client.get(
        f"/api/documents/{doc['id']}/preview",
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert priv.status_code == 403

    # Clean up
    dele = client.delete(
        f"/api/documents/{doc['id']}",
        headers={"Authorization": f"Bearer {citizen_token}"},
    )
    assert dele.status_code == 200


def test_voice_conversation_and_missing_doc_recovery():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    headers = {"Authorization": f"Bearer {citizen_token}"}

    conv = client.post("/api/conversations", headers=headers, json={"preferred_language": "kn"})
    assert conv.status_code == 200
    cid = conv.json()["conversation"]["id"]

    # Ask about passport in Kannada-English (1st turn asks if they already have a passport)
    m1 = client.post(
        f"/api/conversations/{cid}/messages",
        headers=headers,
        json={"content": "I want to apply for a passport", "language": "en", "input_mode": "voice"},
    )
    assert m1.status_code == 200
    assert m1.json()["state"]["service"] == "passport"
    assert "already have a passport" in m1.json()["assistant_message"]["content"].lower()

    # User says "No" -> AI moves to fresh passport guidance
    m1b = client.post(
        f"/api/conversations/{cid}/messages",
        headers=headers,
        json={"content": "No", "language": "en", "input_mode": "voice"},
    )
    assert m1b.status_code == 200
    assert m1b.json()["state"]["application_type"] == "fresh"

    # Missing address proof recovery
    m2 = client.post(
        f"/api/conversations/{cid}/messages",
        headers=headers,
        json={"content": "I don't have address proof", "language": "en", "input_mode": "voice"},
    )
    assert m2.status_code == 200
    reply = m2.json()["assistant_message"]["content"]
    assert "Bank Account Photo Passbook" in reply or "Bank" in reply


def test_application_checklist_form_copilot_and_staff_consent():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    staff_token = _login("staff@docmate.in", "StaffMate@123")

    app_res = client.post(
        "/api/applications",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"service_key": "passport", "application_type": "fresh", "applicant_category": "adult"},
    )
    assert app_res.status_code == 200
    app_id = app_res.json()["application"]["id"]

    # Confirm a form field
    ff = client.patch(
        f"/api/applications/{app_id}/form-fields",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"field_key": "full_name", "confirmed_value": "Asha Rao", "status": "confirmed"},
    )
    assert ff.status_code == 200

    # Staff cannot view application without consent
    no_consent = client.get(
        f"/api/staff/applications/{app_id}",
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert no_consent.status_code == 403

    # Citizen grants consent
    grant = client.post(
        f"/api/applications/{app_id}/consent",
        headers={"Authorization": f"Bearer {citizen_token}"},
        json={"staff_id": "demo-staff-001", "application_id": app_id, "granted": True},
    )
    assert grant.status_code == 200

    # Now staff can view consented case
    with_consent = client.get(
        f"/api/staff/applications/{app_id}",
        headers={"Authorization": f"Bearer {staff_token}"},
    )
    assert with_consent.status_code == 200


def test_scan_my_form_honest_ocr_and_replace():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    headers = {"Authorization": f"Bearer {citizen_token}"}

    # 1. Blank PDF -> honest ocr_failed (never fakes success)
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("blank_form.pdf", buf.getvalue(), "application/pdf")},
        data={"consent_for_analysis": "true"},
    )
    assert up.status_code == 200
    doc_id = up.json()["uploaded"][0]["id"]

    scan_blank = client.post(f"/api/documents/{doc_id}/scan-form", headers=headers, data={"language": "en"})
    assert scan_blank.status_code == 200
    assert scan_blank.json()["scan_status"] == "ocr_failed"
    assert scan_blank.json()["error_message"]

    # 2. Replace with a PDF containing real form text (built with simple PDF stream)
    pdf_with_text = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 400 400] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
        b"4 0 obj << /Length 115 >> stream\n"
        b"BT /F1 12 Tf 20 350 Td (Full Name: _____) Tj 0 -20 Td (Date of Birth: _____) Tj 0 -20 Td (Please attach address proof.) Tj ET\n"
        b"endstream endobj\n"
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"
        b"xref\n0 6\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n0000000241 00000 n \n0000000408 00000 n \n"
        b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n478\n%%EOF"
    )
    rep = client.post(
        f"/api/documents/{doc_id}/replace",
        headers=headers,
        files={"file": ("passport_form.pdf", pdf_with_text, "application/pdf")},
    )
    assert rep.status_code == 200

    scan_ok = client.post(f"/api/documents/{doc_id}/scan-form", headers=headers, data={"language": "en"})
    assert scan_ok.status_code == 200
    data = scan_ok.json()
    assert data["scan_status"] == "success"
    assert len(data["identified_fields"]) >= 2
    assert "Full Name" in data["missing_info_required_from_user"]
    assert data["guidance_summary"]

    # Clean up
    client.delete(f"/api/documents/{doc_id}", headers=headers)


def test_docx_upload_asr_honest_fallback_and_doc_qa():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    headers = {"Authorization": f"Bearer {citizen_token}"}

    # 1. Voice ASR & unified /api/voice/chat with unconfigured keys must honestly return success=False (never mock)
    asr_empty = client.post(
        "/api/voice/asr",
        headers=headers,
        files={"audio": ("voice.webm", b"1234", "audio/webm")},
        data={"language": "auto", "audio_format": "webm"},
    )
    assert asr_empty.status_code == 200
    assert asr_empty.json()["success"] is False

    conv_vc = client.post("/api/conversations", headers=headers, json={"preferred_language": "hi"})
    vc_id = conv_vc.json()["conversation"]["id"]
    vc_res = client.post(
        "/api/voice/chat",
        headers=headers,
        files={"audio": ("voice.webm", b"0" * 256, "audio/webm")},
        data={"conversation_id": vc_id, "language": "hi", "auto_detect": "true"},
    )
    assert vc_res.status_code == 200
    assert vc_res.json()["success"] is False
    assert vc_res.json()["error"]

    # 2. DOCX upload & extraction
    from docx import Document as DocxDocument

    docx_obj = DocxDocument()
    docx_obj.add_paragraph("Income Certificate Application Form")
    docx_obj.add_paragraph("Full Name: _____")
    docx_obj.add_paragraph("Annual Income: _____")
    docx_buf = io.BytesIO()
    docx_obj.save(docx_buf)

    up = client.post(
        "/api/documents/upload",
        headers=headers,
        files={
            "files": (
                "form.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"consent_for_analysis": "true"},
    )
    assert up.status_code == 200, up.text
    doc_id = up.json()["uploaded"][0]["id"]

    # 3. Document-context Q&A
    conv = client.post("/api/conversations", headers=headers, json={"preferred_language": "te"})
    cid = conv.json()["conversation"]["id"]
    qa = client.post(
        f"/api/conversations/{cid}/messages",
        headers=headers,
        json={"content": "What is this document?", "language": "te", "include_vault_context": True},
    )
    assert qa.status_code == 200
    assert "Income Certificate Application Form" in qa.json()["assistant_message"]["content"]

    client.delete(f"/api/documents/{doc_id}", headers=headers)


def test_real_registration_login_cors_and_session_lifecycle():
    import uuid
    unique_email = f"testuser.{uuid.uuid4().hex[:8]}@example.com"

    # 1. Register new citizen account
    reg = client.post(
        "/api/auth/register",
        json={
            "email": unique_email,
            "password": "StrongPassword@123",
            "full_name": "Test Citizen",
            "role": "citizen",
            "preferred_language": "en",
            "privacy_consent": True,
        },
    )
    assert reg.status_code == 200, reg.text
    reg_data = reg.json()
    assert reg_data["access_token"]
    assert reg_data["user"]["email"] == unique_email
    assert "password_hash" not in reg_data["user"]

    # 2. Duplicate email registration must fail with 409
    dup = client.post(
        "/api/auth/register",
        json={
            "email": unique_email,
            "password": "AnotherPassword@123",
            "full_name": "Duplicate User",
            "role": "citizen",
            "preferred_language": "en",
            "privacy_consent": True,
        },
    )
    assert dup.status_code == 409

    # 3. Sign in with newly created account
    login_ok = client.post(
        "/api/auth/login",
        json={"email": unique_email, "password": "StrongPassword@123"},
    )
    assert login_ok.status_code == 200, login_ok.text
    token = login_ok.json()["access_token"]

    # 4. Sign in with incorrect credentials must fail with 401
    login_bad = client.post(
        "/api/auth/login",
        json={"email": unique_email, "password": "WrongPassword!"},
    )
    assert login_bad.status_code == 401

    # 5. Access protected endpoint /api/auth/me with valid token
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == unique_email

    # 6. Sign out
    out = client.post("/api/auth/signout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200

    # 7. Access protected endpoint without token or with invalid token must fail with 401
    no_auth = client.get("/api/auth/me")
    assert no_auth.status_code == 401
    bad_auth = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert bad_auth.status_code == 401

    # 8. CORS preflight for GitHub Pages origin
    cors = client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://madhav-koyya.github.io",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert cors.status_code == 200
    assert cors.headers.get("access-control-allow-origin") == "https://madhav-koyya.github.io"


def test_distinct_questions_receive_distinct_grounded_answers():
    citizen_token = _login("citizen@docmate.in", "DocMate@123")
    headers = {"Authorization": f"Bearer {citizen_token}"}

    def ask(question: str):
        conv = client.post("/api/conversations", headers=headers, json={"preferred_language": "en"})
        assert conv.status_code == 200
        cid = conv.json()["conversation"]["id"]
        res = client.post(
            f"/api/conversations/{cid}/messages",
            headers=headers,
            json={"content": question, "language": "en", "input_mode": "text"},
        )
        assert res.status_code == 200, res.text
        return res.json()["assistant_message"]["content"], res.json()["assistant_message"]["citations"]

    # 1. Negative Aadhaar question
    ans_aadhaar, _ = ask("I don't have an Aadhaar card. What alternatives can I use?")
    assert "without an aadhaar" in ans_aadhaar.lower()
    assert "bank" in ans_aadhaar.lower() or "voter id" in ans_aadhaar.lower()

    # 2. Document upload question
    ans_upload, _ = ask("How do I upload a document?")
    assert "my documents" in ans_upload.lower()
    assert "confirm details" in ans_upload.lower() or "scan my form" in ans_upload.lower()

    # 3. Current passport fees
    ans_fees, cit_fees = ask("What are the current passport fees?")
    assert "1,500" in ans_fees and "passportindia.gov.in" in ans_fees.lower()
    assert len(cit_fees) > 0

    # 4. Application tracking
    ans_track, _ = ask("How do I track my application?")
    assert "my application" in ans_track.lower() and "passportindia.gov.in" in ans_track.lower()

    # 5. PAN card as address proof
    ans_pan, cit_pan = ask("Is a PAN card valid as address proof?")
    assert "not accepted as proof of present address" in ans_pan.lower()
    assert len(cit_pan) > 0

    # 6. Non-ECR
    ans_nonecr, cit_nonecr = ask("What is Non-ECR?")
    assert "non-ecr" in ans_nonecr.lower() or "emigration check not required" in ans_nonecr.lower()
    assert len(cit_nonecr) > 0

    # 7. Processing time
    ans_time, cit_time = ask("How long does passport processing take?")
    assert "working days" in ans_time.lower() or "processing time" in ans_time.lower()
    assert len(cit_time) > 0

    # 8. Minor documents
    ans_minor, _ = ask("What documents are required for a minor?")
    assert "birth certificate" in ans_minor.lower() and "annexure" in ans_minor.lower()

    # 9. Unsupported / meta question -> honest fallback with no fabricated citations
    ans_unknown, cit_unknown = ask("What if I don't know the answer to a question?")
    assert "don't have verified official information" in ans_unknown.lower()
    assert cit_unknown == []

    # 10. Greeting
    ans_greet, _ = ask("Hello.")
    assert "namaste" in ans_greet.lower() or "help do you need" in ans_greet.lower()

    # All 10 answers must be distinct
    answers = {
        ans_aadhaar, ans_upload, ans_fees, ans_track, ans_pan,
        ans_nonecr, ans_time, ans_minor, ans_unknown, ans_greet,
    }
    assert len(answers) == 10


