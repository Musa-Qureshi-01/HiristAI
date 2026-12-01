from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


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

    # A committed attempt gives cleanup a durable key even if object storage times out.
    @property
    def key(self) -> str:
        return f"profiles/{self.profile_id}/{self.id}"
