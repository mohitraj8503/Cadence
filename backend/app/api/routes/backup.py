from __future__ import annotations

import logging
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    AiOutput,
    FocusSession,
    Message,
    NotificationPreferences,
    Profile,
    ProfileUpdate,
    Project,
    Task,
    TaskEvent,
)

router = APIRouter(prefix="/backup", tags=["backup"])
logger = logging.getLogger(__name__)


class BackupUser(BaseModel):
    id: uuid.UUID
    full_name: str | None = None
    onboarding_completed: bool = False


class BackupBundle(BaseModel):
    backup_format_version: int = 1
    user: BackupUser
    profile: dict[str, Any] | None = None
    projects: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    task_events: list[dict[str, Any]] = Field(default_factory=list)
    focus_sessions: list[dict[str, Any]] = Field(default_factory=list)
    ai_outputs: list[dict[str, Any]] = Field(default_factory=list)


class BackupImportRequest(BaseModel):
    backup: BackupBundle
    mode: Literal["merge"] = "merge"


class BackupImportResult(BaseModel):
    mode: Literal["merge"]
    imported: dict[str, int]
    updated: dict[str, int]


class ResetDataRequest(BaseModel):
    confirm: bool


def _mapped_id(
    owner_id: uuid.UUID,
    source_owner_id: uuid.UUID,
    record_type: str,
    source_id: Any,
) -> uuid.UUID:
    record_id = uuid.UUID(str(source_id))
    if owner_id == source_owner_id:
        return record_id
    return uuid.uuid5(owner_id, f"cadence-backup:{record_type}:{record_id}")


