from datetime import datetime
import uuid

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, Boolean
from sqlalchemy.types import JSON
from app.db.base import Base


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


class User(BaseModel):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(320), unique=True, index=True, nullable=False
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    fullname: Mapped[str] = mapped_column(String(255), nullable=True)

    calendars = relationship(
        "Calendar", back_populates="owner", cascade="all, delete-orphan"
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

    type: Mapped[str] = mapped_column(String(64), nullable=False)  # "caldav" or "ical"
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password: Mapped[str | None] = mapped_column(String(255), nullable=True)

    owner_id = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    owner = relationship("User", back_populates="calendars", lazy="joined")


class CalendarProfile(BaseModel):
    __tablename__ = "calendar_profiles"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    main_calendar_id: Mapped[str | None] = mapped_column(
        ForeignKey("calendars.id", ondelete="SET NULL"), nullable=True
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
