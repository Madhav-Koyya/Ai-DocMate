from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AI DocMate"
    APP_ENV: str = "development"
    APP_SECRET_KEY: str = "dev-local-only-secret-change-in-production"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,https://madhav-koyya.github.io"

    # Database (PostgreSQL URL for persistent production hosting; falls back to local SQLite if empty)
    DATABASE_URL: str = ""

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = "docmate-private-vault"

    # LLM
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"

    # BHASHINI Voice API
    BHASHINI_USER_ID: str = ""
    BHASHINI_API_KEY: str = ""
    BHASHINI_INFERENCE_API_KEY: str = ""
    BHASHINI_PIPELINE_URL: str = "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"

    # Local fallback paths (used when Supabase is not configured)
    LOCAL_DATA_DIR: Path = Path(__file__).resolve().parent.parent.parent / "local_data"
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def database_configured(self) -> bool:
        return bool(self.DATABASE_URL.strip())

    @property
    def supabase_configured(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_ANON_KEY and self.SUPABASE_SERVICE_ROLE_KEY)

    @property
    def bhashini_configured(self) -> bool:
        return bool(self.BHASHINI_USER_ID and self.BHASHINI_API_KEY and self.BHASHINI_INFERENCE_API_KEY)

    @property
    def llm_provider(self) -> str:
        if self.OPENAI_API_KEY:
            return "openai"
        if self.GEMINI_API_KEY:
            return "gemini"
        return "grounded_fallback"


settings = Settings()
settings.LOCAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
(settings.LOCAL_DATA_DIR / "vault").mkdir(parents=True, exist_ok=True)
