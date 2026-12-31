"""Application settings, read from environment variables (see repository .env.example).

No model name is hard-coded anywhere (ADR-002, ADR-010): an empty model means the
provider is `not_configured` and is never called.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RoutingMode = Literal["local_first", "local_only", "cloud_first"]
ThinkMode = Literal["off", "on", "model_default"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="local", description="local | test | server")
    log_level: str = "INFO"
    database_url: str = Field(
        default="postgresql+psycopg://econoai:econoai@localhost:5432/econoai",
        description="SQLAlchemy URL; psycopg 3 driver",
    )
    worker_poll_seconds: float = 1.0
    # A running job whose lock is older than this is taken for abandoned (its worker died). A live
    # worker refreshes the lock every WORKER_HEARTBEAT_SECONDS, also during long jobs.
    worker_stale_job_seconds: int = 600
    worker_heartbeat_seconds: float = 10.0
    worker_heartbeat_fresh_seconds: int = 30
    # Touched after every successful heartbeat; the compose healthcheck reads its age (no DB call).
    # Empty = off (docker-compose.yml sets a path inside the worker container).
    worker_alive_file: str = ""

    # JSON request bodies (file uploads have UPLOAD_MAX_MB); larger requests get 413 before parsing.
    request_max_body_mb: int = 10

    # --- Auth ---
    auth_cookie_name: str = "econoai_session"
    auth_cookie_secure: bool = Field(default=False, description="true on a server behind HTTPS")
    auth_session_days: int = 14
    # Registration is closed unless a shared invitation code is set (users are otherwise created via CLI).
    auth_registration_code: SecretStr = SecretStr("")
    auth_max_failed_logins: int = 5
    auth_lockout_minutes: int = 15

    # --- LLM: local (Ollama native API) ---
    llm_ollama_base_url: str = "http://localhost:11434"
    llm_ollama_model: str = ""
    llm_ollama_max_context: int = 8192
    # Reasoning ("thinking") models (e.g. qwen3.x) think by default: slow, and with a token limit the
    # visible answer can come back empty (Spike 5). "off" is safe for every model; "on" fails on models
    # without thinking support.
    llm_ollama_think: ThinkMode = "off"
    # The model was chosen with 0.2 (ADR-010); its own default of 1 makes a small model misspell Uzbek words.
    llm_ollama_temperature: float = Field(default=0.2, ge=0, le=2)

    # --- LLM: cloud (sent nowhere unless LLM_CLOUD_ENABLED=true) ---
    llm_cloud_enabled: bool = False
    llm_cloud_order: str = Field(default="anthropic,openai", description="fallback order of cloud adapters")
    llm_openai_base_url: str = "https://api.openai.com/v1"
    llm_openai_api_key: SecretStr = SecretStr("")
    llm_openai_model: str = ""
    llm_openai_max_context: int = 128000
    llm_anthropic_base_url: str = "https://api.anthropic.com"
    llm_anthropic_api_key: SecretStr = SecretStr("")
    llm_anthropic_model: str = ""
    llm_anthropic_max_context: int = 200000

    # --- LLM: routing and generation ---
    llm_routing: RoutingMode = "local_first"
    llm_temperature: float | None = Field(default=None, description="empty = default of each provider")
    llm_max_output_tokens: int = 2048
    llm_connect_timeout_seconds: float = 5.0
    # Longest gap between two pieces of a reply that is already streaming (a stalled stream).
    llm_read_timeout_seconds: float = 120.0
    # Longest wait for the first piece: includes waiting behind other requests (Ollama answers one at a
    # time unless OLLAMA_NUM_PARALLEL > 1), loading the model and reading a long prompt on a slow machine.
    llm_first_token_timeout_seconds: float = 300.0
    llm_health_ttl_seconds: float = 30.0
    llm_failure_cooldown_seconds: float = 60.0

    # --- Academic search connectors (ADR-006, stage 2) ---
    search_sources: str = Field(
        default="openalex,crossref,arxiv,semantic_scholar,scopus",
        description="comma-separated sources for POST /api/search; unconfigured ones report not_configured",
    )
    # Added sources have their own settings, so an .env written before them does not switch them off.
    search_extra_sources: str = Field(
        default="doaj,openaire,hal,worldbank_okr",
        description="more open international sources (ADR-032); empty = none",
    )
    search_local_sources: str = Field(
        default="openalex_uz,ziyonet", description="sources about Uzbekistan (ADR-032); empty = none"
    )
    search_journals: bool = Field(
        default=True, description="harvested journals of Uzbekistan (ADR-039); empty until harvest-journals"
    )
    search_timeout_seconds: float = 20.0
    # The AI reads the open PDF of the first works it found (ADR-032); 0 = abstracts only.
    fulltext_max_works: int = Field(default=3, ge=0, le=6)
    fulltext_timeout_seconds: float = Field(default=12.0, gt=0)
    fulltext_max_mb: int = Field(default=25, ge=1)
    search_memory: bool = Field(
        default=True, description="keep the openly licensed texts read and search them later (ADR-043)"
    )
    search_cache_ttl_hours: float = 72.0
    worldbank_cache_ttl_hours: float = 168
    search_user_agent: str = "EconoAI/0.1 (research prototype)"
    openalex_api_key: SecretStr = SecretStr("")
    crossref_mailto: str = Field(default="", description="contact address for Crossref polite pool")
    semantic_scholar_api_key: SecretStr = SecretStr("")
    scopus_api_key: SecretStr = SecretStr("")
    scopus_insttoken: SecretStr = SecretStr("")

    # --- Documents (stage 2, ADR-011) ---
    storage_dir: str = Field(default="./data", description="uploaded files live under <storage_dir>/uploads")
    # File storage backend (ADR-007, ADR-024). Only "local" (files under storage_dir) exists in the MVP; an
    # S3-compatible backend would be added in app/storage/ and selected here, without changes to callers.
    storage_backend: Literal["local"] = Field(default="local", description="user file storage backend")
    upload_max_mb: int = 50
    # OCR (ADR-020): only PDFs with pages that have no usable text layer but an image (scans) are OCR'd;
    # ordinary PDFs and DOCX are converted without OCR, at the same speed as before.
    docs_ocr_enabled: bool = Field(default=True, description="OCR for scanned PDF pages (ADR-020)")
    docs_ocr_engine: Literal["tesseract", "rapidocr"] = "tesseract"
    docs_ocr_langs: str = Field(
        default="uzb,uzb_cyrl,rus,eng",
        description="comma-separated OCR languages: Tesseract traineddata names; RapidOCR uses only "
        "the first (worker image: iso:uz); empty = engine default",
    )
    docs_ocr_min_chars: int = Field(
        default=20,
        ge=0,
        description="a PDF page with fewer text-layer characters (and an image) counts as scanned",
    )
    docs_chunk_chars: int = 1500
    docs_chunk_overlap_chars: int = 200
    docs_retrieval_k: int = 6
    # Embeddings always run on the local Ollama server (never a cloud API). Empty model = no vectors;
    # document questions then use full-text search only. Spike 5 recommendation: bge-m3 (ADR-010).
    embedding_model: str = ""
    embedding_base_url: str = Field(default="", description="empty = LLM_OLLAMA_BASE_URL")
    embedding_batch_size: int = 16
    # One embedding request (a batch of chunks) in the worker; on a loaded CPU 8 chunks took over 300 s.
    embedding_timeout_seconds: float = Field(default=600.0, gt=0)
    # Layers of the embedding model on the GPU (Ollama `num_gpu`): 0 = CPU only, so a 6 GB GPU stays with the
    # chat model; empty = Ollama decides (ADR-022). A string so that an empty compose variable is valid.
    embedding_num_gpu: str = Field(default="", pattern=r"^\d*$")
    # The question is embedded while the user waits: past this, the answer uses full-text search only.
    embedding_query_timeout_seconds: float = Field(default=60.0, gt=0)

    # --- Chat ---
    chat_history_messages: int = 20
    chat_max_message_chars: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()
