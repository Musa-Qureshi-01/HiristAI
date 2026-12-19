from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Profile(Base):
    __tablename__ = "candidate_profiles"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    clerk_id: Mapped[str] = mapped_column(unique=True)
    preferences: Mapped[dict | None] = mapped_column(JSONB)
    resume_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("candidate_uploads.id", name="fk_current_resume", use_alter=True)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email: Mapped[str | None]
    event_time: Mapped[int] = mapped_column(BigInteger, default=0)
    event_id: Mapped[str] = mapped_column(default="")
    deleted: Mapped[bool] = mapped_column(default=False)


class Upload(Base):
    __tablename__ = "candidate_uploads"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    profile_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_profiles.id"), index=True
    )
    filename: Mapped[str] = mapped_column(String(255))
    digest: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    write_token: Mapped[UUID | None]
    write_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # A committed attempt gives cleanup a durable key even if object storage times out.
    @property
    def key(self) -> str:
        return f"profiles/{self.profile_id}/{self.id}"


class ParseStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PARSED = "parsed"
    FAILED = "failed"


class ResumeParse(Base):
    __tablename__ = "resume_parses"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'parsed', 'failed')",
            name="ck_resume_parse_status",
        ),
        Index("ix_resume_parse_status_due", "status", "next_attempt_at"),
    )

    upload_id: Mapped[UUID] = mapped_column(
        ForeignKey("candidate_uploads.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    attempt_count: Mapped[int] = mapped_column(server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    dispatch_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    claim_token: Mapped[UUID | None]
    claim_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(32))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))


from .application_models import (  # noqa: F401
    Application,
    ApplicationAnswer,
    ApplicationApproval,
    ApplicationDocument,
    ApplicationEvent,
    ApplicationQuestion,
    ApplicationRun,
    ApplicationVersion,
    CandidateAnswerBank,
    SubmissionReceipt,
)
from .integration_models import (  # noqa: F401
    IntegrationConnection,
    IntegrationCredential,
    IntegrationSyncCursor,
    IntegrationSyncRun,
    OAuthState,
    RecruitmentMessage,
    ResponseApplicationLink,
    ResponseClassification,
)
from .job_models import (  # noqa: F401
    Company,
    DiscoveryRun,
    Job,
    JobSource,
    JobSourceMapping,
    JobVerificationLog,
    OutboxEvent,
)
from .jobspy_models import (  # noqa: F401
    JobSpyBoardState,
    JobSpyFeedCheckpoint,
    JobSpyObservation,
    JobSpyPilotRun,
)
from .matching_models import (  # noqa: F401
    CandidateContextVersion,
    CandidateEmbedding,
    CandidateEvidence,
    CandidatePreferences,
    JobEmbedding,
    MatchEvaluation,
    MatchingRun,
    Recommendation,
    RecommendationFeedback,
    SkillTaxonomyEntry,
)
from .notification_models import (  # noqa: F401
    DigestRun,
    FollowupDraft,
    FollowupSchedule,
    JobAlertMatch,
    JobAlertRule,
    Notification,
    NotificationConsumerReceipt,
    NotificationDelivery,
    NotificationPreference,
    NotificationSchedule,
)
from .remote_feed_models import (  # noqa: F401
    RemoteFeedCheckpoint,
    RemoteFeedIndiaCheckpoint,
    RemoteFeedObservation,
    RemoteFeedOpening,
    RemoteFeedRun,
    RemoteFeedSource,
    RemoteFeedVerificationCheck,
    RemoteFeedVerificationEpoch,
)
from .resume_models import (  # noqa: F401
    CoverLetter,
    CoverLetterVersion,
    DocumentArtifact,
    Resume,
    ResumeAssessment,
    ResumeSuggestion,
    ResumeTemplate,
    ResumeVersion,
    TailoringRun,
)
from .tracking_models import (  # noqa: F401
    ApplicationNote,
    ApplicationTrackingRecord,
    Assessment,
    CalendarEventBinding,
    CalendarSyncCursor,
    CareerEvent,
    InterviewRound,
    RecruitmentOutcomeEvent,
)
