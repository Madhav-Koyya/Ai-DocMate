from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


LanguageCode = Literal["en", "hi", "te", "kn", "ta", "ml", "bn", "mr", "gu", "pa", "ur", "or", "as", "auto"]
UserRole = Literal["citizen", "staff", "admin"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["citizen", "staff"] = "citizen"
    preferred_language: LanguageCode = "en"
    department: Optional[str] = None
    office_location: Optional[str] = None
    employee_code: Optional[str] = None
    privacy_consent: bool = True

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    preferred_language: Optional[LanguageCode] = None


class StaffApprovalRequest(BaseModel):
    approval_status: Literal["approved", "rejected", "suspended"]


class DocumentConfirmRequest(BaseModel):
    doc_category: Optional[str] = None
    user_confirmed: bool = True
    consent_for_analysis: Optional[bool] = None
    fields: Optional[List[Dict[str, Any]]] = None


class ConversationCreateRequest(BaseModel):
    preferred_language: LanguageCode = "en"
    application_id: Optional[str] = None
    service: Optional[str] = None


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    language: LanguageCode = "en"
    input_mode: Literal["voice", "text"] = "text"
    application_id: Optional[str] = None
    include_vault_context: bool = True


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    language: LanguageCode = "en"


class ApplicationCreateRequest(BaseModel):
    service_key: str = "passport"
    application_type: Literal["fresh", "reissue", "tatkaal", "minor"] = "fresh"
    applicant_category: Literal["adult", "minor", "senior"] = "adult"


class FormFieldUpdateRequest(BaseModel):
    field_key: str
    confirmed_value: str
    status: Literal["suggested", "confirmed", "missing"] = "confirmed"


class ProgressStepUpdateRequest(BaseModel):
    step_key: str
    status: Literal["pending", "in_progress", "completed", "blocked"]


class ConsentGrantRequest(BaseModel):
    staff_id: str
    application_id: str
    granted: bool


class StaffGuidanceSessionRequest(BaseModel):
    citizen_query: str = Field(min_length=1, max_length=3000)
    language: LanguageCode = "en"
    service_key: str = "passport"
    application_type: str = "fresh"
    application_id: Optional[str] = None


class KnowledgeSourceCreateRequest(BaseModel):
    service_key: str
    title: str
    authority: str
    official_url: str
    category: str
    last_verified_date: str
    conditions_exceptions: str = ""
    chunks: List[str]
    is_sample_demo: bool = False
