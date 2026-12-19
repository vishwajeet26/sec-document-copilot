from pathlib import Path
from typing import Literal

from pydantic import computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Supabase (Auth + hosted Postgres) — required in real mode ---
    supabase_url: str | None = None
    supabase_anon_key: str | None = None
    supabase_service_role_key: str | None = None

    # --- Postgres (Alembic + direct DB access) ---
    database_url: str = "postgresql://doccopilot:doccopilot@localhost:5432/document_copilot"

    # --- OpenAI (LLM + embeddings) — required in real mode ---
    openai_api_key: str | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    openai_embedding_dimensions: int = 1536
    openai_chat_model: str = "gpt-4.1"
    openai_grounding_model: str = "gpt-4.1-mini"
    openai_agent_request_limit: int = 20
    openai_agent_temperature: float = 0.0

    # --- Provider selection ---
    # Which service powers the agent, grounding judge and keyword extraction.
    llm_provider: Literal["openai", "gemini"] = "openai"
    # Which vectors the corpus and queries use. Must match what was ingested:
    # switching it requires `python -m ingest.reembed`.
    embedding_provider: Literal["hash", "openai", "gemini"] = "hash"

    # --- Google Gemini (free tier via Google AI Studio) ---
    gemini_api_key: str | None = None
    gemini_chat_model: str = "gemini-3.5-flash-lite"  # free tier: higher rate limits than flash
    gemini_light_model: str = "gemini-3.5-flash-lite"
    # Tried in order when a model is overloaded (503) or rate limited (429).
    gemini_fallback_models: str = "gemini-3.1-flash-lite,gemini-3.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_openai_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"

    # --- Retrieval (hybrid search defaults) ---
    retrieval_candidate_k: int = 50
    retrieval_top_k: int = 10
    retrieval_rrf_k: int = 60
    retrieval_neighbor_radius: int = 1
    retrieval_fts_config: str = "english"
    retrieval_fts_keyword_min: int = 3
    retrieval_fts_keyword_max: int = 5
    retrieval_fts_keyword_fast_path_tokens: int = 5

    # --- Server ---
    allowed_origins: str = "http://localhost:5173"

    # --- Demo mode ---
    # None (unset) = auto-detect: demo when Supabase or OpenAI keys are missing.
    demo_mode: bool | None = None
    demo_jwt_secret: str = "document-copilot-demo-secret-change-me"

    @field_validator(
        "supabase_url",
        "supabase_anon_key",
        "supabase_service_role_key",
        "openai_api_key",
        "gemini_api_key",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        """Treat empty env values as unset so demo-mode auto-detection works."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @computed_field
    @property
    def is_demo(self) -> bool:
        """Local sign-in instead of Supabase Auth (see `llm_enabled` for the AI side)."""
        if self.demo_mode is not None:
            return self.demo_mode
        return self.supabase_url is None

    @computed_field
    @property
    def llm_api_key(self) -> str | None:
        return self.gemini_api_key if self.llm_provider == "gemini" else self.openai_api_key

    @computed_field
    @property
    def llm_enabled(self) -> bool:
        """True when a language model answers questions (False = extractive demo agent).

        Independent of auth: local sign-in can be combined with a real LLM.
        """
        return self.demo_mode is not True and self.llm_api_key is not None

    @computed_field
    @property
    def chat_model(self) -> str:
        return self.gemini_chat_model if self.llm_provider == "gemini" else self.openai_chat_model

    @computed_field
    @property
    def light_model(self) -> str:
        """Small model for the grounding judge and keyword extraction."""
        if self.llm_provider == "gemini":
            return self.gemini_light_model
        return self.openai_grounding_model

    @computed_field
    @property
    def fallback_models(self) -> list[str]:
        if self.llm_provider != "gemini":
            return []
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    @computed_field
    @property
    def embedding_model_name(self) -> str:
        """Label stored with each chunk so query and corpus vectors always match."""
        return {
            "hash": "hash-bow-v1",
            "openai": self.openai_embedding_model,
            "gemini": self.gemini_embedding_model,
        }[self.embedding_provider]

    @computed_field
    @property
    def sqlalchemy_database_url(self) -> str:
        """Normalize postgres URLs for SQLAlchemy + psycopg v3."""
        url = self.database_url
        if url.startswith("postgresql+psycopg://"):
            return url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        return url

    @computed_field
    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
