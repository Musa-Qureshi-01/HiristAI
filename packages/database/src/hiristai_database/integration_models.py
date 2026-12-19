"""Database models for Integration Hub, Email Intelligence, and Response Correlation (TASK-09A)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

JsonCol = JSONB().with_variant(
    __import__("sqlalchemy").JSON(),
    "sqlite",
)


class IntegrationConnection(Base):
    __tablename__ = "integration_connections"
    __table_args__ = (
        Index("ix_integ_conn_profile", "profile_id"),
        UniqueConstraint("profile_id", "provider", "external_account_id", name="uq_integ_conn_account"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    provider: Mapped[str] = mapped_column(String(32))  # google_gmail | microsoft_outlook
    external_account_id: Mapped[str] = mapped_column(String(255))
    account_email: Mapped[str] = mapped_column(String(320))
    scopes_json: Mapped[list] = mapped_column(JsonCol, default=list)
    status: Mapped[str] = mapped_column(String(32), default="active")  # active | reauth_required | disconnected
    health_status: Mapped[str] = mapped_column(String(32), default="healthy")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class OAuthState(Base):
    __tablename__ = "oauth_states"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    state_token: Mapped[str] = mapped_column(String(128), unique=True)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    provider: Mapped[str] = mapped_column(String(32))
    code_verifier: Mapped[str] = mapped_column(String(256))
    redirect_uri: Mapped[str] = mapped_column(String(512))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntegrationCredential(Base):
    __tablename__ = "integration_credentials"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE"), unique=True
    )
    encrypted_access_token: Mapped[str] = mapped_column(Text)
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    key_version: Mapped[str] = mapped_column(String(24), default="v1")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class IntegrationSyncCursor(Base):
    __tablename__ = "integration_sync_cursors"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE"), unique=True
    )
    cursor_type: Mapped[str] = mapped_column(String(32))  # history_id | delta_link
    cursor_value: Mapped[str] = mapped_column(Text, default="")
    lookback_days: Mapped[int] = mapped_column(Integer, default=30)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class IntegrationSyncRun(Base):
    __tablename__ = "integration_sync_runs"
    __table_args__ = (Index("ix_sync_runs_conn", "connection_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(24), default="running")  # running | completed | failed
    messages_fetched: Mapped[int] = mapped_column(Integer, default=0)
    messages_ingested: Mapped[int] = mapped_column(Integer, default=0)
    responses_classified: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RecruitmentMessage(Base):
    __tablename__ = "recruitment_messages"
    __table_args__ = (
        Index("ix_recruit_msg_profile_recv", "profile_id", "received_at"),
        UniqueConstraint("connection_id", "provider_message_id", name="uq_recruit_msg_dedup"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    connection_id: Mapped[UUID] = mapped_column(
        ForeignKey("integration_connections.id", ondelete="CASCADE")
    )
    provider_message_id: Mapped[str] = mapped_column(String(255))
    thread_id: Mapped[str] = mapped_column(String(255), default="")
    sender_email: Mapped[str] = mapped_column(String(320), default="")
    sender_name: Mapped[str] = mapped_column(String(255), default="")
    sender_domain: Mapped[str] = mapped_column(String(255), default="")
    subject: Mapped[str] = mapped_column(String(512), default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    sanitized_html: Mapped[str] = mapped_column(Text, default="")
    body_text: Mapped[str] = mapped_column(Text, default="")
    extracted_links_json: Mapped[list] = mapped_column(JsonCol, default=list)
    source_web_url: Mapped[str] = mapped_column(String(1024), default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResponseClassification(Base):
    __tablename__ = "response_classifications"
    __table_args__ = (Index("ix_resp_cls_profile_review", "profile_id", "needs_review"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("recruitment_messages.id", ondelete="CASCADE"), unique=True
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    category: Mapped[str] = mapped_column(String(48))
    classifier_version: Mapped[str] = mapped_column(String(32), default="det-v1")
    classification_source: Mapped[str] = mapped_column(String(24), default="deterministic")
    employer_name: Mapped[str] = mapped_column(String(255), default="")
    job_title: Mapped[str] = mapped_column(String(255), default="")
    requisition_id: Mapped[str] = mapped_column(String(128), default="")
    confirmation_id: Mapped[str] = mapped_column(String(128), default="")
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    interview_timezone: Mapped[str] = mapped_column(String(64), default="")
    meeting_url: Mapped[str] = mapped_column(String(1024), default="")
    requested_action: Mapped[str] = mapped_column(String(512), default="")
    evidence_refs_json: Mapped[list] = mapped_column(JsonCol, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResponseApplicationLink(Base):
    __tablename__ = "response_application_links"
    __table_args__ = (Index("ix_resp_app_links_cls", "classification_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    classification_id: Mapped[UUID] = mapped_column(
        ForeignKey("response_classifications.id", ondelete="CASCADE")
    )
    application_id: Mapped[UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE")
    )
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE")
    )
    link_source: Mapped[str] = mapped_column(String(24), default="deterministic")  # deterministic | manual
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(String(512), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

