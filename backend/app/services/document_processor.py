import base64
import io
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple

import httpx
from PIL import Image
from pypdf import PdfReader

from app.core.config import settings
from app.core.security import mask_aadhaar, mask_pan, mask_passport, redact_sensitive_text

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

ALLOWED_MIME_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    DOCX_MIME: ".docx",
}

DOC_KEYWORDS = {
    "aadhaar": ["aadhaar", "uidai", "unique identification", "आधार", "ஆதார்"],
    "pan": ["income tax department", "permanent account number", "pan card", "govt. of india"],
    "passport": ["republic of india", "passport", "p<ind", "ministry of external affairs"],
    "driving_licence": ["driving licence", "driving license", "transport department", "dl no"],
    "voter_id": ["election commission", "elector's photo identity", "epic no", "voter id"],
    "birth_certificate": ["birth certificate", "date of birth", "registrar of births", "municipality"],
    "educational_certificate": ["board of secondary", "university", "marks card", "sslc", "cbse", "degree", "10th", "12th"],
    "income_certificate": ["income certificate", "tahsildar", "annual income"],
    "caste_certificate": ["caste certificate", "scheduled caste", "scheduled tribe", "obc"],
    "bank_statement": ["bank statement", "passbook", "ifsc", "account number", "branch"],
    "address_proof": ["electricity bill", "water bill", "gas bill", "rent agreement", "telephone bill", "utility bill"],
}


def validate_file_upload(filename: str, mime_type: str, content: bytes) -> None:
    if mime_type.lower() not in ALLOWED_MIME_TYPES:
        raise ValueError("Unsupported file type. Allowed formats: PDF, JPG, JPEG, PNG, DOCX.")
    if len(content) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")

    # Basic magic-byte validation
    if mime_type == "application/pdf" and not content.startswith(b"%PDF"):
        raise ValueError("Invalid or corrupted PDF file (missing %PDF header).")
    if mime_type in ("image/jpeg", "image/jpg") and not content.startswith(b"\xff\xd8"):
        raise ValueError("Invalid or corrupted JPEG image.")
    if mime_type == "image/png" and not content.startswith(b"\x89PNG"):
        raise ValueError("Invalid or corrupted PNG image.")
    if mime_type == DOCX_MIME and not content.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid or corrupted DOCX file.")


def _extract_docx_text(content: bytes) -> Tuple[str, Optional[str]]:
    try:
        from docx import Document

        doc = Document(io.BytesIO(content))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_txt:
                    parts.append(row_txt)
        joined = "\n".join(parts).strip()
        if not joined:
            return "", "DOCX file contains no readable text."
        return joined, None
    except Exception as exc:
        return "", f"Could not parse DOCX: {exc}"


def _extract_pdf_text(content: bytes) -> Tuple[str, Optional[str]]:
    try:
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            return "", "PDF is password-protected/encrypted. Please upload an unlocked copy."
        pages = []
        for page in reader.pages[:15]:
            txt = page.extract_text() or ""
            if txt.strip():
                pages.append(txt.strip())
        joined = "\n".join(pages).strip()
        if not joined:
            return "", "PDF appears to be a scanned image with no embedded text layer."
        return joined, None
    except Exception as exc:
        return "", f"Could not parse PDF: {exc}"


async def _extract_image_text(content: bytes, mime_type: str) -> Tuple[str, str, Optional[str]]:
    """Returns (text, provider_name, error_message)."""
    # 1. Try local Tesseract if installed
    if shutil.which("tesseract"):
        try:
            import pytesseract

            img = Image.open(io.BytesIO(content))
            text = pytesseract.image_to_string(img).strip()
            if text:
                return text, "tesseract_local", None
            return "", "tesseract_local", "OCR completed but no readable text was detected. Please upload a clearer image."
        except Exception as exc:
            return "", "tesseract_local", f"OCR processing failed: {exc}"

    # 2. Try OpenAI Vision if OPENAI_API_KEY is configured
    if settings.OPENAI_API_KEY:
        try:
            b64 = base64.b64encode(content).decode("utf-8")
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    json={
                        "model": settings.OPENAI_MODEL,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {
                                        "type": "text",
                                        "text": "Extract all visible text from this Indian identity or government document verbatim. Do not invent missing text.",
                                    },
                                    {
                                        "type": "image_url",
                                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                                    },
                                ],
                            }
                        ],
                    },
                )
                if resp.status_code == 200:
                    text = resp.json()["choices"][0]["message"]["content"].strip()
                    return text, "openai_vision", None
        except Exception as exc:
            return "", "openai_vision", f"OpenAI Vision OCR error: {exc}"

    # 3. Try Gemini Vision if configured
    if settings.GEMINI_API_KEY:
        try:
            b64 = base64.b64encode(content).decode("utf-8")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
            body = {
                "contents": [
                    {
                        "parts": [
                            {"text": "Extract all visible text from this Indian identity/official document verbatim. Do not invent missing text."},
                            {"inline_data": {"mime_type": mime_type, "data": b64}},
                        ]
                    }
                ]
            }
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(url, json=body)
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    return text, "gemini_vision", None
        except Exception as exc:
            return "", "gemini_vision", f"Vision OCR error: {exc}"

    return (
        "",
        "none",
        "Image OCR requires Tesseract installed locally or GEMINI_API_KEY configured. You can still select the document category and confirm fields manually.",
    )


