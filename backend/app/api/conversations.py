from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user, rate_limit
from app.models.schemas import ChatMessageRequest, ConversationCreateRequest
from app.services.ai_engine import generate_assistant_reply
from app.services.store import store
from app.services.voice import voice_service

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(user: Dict[str, Any] = Depends(get_current_user)):
    return {"conversations": store.list_conversations(user["id"])}


@router.post("")
async def create_conversation(payload: ConversationCreateRequest, user: Dict[str, Any] = Depends(get_current_user)):
    state = {
        "service": payload.service,
        "application_type": None,
        "preferred_language": payload.preferred_language,
        "current_step": "greeting",
        "answered_questions": {},
    }
    conv = store.create_conversation(
        user_id=user["id"],
        preferred_language=payload.preferred_language,
        application_id=payload.application_id,
        state=state,
    )
    return {"conversation": conv}


@router.get("/{cid}")
async def get_conversation(cid: str, user: Dict[str, Any] = Depends(get_current_user)):
    conv = store.get_conversation(cid)
    if not conv or conv["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"conversation": conv}


@router.post("/{cid}/messages", dependencies=[Depends(rate_limit("ai_chat", 40, 60))])
async def send_message(cid: str, payload: ChatMessageRequest, user: Dict[str, Any] = Depends(get_current_user)):
    conv = store.get_conversation(cid)
    if not conv or conv["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    history = conv.get("messages", [])
    user_msg = store.add_message(
        cid,
        sender="user",
        content=payload.content,
        language=payload.language,
        input_mode=payload.input_mode,
    )

    docs = store.list_documents(user["id"]) if payload.include_vault_context else []
    ai_res = await generate_assistant_reply(
        user_text=payload.content,
        language=payload.language,
        state=conv.get("state", {}),
        user_documents=docs,
        history=history,
    )
    store.update_conversation_state(cid, ai_res["state"], preferred_language=payload.language)
    assistant_msg = store.add_message(
        cid,
        sender="assistant",
        content=ai_res["reply"],
        language=payload.language,
        input_mode=payload.input_mode,
        citations=ai_res["citations"],
    )
    tts_res = await voice_service.text_to_speech(ai_res["reply"], language=payload.language)

    return {
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "state": ai_res["state"],
        "checklist_summary": ai_res.get("checklist_summary"),
        "llm_mode": ai_res["llm_mode"],
        "tts": tts_res,
    }
