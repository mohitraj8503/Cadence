from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session, select

from app.api.deps import CurrentUser, SessionDep
from app.core.rate_limit import preview_rate_limiter
from app.models import (
    AiOutput,
    FocusSession,
    Message,
    NotificationPreferences,
    Profile,
    ProfileExtractRequest,
    ProfileExtractResponse,
    ProfilePublic,
    ProfileUpdate,
    Project,
    Task,
    TaskEvent,
    get_datetime_utc,
)
from app.services.profile_extractor import extract_profile_preview

router = APIRouter(prefix="/profile", tags=["profile"])

PREVIEW_LIMIT_PER_HOUR = 5
PREVIEW_WINDOW_SECONDS = 3600


def _get_or_create_profile(
    session: Session,
    user_id: Any,
    onboarding_completed: bool,
    *,
    lock: bool = False,
) -> Profile:
    statement = select(Profile).where(Profile.user_id == user_id)
    if lock:
        statement = statement.with_for_update()
    profile = session.exec(statement).first()
    if profile is None:
        profile = Profile(
            user_id=user_id,
            onboarding_completed=onboarding_completed,
        )
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


@router.get("", response_model=ProfilePublic)
def read_profile(session: SessionDep, current_user: CurrentUser) -> Any:
    """Get current user's profile, creating a default one if needed."""
    return _get_or_create_profile(
        session, current_user.id, current_user.onboarding_completed
    )


@router.put("", response_model=ProfilePublic)
def update_profile(
    *, session: SessionDep, current_user: CurrentUser, profile_in: ProfileUpdate
) -> Any:
    """Update current user's profile and personalisation preferences."""
    profile = _get_or_create_profile(
        session, current_user.id, current_user.onboarding_completed, lock=True
    )
    update_data = profile_in.model_dump(exclude_unset=True)
    preferences_update = update_data.pop("notification_preferences", None)
    if preferences_update is not None:
        preferences = NotificationPreferences.model_validate(
            profile.notification_preferences
        ).model_dump()
        preferences.update(
            {
                key: value
                for key, value in preferences_update.items()
                if value is not None
            }
        )
        update_data["notification_preferences"] = preferences
    profile.sqlmodel_update(update_data, update={"updated_at": get_datetime_utc()})
    session.add(profile)

    if "onboarding_completed" in update_data and update_data["onboarding_completed"] is not None:
        current_user.onboarding_completed = bool(update_data["onboarding_completed"])
        session.add(current_user)

    session.commit()
    session.refresh(profile)
    return profile


@router.post("/extract", response_model=ProfileExtractResponse)
def extract_profile(
    *, current_user: CurrentUser, body: ProfileExtractRequest
) -> ProfileExtractResponse:
    """Extract structured profile & starter tasks from free-text intro (authenticated)."""
    return extract_profile_preview(
        name=body.name or current_user.full_name,
        role=body.role,
        text=body.text,
    )


@router.post("/extract-preview", response_model=ProfileExtractResponse)
def extract_profile_public_preview(
    request: Request, body: ProfileExtractRequest
) -> ProfileExtractResponse:
    """Public profile extraction preview, rate-limited 5 requests/hour/IP, nothing stored."""
    ip = _client_ip(request)
    if not preview_rate_limiter.allow(
        f"extract-preview:{ip}",
        limit=PREVIEW_LIMIT_PER_HOUR,
        window_seconds=PREVIEW_WINDOW_SECONDS,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later or sign up to continue.",
        )
    return extract_profile_preview(name=body.name, role=body.role, text=body.text)


@router.get("/export")
def export_profile_data(session: SessionDep, current_user: CurrentUser) -> dict[str, Any]:
    """Export all user profile, project, task, and event data as JSON."""
    profile = session.exec(
        select(Profile).where(Profile.user_id == current_user.id)
    ).first()
    projects = session.exec(
        select(Project).where(Project.owner_id == current_user.id)
    ).all()
    tasks = session.exec(
        select(Task).where(Task.owner_id == current_user.id)
    ).all()
    events = session.exec(
        select(TaskEvent).where(TaskEvent.owner_id == current_user.id)
    ).all()
    focus_sessions = session.exec(
        select(FocusSession).where(FocusSession.owner_id == current_user.id)
    ).all()
    ai_outputs = session.exec(
        select(AiOutput).where(AiOutput.user_id == current_user.id)
    ).all()
    exported_focus_sessions = []
    now = get_datetime_utc()
    for timer in focus_sessions:
        timer_data = timer.model_dump(mode="json")
        if timer.running_since is not None:
            running_since = timer.running_since
            if running_since.tzinfo is None:
                running_since = running_since.replace(tzinfo=now.tzinfo)
            timer_data["elapsed_seconds"] = min(
                timer.target_seconds,
                timer.elapsed_seconds
                + max(0, int((now - running_since).total_seconds())),
            )
            timer_data["status"] = "paused"
            timer_data["running_since"] = None
        exported_focus_sessions.append(timer_data)

    return {
        "backup_format_version": 1,
        "exported_at": get_datetime_utc().isoformat(),
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "onboarding_completed": current_user.onboarding_completed,
            "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        },
        "profile": profile.model_dump(mode="json") if profile else None,
        "projects": [p.model_dump(mode="json") for p in projects],
        "tasks": [t.model_dump(mode="json") for t in tasks],
        "task_events": [e.model_dump(mode="json") for e in events],
        "focus_sessions": exported_focus_sessions,
        "ai_outputs": [output.model_dump(mode="json") for output in ai_outputs],
    }


@router.delete("", response_model=Message)
def delete_profile(session: SessionDep, current_user: CurrentUser) -> Message:
    """Delete current user's profile and reset onboarding state."""
    profile = session.exec(
        select(Profile).where(Profile.user_id == current_user.id)
    ).first()
    if profile is not None:
        session.delete(profile)
    current_user.onboarding_completed = False
    session.add(current_user)
    session.commit()
    return Message(message="Profile deleted")
