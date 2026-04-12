from pydantic import BaseModel, EmailStr, Field, ConfigDict, AliasChoices

from datetime import datetime


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class User(BaseModel):
    email: str | None = None
    full_name: str | None = None
    disabled: bool | None = None


class UserInDB(User):
    hashed_password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Calendar(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    url: str
    username: str | None
    password: str | None


class CalendarCreate(BaseModel):
    type: str = Field(...)
    url: str = Field(...)
    username: str | None = Field(None)
    password: str | None = Field(None)


class CalendarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    type: str
    url: str
    username: str | None
    password: str | None


class CalendarProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: int
    name: str
    main_calendar_id: str | None


class CalendarProfileCreate(BaseModel):
    name: str = Field(...)
    main_calendar: CalendarCreate = Field(...)


class CalendarProfileUpdate(BaseModel):
    name: str | None = Field(None)


class ProfileCreate(BaseModel):
    name: str = Field(...)
    main_calendar_id: str = Field(
        ..., validation_alias=AliasChoices("main_calendar_id", "main_calendar")
    )


class ProfileReadShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    main_calendar_id: str | None


class ProfileReadFull(ProfileReadShort):
    main_calendar: CalendarRead | None


class Action(BaseModel):
    type: str
    field: dict


class Condition(BaseModel):
    field: str
    operator: str
    value: str


class Rule(BaseModel):
    enabled: bool
    conditions: list[Condition]
    actions: list[Action]


class Source(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    calendar_id: str
    calendar: CalendarRead
    ruleset: list[Rule]


class SourceCreate(BaseModel):
    calendar_id: str = Field(
        ..., validation_alias=AliasChoices("calendar_id", "calendar")
    )


class Task(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    completed: bool
    title: str
    description: str | None = None
    due_date: datetime | None = None
    duration: int = 30
    not_before: datetime | None = None
    priority: int = 3
    profile: ProfileReadShort | None = None
    profile_id: str | None = None


class CreateTask(BaseModel):
    title: str
    description: str | None = None
    due_date: datetime | None = None
    duration: int | None = 30
    not_before: datetime | None = None
    priority: int | None = 3
    profile_id: str | None = None


class UpdateTask(BaseModel):
    title: str | None = None
    description: str | None = None
    due_date: datetime | None = None
    duration: int | None = None
    not_before: datetime | None = None
    priority: int | None = None
    profile_id: str | None = None
    completed: bool | None = None


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    main_calendar: CalendarRead | None
    calendar_sources: list[Source] = []
    tasks: list[Task] = []


class TaskEvent(BaseModel):
    id: str
    title: str
    description: str | None = None
    start: datetime
    end: datetime