def classify_document(text: str) -> str:
    """Classify document strictly from extracted text content, never from filename."""
    if not text or not text.strip():
        return "other"
    lower = text.lower()
    for category, keywords in DOC_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return category
    return "other"


def extract_structured_fields(text: str, category: str) -> List[Dict[str, Any]]:
    fields: List[Dict[str, Any]] = []
    if not text:
        return fields

    # Name heuristic
    name_match = re.search(r"(?:Name|Applicant Name|To)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{2,50})", text, re.IGNORECASE)
    if name_match:
        fields.append(
            {
                "field_key": "full_name",
                "field_value_masked": name_match.group(1).strip(),
                "is_sensitive": False,
                "confidence": 0.82,
                "user_confirmed": False,
            }
        )

    # DOB heuristic
    dob_match = re.search(r"(?:DOB|Date of Birth|Birth Date|Year of Birth)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4}|\d{4})", text, re.IGNORECASE)
    if dob_match:
        fields.append(
            {
                "field_key": "date_of_birth",
                "field_value_masked": dob_match.group(1).strip(),
                "is_sensitive": False,
                "confidence": 0.85,
                "user_confirmed": False,
            }
        )

    # Address heuristic
    addr_match = re.search(r"(?:Address|Addr|S/O|D/O|W/O|C/O)\s*[:\-]\s*([^\n]{10,140})", text, re.IGNORECASE)
    if addr_match:
        fields.append(
            {
                "field_key": "address",
                "field_value_masked": addr_match.group(1).strip(),
                "is_sensitive": False,
                "confidence": 0.72,
                "user_confirmed": False,
            }
        )

    # Aadhaar masked
    aadhaar_match = re.search(r"\b(\d{4}[\s-]?\d{4}[\s-]?\d{4})\b", text)
    if aadhaar_match:
        fields.append(
            {
                "field_key": "aadhaar_number",
                "field_value_masked": mask_aadhaar(aadhaar_match.group(1)),
                "is_sensitive": True,
                "confidence": 0.9,
                "user_confirmed": False,
            }
        )

    # PAN masked
    pan_match = re.search(r"\b([A-Z]{5}\d{4}[A-Z])\b", text)
    if pan_match:
        fields.append(
            {
                "field_key": "pan_number",
                "field_value_masked": mask_pan(pan_match.group(1)),
                "is_sensitive": True,
                "confidence": 0.92,
                "user_confirmed": False,
            }
        )

    # Passport masked
    pp_match = re.search(r"\b([A-Z]\d{7})\b", text)
    if pp_match and category == "passport":
        fields.append(
            {
                "field_key": "passport_number",
                "field_value_masked": mask_passport(pp_match.group(1)),
                "is_sensitive": True,
                "confidence": 0.88,
                "user_confirmed": False,
            }
        )

    # Expiry date heuristic
    exp_match = re.search(r"(?:Valid Till|Expiry|Date of Expiry)\s*[:\-]?\s*(\d{2}[/-]\d{2}[/-]\d{4})", text, re.IGNORECASE)
    if exp_match:
        fields.append(
            {
                "field_key": "expiry_date",
                "field_value_masked": exp_match.group(1).strip(),
                "is_sensitive": False,
                "confidence": 0.8,
                "user_confirmed": False,
            }
        )

    return fields


async def process_document_bytes(content: bytes, filename: str, mime_type: str) -> Dict[str, Any]:
    if mime_type == "application/pdf":
        raw_text, err = _extract_pdf_text(content)
        provider = "pypdf"
    elif mime_type == DOCX_MIME:
        raw_text, err = _extract_docx_text(content)
        provider = "python-docx"
    else:
        raw_text, provider, err = await _extract_image_text(content, mime_type)

    category = classify_document(raw_text)
    fields = extract_structured_fields(raw_text, category)
    redacted = redact_sensitive_text(raw_text)

    if err and not raw_text:
        status = "needs_manual_review" if provider == "none" else "unreadable"
    else:
        status = "processed"

    expiry = next((f["field_value_masked"] for f in fields if f["field_key"] == "expiry_date"), None)

    return {
        "doc_category": category,
        "processing_status": status,
        "processing_error": err,
        "ocr_provider": provider,
        "raw_text_redacted": redacted[:6000] if redacted else "",
        "expiry_date": expiry,
        "extracted_fields": fields,
    }