@router.post("/import", response_model=BackupImportResult)
def import_backup(
    body: BackupImportRequest,
    session: SessionDep,
    current_user: CurrentUser,
) -> BackupImportResult:
    if body.backup.backup_format_version != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Unsupported backup format version",
        )

    backup = body.backup
    source_owner_id = backup.user.id
    imported = {
        "projects": 0,
        "tasks": 0,
        "task_events": 0,
        "focus_sessions": 0,
        "ai_outputs": 0,
    }
    updated = dict.fromkeys(imported, 0)
    project_ids: dict[uuid.UUID, uuid.UUID] = {}
    task_ids: dict[uuid.UUID, uuid.UUID] = {}

    try:
        current_user.full_name = backup.user.full_name or current_user.full_name
        current_user.onboarding_completed = (
            current_user.onboarding_completed or backup.user.onboarding_completed
        )
        session.add(current_user)

        if backup.profile is not None:
            profile = session.exec(
                select(Profile)
                .where(Profile.user_id == current_user.id)
                .with_for_update()
            ).first()
            if profile is None:
                profile = Profile(user_id=current_user.id)
            profile_update = ProfileUpdate.model_validate(backup.profile)
            profile_data = profile_update.model_dump(exclude_unset=True)
            preferences_update = profile_data.pop("notification_preferences", None)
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
                profile_data["notification_preferences"] = preferences
            profile.sqlmodel_update(profile_data)
            session.add(profile)

        for record in backup.projects:
            source_id = uuid.UUID(str(record["id"]))
            target_id = _mapped_id(
                current_user.id, source_owner_id, "project", source_id
            )
            project_ids[source_id] = target_id
            project = session.get(Project, target_id)
            if project is not None and project.owner_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A backup project conflicts with data owned by another user",
                )
            project_data = Project.model_validate(
                record,
                update={"id": target_id, "owner_id": current_user.id},
            )
            if project is None:
                project = project_data
                imported["projects"] += 1
            else:
                project.sqlmodel_update(
                    project_data.model_dump(exclude={"id", "owner_id"}),
                )
                updated["projects"] += 1
            session.add(project)

        for record in backup.tasks:
            source_id = uuid.UUID(str(record["id"]))
            target_id = _mapped_id(current_user.id, source_owner_id, "task", source_id)
            task_ids[source_id] = target_id
            task_data = dict(record)
            source_project_id = task_data.get("project_id")
            task_data["project_id"] = (
                project_ids.get(uuid.UUID(str(source_project_id)))
                if source_project_id
                else None
            )
            task = session.get(Task, target_id)
            if task is not None and task.owner_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A backup task conflicts with data owned by another user",
                )
            validated_task = Task.model_validate(
                task_data,
                update={"id": target_id, "owner_id": current_user.id},
            )
            if task is None:
                task = validated_task
                imported["tasks"] += 1
            else:
                task.sqlmodel_update(
                    validated_task.model_dump(exclude={"id", "owner_id"}),
                )
                updated["tasks"] += 1
            session.add(task)

        for record in backup.task_events:
            source_task_id = uuid.UUID(str(record["task_id"]))
            target_task_id = task_ids.get(source_task_id)
            if target_task_id is None:
                continue
            source_id = uuid.UUID(str(record["id"]))
            target_id = _mapped_id(
                current_user.id, source_owner_id, "task_event", source_id
            )
            event = session.get(TaskEvent, target_id)
            event_data = dict(record)
            event_data["task_id"] = target_task_id
            if event is not None and event.owner_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A backup event conflicts with data owned by another user",
                )
            validated_event = TaskEvent.model_validate(
                event_data,
                update={"id": target_id, "owner_id": current_user.id},
            )
            if event is None:
                event = validated_event
                imported["task_events"] += 1
            else:
                event.sqlmodel_update(
                    validated_event.model_dump(exclude={"id", "owner_id"}),
                )
                updated["task_events"] += 1
            session.add(event)

        for record in backup.focus_sessions:
            source_id = uuid.UUID(str(record["id"]))
            target_id = _mapped_id(
                current_user.id, source_owner_id, "focus_session", source_id
            )
            timer_data = dict(record)
            source_task_id = timer_data.get("task_id")
            timer_data["task_id"] = (
                task_ids.get(uuid.UUID(str(source_task_id))) if source_task_id else None
            )
            if timer_data.get("status") == "active":
                timer_data["status"] = "paused"
                timer_data["running_since"] = None
            timer = session.get(FocusSession, target_id)
            if timer is not None and timer.owner_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A backup timer conflicts with data owned by another user",
                )
            validated_timer = FocusSession.model_validate(
                timer_data,
                update={"id": target_id, "owner_id": current_user.id},
            )
            if timer is None:
                timer = validated_timer
                imported["focus_sessions"] += 1
            else:
                timer.sqlmodel_update(
                    validated_timer.model_dump(exclude={"id", "owner_id"}),
                )
                updated["focus_sessions"] += 1
            session.add(timer)

        for record in backup.ai_outputs:
            source_id = uuid.UUID(str(record["id"]))
            target_id = _mapped_id(
                current_user.id, source_owner_id, "ai_output", source_id
            )
            output = session.get(AiOutput, target_id)
            if output is not None and output.user_id != current_user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A backup AI record conflicts with data owned by another user",
                )
            validated_output = AiOutput.model_validate(
                record,
                update={"id": target_id, "user_id": current_user.id},
            )
            if output is None:
                output = validated_output
                imported["ai_outputs"] += 1
            else:
                output.sqlmodel_update(
                    validated_output.model_dump(exclude={"id", "user_id"}),
                )
                updated["ai_outputs"] += 1
            session.add(output)

        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except (SQLAlchemyError, ValueError, KeyError) as exc:
        session.rollback()
        logger.exception("Backup import failed for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Backup could not be imported",
        ) from exc

    return BackupImportResult(mode="merge", imported=imported, updated=updated)


@router.post("/reset", response_model=Message)
def reset_user_data(
    body: ResetDataRequest,
    session: SessionDep,
    current_user: CurrentUser,
) -> Message:
    if not body.confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit confirmation is required to reset data",
        )

    session.exec(delete(TaskEvent).where(TaskEvent.owner_id == current_user.id))
    session.exec(delete(Task).where(Task.owner_id == current_user.id))
    session.exec(delete(Project).where(Project.owner_id == current_user.id))
    session.exec(delete(FocusSession).where(FocusSession.owner_id == current_user.id))
    session.exec(delete(AiOutput).where(AiOutput.user_id == current_user.id))
    session.exec(delete(Profile).where(Profile.user_id == current_user.id))
    current_user.full_name = None
    current_user.onboarding_completed = False
    session.add(current_user)
    try:
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        logger.exception("Data reset failed for user %s", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Data could not be reset",
        ) from exc
    return Message(message="Your data has been reset")
