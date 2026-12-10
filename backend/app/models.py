import uuid
from datetime import UTC, datetime
from typing import Any, Literal, Optional

from pydantic import ConfigDict, EmailStr
from sqlalchemy import JSON, Column, Index, String, text
from sqlmodel import Field, Relationship, SQLModel

TaskStatus = Literal["todo", "in_progress", "done"]
TaskPriority = Literal["low", "medium", "high", "urgent"]
TaskEventType = Literal["created", "updated", "started", "completed", "priority_changed"]


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
    onboarding_completed: bool = False


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)
    onboarding_completed: bool | None = None


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    projects: list[Project] = Relationship(
        back_populates="owner", cascade_delete=True
    )
    tasks: list[Task] = Relationship(back_populates="owner", cascade_delete=True)
    task_events: list[TaskEvent] = Relationship(
        back_populates="owner", cascade_delete=True
    )
    profile: Optional["Profile"] = Relationship(  # noqa: UP037, UP045
        back_populates="user", cascade_delete=True
    )


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


# Projects
class ProjectBase(SQLModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    color: str = Field(default="#6366F1", max_length=32)
    archived: bool = False


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    color: str | None = Field(default=None, max_length=32)
    archived: bool | None = None


class Project(ProjectBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    owner: User | None = Relationship(back_populates="projects")
    tasks: list[Task] = Relationship(
        back_populates="project", cascade_delete=True
    )


class ProjectPublic(ProjectBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProjectsPublic(SQLModel):
    data: list[ProjectPublic]
    count: int


# Tasks
class TaskBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    status: str = Field(default="todo", max_length=32)
    priority: str = Field(default="medium", max_length=32)
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    due_date: datetime | None = None
    project_id: uuid.UUID | None = Field(
        default=None, foreign_key="project.id", ondelete="SET NULL", index=True
    )


class TaskCreate(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    status: TaskStatus = "todo"
    priority: TaskPriority | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    due_date: datetime | None = None
    project_id: uuid.UUID | None = None


class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    due_date: datetime | None = None
    project_id: uuid.UUID | None = None


class TaskPriorityUpdate(SQLModel):
    priority: TaskPriority


class Task(TaskBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    predicted_priority: str | None = Field(default=None, max_length=32)
    priority_confidence: float | None = Field(default=None)
    priority_reasons: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    owner: User | None = Relationship(back_populates="tasks")
    project: Project | None = Relationship(back_populates="tasks")
    events: list[TaskEvent] = Relationship(
        back_populates="task", cascade_delete=True
    )


class TaskPublic(TaskBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    predicted_priority: str | None = None
    priority_confidence: float | None = None
    priority_reasons: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class TasksPublic(SQLModel):
    data: list[TaskPublic]
    count: int


# Task Events
class TaskEvent(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    task_id: uuid.UUID = Field(
        foreign_key="task.id", nullable=False, ondelete="CASCADE", index=True
    )
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    event_type: str = Field(max_length=32)
    detail: str | None = Field(default=None, max_length=500)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    task: Task | None = Relationship(back_populates="events")
    owner: User | None = Relationship(back_populates="task_events")


# Generic message
class Message(SQLModel):
    message: str


# Profile & Personalisation
EnergyPeak = Literal["morning", "afternoon", "evening"]
CoachingTone = Literal["calm", "direct", "encouraging"]
ThemeName = Literal["blue", "ice", "slate"]


class NotificationPreferences(SQLModel):
    model_config = ConfigDict(extra="forbid")

    morningBriefing: bool = True
    timerAlerts: bool = True
    quietHours: bool = False


class NotificationPreferencesUpdate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    morningBriefing: bool | None = None
    timerAlerts: bool | None = None
    quietHours: bool | None = None


class ProfileBase(SQLModel):
    role: str | None = Field(default=None, max_length=64)
    about_text: str | None = Field(default=None, max_length=2000)
    goals: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    work_days: list[int] = Field(
        default_factory=lambda: [0, 1, 2, 3, 4],
        sa_column=Column(JSON, nullable=False, server_default="[0, 1, 2, 3, 4]"),
    )
    work_start: str = Field(default="09:00", max_length=5)
    work_end: str = Field(default="18:00", max_length=5)
    daily_capacity_minutes: int = Field(default=360, ge=0, le=1440)
    energy_peak: str = Field(default="morning", max_length=32)
    session_minutes: int = Field(default=25, ge=5, le=240)
    coaching_tone: str = Field(default="calm", max_length=32)
    focus_categories: list[str] = Field(
        default_factory=list,
        sa_column=Column(JSON, nullable=False, server_default="[]"),
    )
    theme: ThemeName = Field(
        default="blue",
        sa_column=Column(String(length=16), nullable=False, server_default="blue"),
    )
    notification_preferences: dict[str, bool] = Field(
        default_factory=lambda: {
            "morningBriefing": True,
            "timerAlerts": True,
            "quietHours": False,
        },
        sa_column=Column(
            JSON,
            nullable=False,
            server_default=(
                '{"morningBriefing": true, "timerAlerts": true, "quietHours": false}'
            ),
        ),
    )
    onboarding_completed: bool = False


class Profile(ProfileBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id",
        nullable=False,
        unique=True,
        ondelete="CASCADE",
        index=True,
    )
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    updated_at: datetime | None = Field(default_factory=get_datetime_utc)
    user: User | None = Relationship(back_populates="profile")


class ProfileUpdate(SQLModel):
    role: str | None = Field(default=None, max_length=64)
    about_text: str | None = Field(default=None, max_length=2000)
    goals: list[str] | None = None
    work_days: list[int] | None = None
    work_start: str | None = Field(default=None, max_length=5)
    work_end: str | None = Field(default=None, max_length=5)
    daily_capacity_minutes: int | None = Field(default=None, ge=0, le=1440)
    energy_peak: EnergyPeak | None = None
    session_minutes: int | None = Field(default=None, ge=5, le=240)
    coaching_tone: CoachingTone | None = None
    focus_categories: list[str] | None = None
    onboarding_completed: bool | None = None
    theme: ThemeName = "blue"
    notification_preferences: NotificationPreferencesUpdate | None = None


class ProfilePublic(SQLModel):
    id: uuid.UUID
    user_id: uuid.UUID
    role: str | None = None
    about_text: str | None = None
    goals: list[str] = Field(default_factory=list)
    work_days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    work_start: str = "09:00"
    work_end: str = "18:00"
    daily_capacity_minutes: int = 360
    energy_peak: str = "morning"
    session_minutes: int = 25
    coaching_tone: str = "calm"
    focus_categories: list[str] = Field(default_factory=list)
    theme: ThemeName = "blue"
    notification_preferences: NotificationPreferences = Field(
        default_factory=NotificationPreferences
    )
    onboarding_completed: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProfileExtractRequest(SQLModel):
    name: str | None = Field(default=None, max_length=120)
    role: str | None = Field(default=None, max_length=64)
    text: str = Field(min_length=1, max_length=2000)


class ProfileExtractStarterTask(SQLModel):
    title: str
    estimated_minutes: int = 45
    priority: TaskPriority = "medium"
    category: str = "General"


class ProfileExtractResponse(SQLModel):
    name: str | None = None
    role: str
    about_text: str
    goals: list[str]
    focus_categories: list[str]
    work_days: list[int]
    work_start: str
    work_end: str
    daily_capacity_minutes: int
    energy_peak: EnergyPeak
    session_minutes: int
    coaching_tone: CoachingTone
    starter_tasks: list[ProfileExtractStarterTask]
    source: Literal["ai", "rules"]


class AiOutput(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    kind: str = Field(max_length=32)
    source: str = Field(max_length=16)
    payload: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON, nullable=False, server_default="{}"),
    )
    created_at: datetime | None = Field(default_factory=get_datetime_utc)


class GuestSession(SQLModel, table=True):
    __tablename__ = "guestsession"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    token_hash: str = Field(unique=True, index=True, max_length=64)
    created_at: datetime = Field(default_factory=get_datetime_utc)
    last_seen_at: datetime = Field(default_factory=get_datetime_utc)
    expires_at: datetime


class FocusSession(SQLModel, table=True):
    __tablename__ = "focussession"
    __table_args__ = (
        Index(
            "uq_focussession_active_owner",
            "owner_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE", index=True
    )
    task_id: uuid.UUID | None = Field(
        default=None, foreign_key="task.id", ondelete="SET NULL", index=True
    )
    target_seconds: int = Field(default=1500, ge=60, le=14400)
    elapsed_seconds: int = Field(default=0, ge=0)
    status: str = Field(default="active", max_length=16, index=True)
    running_since: datetime | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    completed_at: datetime | None = None