SIMPLE_FIELD_EXPLANATIONS = {
    "name": "Write your full name exactly as it appears on your Aadhaar or Birth Certificate.",
    "full name": "Write your full name (first name and last name) clearly in capital letters.",
    "surname": "Write your family name or last name.",
    "given name": "Write your first name and middle name.",
    "date of birth": "Write your birth date in DD/MM/YYYY format (for example, 15/08/1990).",
    "dob": "Write your birth date in DD/MM/YYYY format.",
    "place of birth": "Write the town, city, or village where you were born.",
    "address": "Write the full address where you currently live, including house number, street, city, and PIN code.",
    "present address": "Write where you live right now. Police verification happens at this address.",
    "permanent address": "Write your permanent family home address.",
    "father": "Write your father's full name as on your official documents.",
    "mother": "Write your mother's full name as on your official documents.",
    "spouse": "Write your husband's or wife's full name (leave blank if unmarried).",
    "mobile": "Write your 10-digit active mobile number for SMS updates.",
    "phone": "Write your 10-digit active mobile number.",
    "email": "Write your email address if you have one.",
    "signature": "Sign inside the box using a blue or black pen (or upload your signature).",
    "occupation": "Write your current work (for example: Farmer, Student, Homemaker, Private Job, Business).",
    "qualification": "Write your highest school or college class passed (for example: 10th Pass, Graduate).",
    "aadhaar": "Enter your 12-digit Aadhaar number carefully (do not share OTPs).",
    "pan": "Enter your 10-character PAN number if you have one.",
}


def _explain_form_label(label: str) -> str:
    low = label.lower()
    for key, explanation in SIMPLE_FIELD_EXPLANATIONS.items():
        if key in low:
            return explanation
    return "Read this line carefully and write your own accurate information. Leave blank only if marked optional."


async def scan_form_bytes(content: bytes, filename: str, mime_type: str, language: str = "en") -> Dict[str, Any]:
    """
    Runs real OCR / PDF extraction on a form document, identifies fields, questions,
    and instructions, and generates simple guidance without inventing personal info.
    """
    if mime_type == "application/pdf":
        raw_text, err = _extract_pdf_text(content)
        provider = "pypdf"
    elif mime_type == DOCX_MIME:
        raw_text, err = _extract_docx_text(content)
        provider = "python-docx"
    else:
        raw_text, provider, err = await _extract_image_text(content, mime_type)

    if err and not raw_text:
        return {
            "scan_status": "ocr_failed",
            "ocr_provider": provider,
            "error_message": err,
            "extracted_text": "",
            "identified_fields": [],
            "instructions": [],
            "missing_info_required_from_user": [],
            "guidance_summary": "",
        }

    redacted_text = redact_sensitive_text(raw_text)
    lines = [ln.strip() for ln in redacted_text.splitlines() if ln.strip()]

    identified_fields: List[Dict[str, Any]] = []
    instructions: List[str] = []
    missing_from_user: List[str] = []
    seen_labels = set()

    for line in lines:
        # Detect instructions
        if any(w in line.lower() for w in ["please ", "attach ", "enclose ", "note:", "instruction", "must ", "mandatory", "self-attested"]):
            if len(instructions) < 8:
                instructions.append(line)
            continue

        # Detect form fields (Label: value or Label: ____ or numbered questions)
        field_match = re.match(r"^(?:\d+[\.\)]\s*)?([A-Za-z][A-Za-z0-9\s/\(\)\-']{1,45}?)\s*[:\-]\s*(.*)$", line)
        question_match = line.endswith("?") and len(line) <= 140

        if field_match:
            label = field_match.group(1).strip()
            val = field_match.group(2).strip()
            if label.lower() in seen_labels or len(label) < 2:
                continue
            seen_labels.add(label.lower())
            is_blank = not val or set(val) <= set("_.-[]() ")
            if is_blank:
                missing_from_user.append(label)
            identified_fields.append(
                {
                    "field_name": label,
                    "detected_value": None if is_blank else val,
                    "needs_user_input": is_blank,
                    "simple_explanation": _explain_form_label(label),
                }
            )
        elif question_match and line.lower() not in seen_labels:
            seen_labels.add(line.lower())
            missing_from_user.append(line)
            identified_fields.append(
                {
                    "field_name": line,
                    "detected_value": None,
                    "needs_user_input": True,
                    "simple_explanation": _explain_form_label(line),
                }
            )

    # Build plain-language guidance summary
    summary_parts = []
    if identified_fields:
        summary_parts.append(
            f"I scanned your form and found {len(identified_fields)} field(s) or question(s)."
        )
        if missing_from_user:
            top_missing = ", ".join(missing_from_user[:5])
            summary_parts.append(f"You need to fill in your own details for: {top_missing}.")
        summary_parts.append(
            "Here is what the main fields mean: "
            + " ".join(f"{f['field_name']}: {f['simple_explanation']}" for f in identified_fields[:4])
        )
    else:
        summary_parts.append(
            "I read the text from your document, but it does not have standard 'Field: Value' boxes. Please review the extracted text below."
        )

    if instructions:
        summary_parts.append(f"Important instruction on this form: {instructions[0]}")

    return {
        "scan_status": "success",
        "ocr_provider": provider,
        "error_message": None,
        "extracted_text": redacted_text[:6000],
        "identified_fields": identified_fields[:20],
        "instructions": instructions,
        "missing_info_required_from_user": missing_from_user[:15],
        "guidance_summary": " ".join(summary_parts),
    }

