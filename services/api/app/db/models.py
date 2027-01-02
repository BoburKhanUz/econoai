"""ORM models. Schema changes go through Alembic migrations (migrations/versions)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


JOB_STATUSES = ("queued", "running", "succeeded", "failed")


class Job(Base):
    """Background job (ADR-004: Postgres-backed queue, claimed with FOR UPDATE SKIP LOCKED)."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    type: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, server_default="3")
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(128))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"status IN {JOB_STATUSES}", name="jobs_status_check"),
        Index("jobs_queued_idx", "run_after", "id", postgresql_where=text("status = 'queued'")),
    )


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


USER_ROLES = ("user", "admin")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lower-cased
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(String(200), server_default="")
    role: Mapped[str] = mapped_column(String(16), server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    failed_logins: Mapped[int] = mapped_column(Integer, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint(f"role IN {USER_ROLES}", name="users_role_check"),)


class UserSession(Base):
    """Server-side session. Only the SHA-256 of the cookie token is stored."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str] = mapped_column(String(300), server_default="")


MESSAGE_ROLES = ("user", "assistant")
MESSAGE_STATUSES = ("complete", "partial", "error")


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200), server_default="")
    # Once true it never goes back: earlier messages would otherwise be sent to a cloud API as history.
    local_only: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    local_only_reason: Mapped[str | None] = mapped_column(String(32))  # user | sensitive_data
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_conversations_user_updated", "user_id", "updated_at"),)


class ChatMessage(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(String(16), server_default="complete")
    provider: Mapped[str | None] = mapped_column(String(32))
    model: Mapped[str | None] = mapped_column(String(200))
    locality: Mapped[str | None] = mapped_column(String(8))
    route_reason: Mapped[str | None] = mapped_column(String(40))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(40))
    privacy_flags: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Analysis turns (chat-first UI): the dataset the user attached, the run the assistant computed.
    analysis_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    dataset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("datasets.id", ondelete="SET NULL")
    )
    # Tool turns (ADR-028): what produced the answer and what it cites (user message: attached documents).
    tool: Mapped[str | None] = mapped_column(String(16))
    tool_data: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"role IN {MESSAGE_ROLES}", name="messages_role_check"),
        CheckConstraint(f"status IN {MESSAGE_STATUSES}", name="messages_status_check"),
        Index("ix_messages_conversation", "conversation_id", "id"),
    )


class ConnectorCache(Base):
    """Cached successful connector responses (normalized works), keyed without secrets (ADR-006)."""

    __tablename__ = "connector_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 of source + request
    source: Mapped[str] = mapped_column(String(32))
    request_url: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class JournalArticle(Base):
    """Description of an article of an open journal of Uzbekistan, harvested over OAI-PMH (ADR-039)."""

    __tablename__ = "journal_articles"

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # journal key + the site's own identifier
    journal: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(JSONB)
    year: Mapped[int | None] = mapped_column(Integer)
    doi: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    pdf_url: Mapped[str | None] = mapped_column(Text)  # only under a Creative Commons licence
    license: Mapped[str | None] = mapped_column(String(40))
    abstract: Mapped[str | None] = mapped_column(Text)
    # For searching: Latin letters, no apostrophes, titles and abstracts in every language of the record.
    title_text: Mapped[str] = mapped_column(Text)
    body_text: Mapped[str] = mapped_column(Text)
    author_text: Mapped[str] = mapped_column(Text)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    search: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('simple', title_text), 'A') || "
            "setweight(to_tsvector('simple', left(body_text, 200000)), 'C')",
            persisted=True,
        ),
    )
    author_search: Mapped[Any] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', author_text)", persisted=True)
    )

    __table_args__ = (
        Index("ix_journal_articles_search", "search", postgresql_using="gin"),
        Index("ix_journal_articles_author_search", "author_search", postgresql_using="gin"),
    )


class JournalHarvest(Base):
    """Up to when a journal was harvested to the end, by the clock of its site."""

    __tablename__ = "journal_harvests"

    journal: Mapped[str] = mapped_column(String(32), primary_key=True)
    harvested_until: Mapped[str] = mapped_column(String(32))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReadArticle(Base):
    """Full text of an openly licensed article the program has read, searched for every question (ADR-043).
    `embedding` (pgvector, of the title and the abstract, ADR-050) is handled in raw SQL."""

    __tablename__ = "read_articles"

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # connectors.fulltext.text_key
    work: Mapped[dict[str, Any]] = mapped_column(JSONB)  # as the database described it, with its provenance
    year: Mapped[int | None] = mapped_column(Integer)
    pdf_url: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(Text)
    pages: Mapped[list[str]] = mapped_column(JSONB)
    n_pages: Mapped[int] = mapped_column(Integer)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    search: Mapped[Any] = mapped_column(TSVECTOR)
    embedding_model: Mapped[str | None] = mapped_column(String(200))

    __table_args__ = (
        Index("ix_read_articles_search", "search", postgresql_using="gin"),
        Index("ix_read_articles_retrieved_at", "retrieved_at"),
    )


DOCUMENT_STATUSES = ("queued", "parsing", "ready", "failed")


class Document(Base):
    """Uploaded document (stage 2: PDF). The file itself lives under STORAGE_DIR."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    filename: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    pages: Mapped[int | None] = mapped_column(Integer)
    chunks: Mapped[int | None] = mapped_column(Integer)
    # Pages whose text was read by OCR (scanned, no text layer; ADR-020). 0 = none; NULL = not parsed yet.
    ocr_pages: Mapped[int | None] = mapped_column(Integer)
    articles: Mapped[int | None] = mapped_column(Integer)  # told apart in a collection (ADR-048)
    # Confidential documents are only ever answered by local models (set by the user or by detection).
    confidential: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    confidential_reason: Mapped[str | None] = mapped_column(String(32))  # user | sensitive_data
    privacy_flags: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    embedding_model: Mapped[str | None] = mapped_column(String(200))
    # The faculty library (ADR-037): an admin opened this document of theirs to every user.
    shared: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    job_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(f"status IN {DOCUMENT_STATUSES}", name="documents_status_check"),
        Index("ix_documents_user_created", "user_id", "created_at"),
        Index("ix_documents_shared", "created_at", postgresql_where=text("shared")),
    )


