import base64
import json
from typing import Any, Dict, Optional

import httpx

from app.core.config import settings

BHASHINI_LANG_MAP = {
    "en": "en",
    "hi": "hi",
    "te": "te",
    "kn": "kn",
    "ta": "ta",
    "ml": "ml",
    "bn": "bn",
    "mr": "mr",
    "gu": "gu",
    "pa": "pa",
    "ur": "ur",
    "or": "or",
    "as": "as",
}

WHISPER_LANG_NAME_TO_CODE = {
    "english": "en",
    "hindi": "hi",
    "telugu": "te",
    "kannada": "kn",
    "tamil": "ta",
    "malayalam": "ml",
    "bengali": "bn",
    "marathi": "mr",
    "gujarati": "gu",
    "punjabi": "pa",
    "urdu": "ur",
    "odia": "or",
    "oriya": "or",
    "assamese": "as",
}


class VoiceService:
    """
    Provider-independent multilingual voice abstraction for ASR (Speech-to-Text) and TTS (Text-to-Speech).
    Supports:
      - OpenAI Whisper (multilingual + automatic language detection)
      - Google Gemini Audio transcription (multilingual + automatic language detection)
      - BHASHINI Dhruva Pipeline (Indian languages)
    Never fakes transcription when no external STT provider is configured.
    """

    async def speech_to_text(
        self,
        audio_bytes: bytes,
        language: str = "auto",
        audio_format: str = "webm",
    ) -> Dict[str, Any]:
        if not audio_bytes or len(audio_bytes) < 100:
            return {
                "success": False,
                "provider": "none",
                "transcript": "",
                "detected_language": None,
                "error": "No audio was captured. Please hold/tap the microphone and speak clearly.",
            }

        # 1. OpenAI Whisper (preferred for multilingual + auto-detection)
        if settings.OPENAI_API_KEY:
            res = await self._whisper_asr(audio_bytes, language, audio_format)
            if res["success"] or not settings.GEMINI_API_KEY:
                return res

        # 2. Gemini Multimodal Audio ASR
        if settings.GEMINI_API_KEY:
            res = await self._gemini_asr(audio_bytes, language, audio_format)
            if res["success"] or not settings.bhashini_configured:
                return res

        # 3. BHASHINI Dhruva Pipeline
        if settings.bhashini_configured:
            return await self._bhashini_asr(audio_bytes, language, audio_format)

        return {
            "success": False,
            "provider": "unconfigured",
            "transcript": "",
            "detected_language": None,
            "error": (
                "Speech-to-text requires OPENAI_API_KEY (Whisper), GEMINI_API_KEY, or BHASHINI credentials "
                "configured on the backend (.env). Please configure an API key or use 'Type Instead'."
            ),
        }

    async def _whisper_asr(self, audio_bytes: bytes, language: str, audio_format: str) -> Dict[str, Any]:
        ext = "webm" if "webm" in audio_format else "mp4" if "mp4" in audio_format else "wav"
        mime = f"audio/{ext}"
        data: Dict[str, Any] = {
            "model": "whisper-1",
            "response_format": "verbose_json",
        }
        if language and language != "auto" and language in BHASHINI_LANG_MAP:
            data["language"] = language

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                    data=data,
                    files={"file": (f"recording.{ext}", audio_bytes, mime)},
                )
                if resp.status_code != 200:
                    return {
                        "success": False,
                        "provider": "openai_whisper",
                        "transcript": "",
                        "detected_language": None,
                        "error": f"Whisper transcription failed ({resp.status_code}). Please try again or type below.",
                    }
                payload = resp.json()
                transcript = (payload.get("text") or "").strip()
                raw_lang = (payload.get("language") or "").lower()
                detected = WHISPER_LANG_NAME_TO_CODE.get(raw_lang, language if language != "auto" else "en")
                if not transcript:
                    return {
                        "success": False,
                        "provider": "openai_whisper",
                        "transcript": "",
                        "detected_language": detected,
                        "error": "No speech detected in the recording. Please speak clearly and try again.",
                    }
                return {
                    "success": True,
                    "provider": "openai_whisper",
                    "transcript": transcript,
                    "detected_language": detected,
                    "error": None,
                }
        except Exception as exc:
            return {
                "success": False,
                "provider": "openai_whisper",
                "transcript": "",
                "detected_language": None,
                "error": f"Network error contacting Whisper ASR ({exc}). Please try again.",
            }

    async def _gemini_asr(self, audio_bytes: bytes, language: str, audio_format: str) -> Dict[str, Any]:
        ext = "webm" if "webm" in audio_format else "mp4" if "mp4" in audio_format else "wav"
        mime = f"audio/{ext}"
        b64 = base64.b64encode(audio_bytes).decode("utf-8")
        hint = f"Expected language hint: {language}." if language and language != "auto" else "Auto-detect the spoken language."
        prompt = (
            f"Transcribe the spoken audio verbatim in its original script (or code-mixed form). {hint} "
            "Return ONLY a JSON object with keys 'transcript' (string) and 'detected_language' (2-letter ISO code like en, hi, te, kn, ta, ml, bn, mr, gu, pa, ur, or, as). "
            "If no speech is audible, set transcript to empty string."
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "contents": [
                            {
                                "parts": [
                                    {"text": prompt},
                                    {"inline_data": {"mime_type": mime, "data": b64}},
                                ]
                            }
                        ],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
                if resp.status_code != 200:
                    return {
                        "success": False,
                        "provider": "gemini_audio",
                        "transcript": "",
                        "detected_language": None,
                        "error": f"Gemini ASR failed ({resp.status_code}). Please try again or type below.",
                    }
                raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                parsed = json.loads(raw)
                transcript = (parsed.get("transcript") or "").strip()
                detected = parsed.get("detected_language") or (language if language != "auto" else "en")
                if not transcript:
                    return {
                        "success": False,
                        "provider": "gemini_audio",
                        "transcript": "",
                        "detected_language": detected,
                        "error": "No speech detected in the recording. Please speak clearly and try again.",
                    }
                return {
                    "success": True,
                    "provider": "gemini_audio",
                    "transcript": transcript,
                    "detected_language": detected,
                    "error": None,
                }
        except Exception as exc:
            return {
                "success": False,
                "provider": "gemini_audio",
                "transcript": "",
                "detected_language": None,
                "error": f"Error contacting Gemini ASR ({exc}). Please try again.",
            }

    async def _bhashini_asr(self, audio_bytes: bytes, language: str, audio_format: str) -> Dict[str, Any]:
        b64_audio = base64.b64encode(audio_bytes).decode("utf-8")
        lang_code = BHASHINI_LANG_MAP.get(language, "en")
        payload = {
            "pipelineTasks": [
                {
                    "taskType": "asr",
                    "config": {
                        "language": {"sourceLanguage": lang_code},
                        "audioFormat": audio_format,
                        "samplingRate": 16000,
                    },
                }
            ],
            "inputData": {"audio": [{"audioContent": b64_audio}]},
        }
        headers = {
            "userID": settings.BHASHINI_USER_ID,
            "ulcaApiKey": settings.BHASHINI_API_KEY,
            "Authorization": settings.BHASHINI_INFERENCE_API_KEY,
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(settings.BHASHINI_PIPELINE_URL, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                transcript = (
                    data.get("pipelineResponse", [{}])[0]
                    .get("output", [{}])[0]
                    .get("source", "")
                    .strip()
                )
                return {
                    "success": bool(transcript),
                    "provider": "bhashini",
                    "transcript": transcript,
                    "detected_language": lang_code,
                    "error": None if transcript else "Speech unclear. Please repeat.",
                }
        except Exception as exc:
            return {
                "success": False,
                "provider": "bhashini",
                "transcript": "",
                "detected_language": None,
                "error": f"BHASHINI ASR unavailable ({exc}). Please try again or type below.",
            }

    async def text_to_speech(self, text: str, language: str = "en") -> Dict[str, Any]:
        if settings.bhashini_configured:
            lang_code = BHASHINI_LANG_MAP.get(language, "en")
            payload = {
                "pipelineTasks": [
                    {
                        "taskType": "tts",
                        "config": {"language": {"sourceLanguage": lang_code}, "gender": "female"},
                    }
                ],
                "inputData": {"input": [{"source": text[:1500]}]},
            }
            headers = {
                "userID": settings.BHASHINI_USER_ID,
                "ulcaApiKey": settings.BHASHINI_API_KEY,
                "Authorization": settings.BHASHINI_INFERENCE_API_KEY,
                "Content-Type": "application/json",
            }
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(settings.BHASHINI_PIPELINE_URL, json=payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()
                    audio_b64 = data.get("pipelineResponse", [{}])[0].get("audio", [{}])[0].get("audioContent")
                    if audio_b64:
                        return {
                            "provider": "bhashini",
                            "fallback_mode": None,
                            "audio_base64": audio_b64,
                            "mime_type": "audio/wav",
                            "language": language,
                        }
            except Exception:
                pass

        if settings.OPENAI_API_KEY:
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    resp = await client.post(
                        "https://api.openai.com/v1/audio/speech",
                        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                        json={"model": "tts-1", "voice": "alloy", "input": text[:1500]},
                    )
                    if resp.status_code == 200:
                        return {
                            "provider": "openai_tts",
                            "fallback_mode": None,
                            "audio_base64": base64.b64encode(resp.content).decode("utf-8"),
                            "mime_type": "audio/mpeg",
                            "language": language,
                        }
            except Exception:
                pass

        return {
            "provider": "unconfigured",
            "fallback_mode": "browser_speech_synthesis",
            "audio_base64": None,
            "mime_type": None,
            "language": language,
            "message": "Using browser SpeechSynthesis for audio playback.",
        }


voice_service = VoiceService()
