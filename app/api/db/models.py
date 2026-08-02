from datetime import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, Boolean
from sqlalchemy.types import JSON
from api.db.base import Base


class BaseModel(Base):
    __abstract__ = True

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class CalendarSource(BaseModel):
    __tablename__ = "calendar_sources"

    profile_id: Mapped[str] = mapped_column(
        ForeignKey("calendar_profiles.id", ondelete="CASCADE"), nullable=False
    )
    calendar_id: Mapped[str] = mapped_column(
        ForeignKey("calendars.id", ondelete="CASCADE"), nullable=False
    )

    profile = relationship(
        "CalendarProfile", back_populates="calendar_sources", lazy="joined"
    )
    calendar = relationship("Calendar", lazy="joined")

    ruleset: Mapped[JSON] = mapped_column(type_=JSON, nullable=False)


class Calendar(BaseModel):
    __tablename__ = "calendars"

    # Stable key from the YAML config file, used to match/upsert this row
    # across reloads — see api/config/. Null for calendars created directly
    # via the API (config-file reconciliation only touches rows that have
    # a slug, so the two management modes coexist).
    slug: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    # "caldav" or "ical" (external, URL-backed) or "local" (no URL — backed
    # by a .ics file Chronicle manages itself, see api/sync/local_store.py).
    # "caldav" and "local" are both writable/schedulable; "ical" is read-only.
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    # Null only for "local" calendars.
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CalendarProfile(BaseModel):
    __tablename__ = "calendar_profiles"

    # See Calendar.slug above — same config-file matching mechanism.
    slug: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    main_calendar_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendars.id", ondelete="SET NULL"), nullable=True
    )
    # Null means manual-only sync (via POST /profile/{id}/sync). Set together:
    # see profile/router.py's `_apply_sync_interval`.
    sync_interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    next_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Secret token for the public, unauthenticated `.ics` subscribe feed
    # (see api/feed/router.py) — the token in the URL is the auth.
    feed_token: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )

    calendar_sources = relationship(
        "CalendarSource",
        back_populates="profile",
        cascade="all, delete-orphan",
        lazy="joined",
    )

    main_calendar = relationship(
        "Calendar", foreign_keys=[main_calendar_id], lazy="joined"
    )

    tasks = relationship(
        "Task", back_populates="profile", cascade="all, delete-orphan", lazy="joined"
    )

    task_sync_config = relationship(
        "TaskSyncConfig",
        back_populates="profile",
        uselist=False,
        cascade="all, delete-orphan",
        lazy="joined",
    )


class TaskSyncConfig(BaseModel):
    __tablename__ = "task_sync_configs"

    profile_id: Mapped[str] = mapped_column(
        ForeignKey("calendar_profiles.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Calendar the scheduled tasks are written to. Must be the profile's main
    # calendar or one of its calendar sources (see _resolve_task_sync_target
    # in profile/tasks.py) — null means "use the profile's main calendar".
    target_calendar_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendars.id", ondelete="SET NULL"), nullable=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    work_start_hour: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    work_end_hour: Mapped[int] = mapped_column(Integer, default=17, nullable=False)

    profile = relationship(
        "CalendarProfile", back_populates="task_sync_config", lazy="joined"
    )


class Task(BaseModel):
    __tablename__ = "tasks"
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    not_before: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    profile_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendar_profiles.id", ondelete="SET NULL"), nullable=True
    )
    completed = mapped_column(Boolean, default=False, nullable=False)
    profile = relationship("CalendarProfile", lazy="joined")
