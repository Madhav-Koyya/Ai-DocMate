import json
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, Form, UploadFile, WebSocket, WebSocketDisconnect

from app.core.security import decode_token, get_current_user, rate_limit
from app.models.schemas import TTSRequest
from app.services.ai_engine import generate_assistant_reply
from app.services.store import store
from app.services.voice import voice_service

router = APIRouter(tags=["voice"])


@router.post("/api/voice/asr", dependencies=[Depends(rate_limit("voice_asr", 30, 60))])
async def speech_to_text(
    audio: UploadFile = File(...),
    language: str = Form("en"),
    audio_format: str = Form("webm"),
    user: Dict[str, Any] = Depends(get_current_user),
):
    content = await audio.read()
    result = await voice_service.speech_to_text(content, language=language, audio_format=audio_format)
    return result


@router.post("/api/voice/tts", dependencies=[Depends(rate_limit("voice_tts", 30, 60))])
async def text_to_speech(payload: TTSRequest, user: Dict[str, Any] = Depends(get_current_user)):
    return await voice_service.text_to_speech(payload.text, language=payload.language)


@router.post("/api/voice/chat", dependencies=[Depends(rate_limit("voice_chat", 30, 60))])
async def voice_chat_turn(
    audio: UploadFile = File(...),
    conversation_id: str = Form(...),
    language: str = Form("en"),
    auto_detect: bool = Form(False),
    user: Dict[str, Any] = Depends(get_current_user),
):
    conv = store.get_conversation(conversation_id)
    if not conv or conv["user_id"] != user["id"]:
        return {"success": False, "error": "Conversation not found."}

    content = await audio.read()
    if len(content) > 10 * 1024 * 1024:
        return {"success": False, "error": "Audio recording exceeds 10 MB limit."}

    ext = (audio.filename or "voice.webm").split(".")[-1].lower()
    asr_lang = "auto" if auto_detect else language
    asr_res = await voice_service.speech_to_text(content, language=asr_lang, audio_format=ext)
    if not asr_res.get("success") or not asr_res.get("transcript"):
        return {
            "success": False,
            "provider": asr_res.get("provider"),
            "error": asr_res.get("error") or "Could not transcribe audio.",
        }

    transcript = asr_res["transcript"]
    detected_lang = asr_res.get("detected_language") or language
    reply_lang = detected_lang if auto_detect else language
    history = conv.get("messages", [])

    user_msg = store.add_message(
        conversation_id,
        sender="user",
        content=transcript,
        language=detected_lang,
        input_mode="voice",
    )

    docs = store.list_documents(user["id"])
    ai_res = await generate_assistant_reply(
        user_text=transcript,
        language=reply_lang,
        state=conv.get("state", {}),
        user_documents=docs,
        history=history,
    )
    store.update_conversation_state(conversation_id, ai_res["state"], preferred_language=reply_lang)
    assistant_msg = store.add_message(
        conversation_id,
        sender="assistant",
        content=ai_res["reply"],
        language=reply_lang,
        input_mode="voice",
        citations=ai_res["citations"],
    )
    tts_res = await voice_service.text_to_speech(ai_res["reply"], language=reply_lang)

    return {
        "success": True,
        "transcript": transcript,
        "detected_language": detected_lang,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
        "state": ai_res["state"],
        "llm_mode": ai_res["llm_mode"],
        "tts": tts_res,
    }


@router.websocket("/ws/voice/{conversation_id}")
async def voice_websocket(websocket: WebSocket, conversation_id: str, token: str = ""):
    await websocket.accept()
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        conv = store.get_conversation(conversation_id)
        if not user_id or not conv or conv["user_id"] != user_id:
            await websocket.send_json({"type": "error", "detail": "Unauthorized voice session."})
            await websocket.close(code=1008)
            return

        await websocket.send_json({"type": "connected", "conversation_id": conversation_id})

        while True:
            msg = await websocket.receive()
            if "text" in msg and msg["text"]:
                data = json.loads(msg["text"])
                if data.get("type") == "transcript":
                    user_text = (data.get("text") or "").strip()
                    lang = data.get("language") or conv.get("preferred_language", "en")
                    if not user_text:
                        continue

                    store.add_message(conversation_id, "user", user_text, lang, input_mode="voice")
                    docs = store.list_documents(user_id)
                    fresh_conv = store.get_conversation(conversation_id) or conv
                    ai_res = await generate_assistant_reply(
                        user_text=user_text,
                        language=lang,
                        state=fresh_conv.get("state", {}),
                        user_documents=docs,
                    )
                    store.update_conversation_state(conversation_id, ai_res["state"], preferred_language=lang)
                    saved_msg = store.add_message(
                        conversation_id,
                        "assistant",
                        ai_res["reply"],
                        lang,
                        input_mode="voice",
                        citations=ai_res["citations"],
                    )
                    tts_res = await voice_service.text_to_speech(ai_res["reply"], language=lang)
                    await websocket.send_json(
                        {
                            "type": "assistant_response",
                            "message": saved_msg,
                            "state": ai_res["state"],
                            "checklist_summary": ai_res.get("checklist_summary"),
                            "llm_mode": ai_res["llm_mode"],
                            "tts": tts_res,
                        }
                    )
            elif "bytes" in msg and msg["bytes"]:
                asr_res = await voice_service.speech_to_text(msg["bytes"], language=conv.get("preferred_language", "en"))
                await websocket.send_json({"type": "asr_result", **asr_res})
    except WebSocketDisconnect:
        return
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "detail": str(exc)})
            await websocket.close()
        except Exception:
            pass
