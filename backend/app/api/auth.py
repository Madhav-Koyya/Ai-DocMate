import secrets
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    rate_limit,
    require_admin,
    verify_password,
)
from app.models.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    StaffApprovalRequest,
)
from app.services.store import store

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _sanitize_profile(profile: Dict[str, Any]) -> Dict[str, Any]:
    staff_info = store.get_staff_profile(profile["id"]) if profile.get("role") == "staff" else None
    return {
        "id": profile["id"],
        "email": profile["email"],
        "full_name": profile["full_name"],
        "role": profile["role"],
        "preferred_language": profile["preferred_language"],
        "privacy_consent_at": profile.get("privacy_consent_at"),
        "staff_profile": staff_info,
    }


@router.get("/mode")
async def get_system_mode():
    return {
        "auth_mode": "supabase" if settings.supabase_configured else "local_demo",
        "supabase_configured": settings.supabase_configured,
        "bhashini_configured": settings.bhashini_configured,
        "stt_configured": bool(settings.OPENAI_API_KEY or settings.GEMINI_API_KEY or settings.bhashini_configured),
        "llm_provider": settings.llm_provider,
        "supported_languages": [
            {"code": "en", "name": "English", "native": "English"},
            {"code": "hi", "name": "Hindi", "native": "हिन्दी"},
            {"code": "te", "name": "Telugu", "native": "తెలుగు"},
            {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ"},
            {"code": "ta", "name": "Tamil", "native": "தமிழ்"},
            {"code": "ml", "name": "Malayalam", "native": "മലയാളം"},
            {"code": "bn", "name": "Bengali", "native": "বাংলা"},
            {"code": "mr", "name": "Marathi", "native": "मराठी"},
            {"code": "gu", "name": "Gujarati", "native": "ગુજરાતી"},
            {"code": "pa", "name": "Punjabi", "native": "ਪੰਜਾਬੀ"},
            {"code": "ur", "name": "Urdu", "native": "اردو"},
            {"code": "or", "name": "Odia", "native": "ଓଡ଼ିଆ"},
            {"code": "as", "name": "Assamese", "native": "অসমীয়া"},
        ],
    }


@router.post("/register", dependencies=[Depends(rate_limit("auth_register", 15, 60))])
async def register(payload: RegisterRequest, request: Request):
    if not payload.privacy_consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Privacy notice acknowledgement is required to create an account.",
        )

    existing = store.get_profile_by_email(payload.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    if payload.role == "staff" and (not payload.department or not payload.office_location):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Department and office location are required for government staff registration.",
        )

    profile = store.create_profile(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        preferred_language=payload.preferred_language,
        department=payload.department,
        office_location=payload.office_location,
        employee_code=payload.employee_code,
    )
    store.log_audit(
        profile["id"],
        "user_registered",
        "profile",
        profile["id"],
        {"role": payload.role},
        request.client.host if request.client else None,
    )

    token = create_access_token({"sub": profile["id"], "role": profile["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "auth_mode": "supabase" if settings.supabase_configured else "local_demo",
        "user": _sanitize_profile(profile),
        "message": (
            "Staff account created and queued for administrator approval. Citizen features are available until approved."
            if payload.role == "staff"
            else "Citizen account created successfully."
        ),
    }


@router.post("/login", dependencies=[Depends(rate_limit("auth_login", 20, 60))])
async def login(payload: LoginRequest, request: Request):
    profile = store.get_profile_by_email(payload.email)
    if not profile or not verify_password(payload.password, profile["password_hash"]):
        store.log_audit(
            None,
            "login_failed",
            "profile",
            payload.email,
            {},
            request.client.host if request.client else None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token({"sub": profile["id"], "role": profile["role"]})
    store.log_audit(
        profile["id"],
        "login_success",
        "profile",
        profile["id"],
        {"role": profile["role"]},
        request.client.host if request.client else None,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "auth_mode": "supabase" if settings.supabase_configured else "local_demo",
        "user": _sanitize_profile(profile),
    }


@router.post("/forgot-password", dependencies=[Depends(rate_limit("auth_forgot", 10, 60))])
async def forgot_password(payload: ForgotPasswordRequest):
    profile = store.get_profile_by_email(payload.email)
    # Never leak whether an email exists in production, but in local demo mode return token so reset flow is testable
    if not profile:
        return {"message": "If an account exists for that email, reset instructions have been generated."}

    reset_token = secrets.token_urlsafe(24)
    store.update_profile(profile["id"], {"reset_token": reset_token})
    store.log_audit(profile["id"], "password_reset_requested", "profile", profile["id"])

    resp: Dict[str, Any] = {"message": "Password reset instructions generated."}
    if not settings.supabase_configured and settings.APP_ENV == "development":
        resp["dev_reset_token"] = reset_token
        resp["note"] = "Local development mode: use this token on the Reset Password screen."
    return resp


@router.post("/reset-password", dependencies=[Depends(rate_limit("auth_reset", 10, 60))])
async def reset_password(payload: ResetPasswordRequest):
    with store._conn() as conn:
        row = conn.execute("SELECT id FROM profiles WHERE reset_token = ?", (payload.token,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    store.update_profile(row["id"], {"password_hash": hash_password(payload.new_password), "reset_token": ""})
    store.log_audit(row["id"], "password_reset_completed", "profile", row["id"])
    return {"message": "Password updated successfully. Please sign in with your new password."}


@router.get("/me")
async def get_me(user: Dict[str, Any] = Depends(get_current_user)):
    return {"user": _sanitize_profile(user)}


@router.patch("/me")
async def update_me(payload: ProfileUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    updated = store.update_profile(
        user["id"],
        {
            "full_name": payload.full_name,
            "preferred_language": payload.preferred_language,
        },
    )
    store.log_audit(user["id"], "profile_updated", "profile", user["id"])
    return {"user": _sanitize_profile(updated)}


@router.post("/signout")
async def signout(user: Dict[str, Any] = Depends(get_current_user)):
    store.log_audit(user["id"], "signout", "profile", user["id"])
    return {"message": "Signed out successfully."}


@router.get("/staff/list")
async def list_staff(admin: Dict[str, Any] = Depends(require_admin)):
    return {"staff": store.list_staff_profiles()}


@router.post("/staff/{staff_user_id}/approve")
async def approve_staff(
    staff_user_id: str,
    payload: StaffApprovalRequest,
    admin: Dict[str, Any] = Depends(require_admin),
):
    updated = store.update_staff_approval(staff_user_id, payload.approval_status, admin["id"])
    if not updated:
        raise HTTPException(status_code=404, detail="Staff profile not found.")
    store.log_audit(
        admin["id"],
        f"staff_{payload.approval_status}",
        "staff_profile",
        staff_user_id,
    )
    return {"staff_profile": updated}