class DocumentChunk(Base):
    """A retrievable piece of a document. `embedding` (pgvector) and `tsv` are handled in raw SQL."""

    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE")
    )
    ord: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))  # text | table
    heading: Mapped[str] = mapped_column(Text, server_default="")
    content: Mapped[str] = mapped_column(Text)
    page_from: Mapped[int | None] = mapped_column(Integer)
    page_to: Mapped[int | None] = mapped_column(Integer)
    article: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # title, authors: part of a collection
    fts_text: Mapped[str] = mapped_column(Text)  # normalized (lower-case, apostrophes removed) for FTS

    __table_args__ = (Index("ix_document_chunks_doc_ord", "document_id", "ord"),)


DATASET_SOURCES = ("upload", "worldbank", "siat", "imf")


class Dataset(Base):
    """A user table (stage 3). Original file and the cleaned CSV live under STORAGE_DIR/datasets."""

    __tablename__ = "datasets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(16))
    filename: Mapped[str | None] = mapped_column(String(300))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))
    original_path: Mapped[str | None] = mapped_column(Text)
    data_path: Mapped[str] = mapped_column(Text)
    sheet: Mapped[str | None] = mapped_column(String(200))
    rows: Mapped[int] = mapped_column(Integer)
    columns: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB
    )  # name, original, type, missing, invalid, note
    report: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Provenance of imported data (source, retrieved_at, request_url, is_sample). Null for user uploads,
    # except a workbook that declares SIAT (CC BY 4.0) in a «Manba» sheet (app/datasets/declared_source.py).
    provenance: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    confidential: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    confidential_reason: Mapped[str | None] = mapped_column(String(32))  # user | sensitive_data
    privacy_flags: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"source IN {DATASET_SOURCES}", name="datasets_source_check"),
        Index("ix_datasets_user_created", "user_id", "created_at"),
    )


class AnalysisRun(Base):
    """One executed analysis tool call: exact parameters and computed result (reproducible, reportable)."""

    __tablename__ = "analysis_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("datasets.id", ondelete="CASCADE")
    )
    tool: Mapped[str] = mapped_column(String(32))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(
        String(16), server_default="manual"
    )  # manual | assistant | hypothesis
    question: Mapped[str | None] = mapped_column(Text)
    interpretation: Mapped[str | None] = mapped_column(Text)
    interpretation_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # provider, model, checks
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_analysis_runs_dataset_created", "dataset_id", "created_at"),)


class SavedWork(Base):
    """A work in the user's reference library (stage 4). `reference` is the normalized citation record."""

    __tablename__ = "saved_works"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(400))  # doi:<doi> or <source>:<source_id>; unique per user
    doi: Mapped[str | None] = mapped_column(String(300))
    reference: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The search result as shown (title, abstract, its own provenance); null when added by DOI only.
    work: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Where `reference` came from: crossref lookup (source, retrieved_at, request_url) or the search result.
    meta_provenance: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ux_saved_works_user_key", "user_id", "key", unique=True),
        Index("ix_saved_works_user_created", "user_id", "created_at"),
    )


RESEARCH_RUN_STATUSES = ("queued", "running", "done", "failed")


class ResearchRun(Base):
    """A deep research run (S5-4, ADR-016): executed by the worker job `deep_research`."""

    __tablename__ = "research_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"))
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), server_default="queued")
    # current node, sub-questions, counts (updated after every graph node)
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"status IN {RESEARCH_RUN_STATUSES}", name="research_runs_status_check"),
        Index("ix_research_runs_user_created", "user_id", "created_at"),
    )


AUDIT_ACTIONS = (
    "user_created",
    "role_changed",
    "deactivated",
    "activated",
    "password_reset",
    "document_shared",
    "document_unshared",
)


class AdminAuditEntry(Base):
    """What an admin did to an account or to the shared library (admin panel «Harakatlar tarixi»). Never holds
    a password.

    Emails are copied so an entry stays readable after the account it names is deleted (the ids then go
    NULL)."""

    __tablename__ = "admin_audit_log"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    actor_email: Mapped[str] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id", ondelete="SET NULL"))
    target_email: Mapped[str] = mapped_column(String(254))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(f"action IN {AUDIT_ACTIONS}", name="admin_audit_log_action_check"),
        Index("ix_admin_audit_log_created", "created_at"),
    )
