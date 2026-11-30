from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import applications, auth, conversations, documents, knowledge, staff, voice
from app.core.config import settings

app = FastAPI(
    title="AI DocMate API",
    description="Voice-First AI Documentation & Public Service Guidance Assistant for India",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(voice.router)
app.include_router(conversations.router)
app.include_router(applications.router)
app.include_router(knowledge.router)
app.include_router(staff.router)


@app.get("/")
async def root():
    return {
        "status": "ok",
        "service": "AI DocMate API",
        "health": "/api/health",
    }


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "AI DocMate API",
        "database": "postgresql" if settings.database_configured else "sqlite_local",
        "auth_mode": "supabase" if settings.supabase_configured else "local_demo",
        "bhashini_configured": settings.bhashini_configured,
        "llm_provider": settings.llm_provider,
    }
