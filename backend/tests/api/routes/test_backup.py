import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_guest_backup_merge_is_idempotent_and_owner_scoped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "FASTAPI_ENV", "development")
    with TestClient(app) as source_client, TestClient(app) as destination_client:
        source = source_client.post(
            f"{settings.API_V1_STR}/guest/session",
            json={"full_name": "Backup Source"},
        )
        destination = destination_client.post(
            f"{settings.API_V1_STR}/guest/session",
            json={"full_name": "Backup Destination"},
        )
        assert source.status_code == 200
        assert destination.status_code == 200

        project = source_client.post(
            f"{settings.API_V1_STR}/projects/",
            json={"name": "Private project"},
        )
        assert project.status_code == 201
        task = source_client.post(
            f"{settings.API_V1_STR}/tasks/",
            json={
                "title": "Private task",
                "project_id": project.json()["id"],
                "estimated_minutes": 30,
            },
        )
        assert task.status_code == 201
        timer = source_client.post(
            f"{settings.API_V1_STR}/timer/sessions",
            json={"target_minutes": 25, "task_id": task.json()["id"]},
        )
        assert timer.status_code == 201

        backup = source_client.get(f"{settings.API_V1_STR}/profile/export")
        assert backup.status_code == 200
        assert backup.json()["focus_sessions"][0]["status"] == "paused"

        profile_update = source_client.put(
            f"{settings.API_V1_STR}/profile",
            json={
                "theme": "slate",
                "notification_preferences": {"timerAlerts": False},
            },
        )
        assert profile_update.status_code == 200
        backup = source_client.get(f"{settings.API_V1_STR}/profile/export")
        assert backup.status_code == 200
        backup_data = backup.json()

        first_import = destination_client.post(
            f"{settings.API_V1_STR}/backup/import",
            json={"backup": backup_data, "mode": "merge"},
        )
        assert first_import.status_code == 200
        assert first_import.json()["imported"]["projects"] == 1
        assert first_import.json()["imported"]["tasks"] == 1
        assert first_import.json()["imported"]["focus_sessions"] == 1

        second_import = destination_client.post(
            f"{settings.API_V1_STR}/backup/import",
            json={"backup": backup_data, "mode": "merge"},
        )
        assert second_import.status_code == 200
        assert second_import.json()["imported"]["tasks"] == 0
        assert second_import.json()["updated"]["tasks"] == 1

        destination_tasks = destination_client.get(
            f"{settings.API_V1_STR}/tasks/?page_size=100"
        )
        source_tasks = source_client.get(f"{settings.API_V1_STR}/tasks/?page_size=100")
        assert destination_tasks.json()["count"] == 1
        assert (
            destination_tasks.json()["data"][0]["owner_id"] == destination.json()["id"]
        )
        assert destination_tasks.json()["data"][0]["id"] != task.json()["id"]
        assert source_tasks.json()["count"] == 1

        imported_profile = destination_client.get(
            f"{settings.API_V1_STR}/profile"
        ).json()
        assert imported_profile["theme"] == "slate"
        assert imported_profile["notification_preferences"] == {
            "morningBriefing": True,
            "timerAlerts": False,
            "quietHours": False,
        }

        legacy_backup = {**backup_data, "profile": dict(backup_data["profile"])}
        legacy_backup["profile"].pop("theme")
        legacy_backup["profile"].pop("notification_preferences")
        legacy_import = destination_client.post(
            f"{settings.API_V1_STR}/backup/import",
            json={"backup": legacy_backup, "mode": "merge"},
        )
        assert legacy_import.status_code == 200
        assert destination_client.get(
            f"{settings.API_V1_STR}/profile"
        ).json()["theme"] == "slate"

        rejected_reset = destination_client.post(
            f"{settings.API_V1_STR}/backup/reset",
            json={"confirm": False},
        )
        assert rejected_reset.status_code == 400
        reset = destination_client.post(
            f"{settings.API_V1_STR}/backup/reset",
            json={"confirm": True},
        )
        assert reset.status_code == 200
        assert (
            destination_client.get(
                f"{settings.API_V1_STR}/tasks/?page_size=100"
            ).json()["count"]
            == 0
        )
