from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.rate_limit import preview_rate_limiter


def test_get_and_update_profile(
    client: TestClient, guest_session_headers: dict[str, str]
) -> None:
    resp = client.get(f"{settings.API_V1_STR}/profile", headers=guest_session_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["daily_capacity_minutes"] == 360
    assert data["session_minutes"] == 25
    assert data["energy_peak"] == "morning"
    assert data["coaching_tone"] == "calm"
    assert data["theme"] == "blue"
    assert data["notification_preferences"] == {
        "morningBriefing": True,
        "timerAlerts": True,
        "quietHours": False,
    }

    update_resp = client.put(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
        json={
            "role": "developer",
            "about_text": "Building full-stack apps and ML pipelines.",
            "goals": ["Ship v1 cleanly"],
            "focus_categories": ["Deep Coding", "Code Review"],
            "daily_capacity_minutes": 420,
            "energy_peak": "afternoon",
            "session_minutes": 60,
            "coaching_tone": "direct",
            "onboarding_completed": True,
            "theme": "ice",
            "notification_preferences": {"morningBriefing": False},
        },
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["role"] == "developer"
    assert updated["daily_capacity_minutes"] == 420
    assert updated["energy_peak"] == "afternoon"
    assert updated["coaching_tone"] == "direct"
    assert updated["onboarding_completed"] is True
    assert updated["theme"] == "ice"
    assert updated["notification_preferences"] == {
        "morningBriefing": False,
        "timerAlerts": True,
        "quietHours": False,
    }

    partial_update = client.put(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
        json={"notification_preferences": {"quietHours": True}},
    )
    assert partial_update.status_code == 200
    partial = partial_update.json()
    assert partial["theme"] == "ice"
    assert partial["role"] == "developer"
    assert partial["notification_preferences"] == {
        "morningBriefing": False,
        "timerAlerts": True,
        "quietHours": True,
    }

    persisted = client.get(
        f"{settings.API_V1_STR}/profile", headers=guest_session_headers
    ).json()
    assert persisted["theme"] == "ice"
    assert persisted["notification_preferences"] == partial[
        "notification_preferences"
    ]

    invalid_theme = client.put(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
        json={"theme": "purple"},
    )
    assert invalid_theme.status_code == 422

    null_theme = client.put(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
        json={"theme": None},
    )
    assert null_theme.status_code == 422

    invalid_preference = client.put(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
        json={"notification_preferences": {"emailDigest": True}},
    )
    assert invalid_preference.status_code == 422


def test_extract_profile_authenticated(
    client: TestClient, guest_session_headers: dict[str, str]
) -> None:
    resp = client.post(
        f"{settings.API_V1_STR}/profile/extract",
        headers=guest_session_headers,
        json={
            "name": "Aarav",
            "role": "student",
            "text": "I am a CS student working 5 hours a day on thesis research and coursework in the evening.",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "student"
    assert data["energy_peak"] == "evening"
    assert data["daily_capacity_minutes"] == 300
    assert len(data["starter_tasks"]) >= 1
    assert data["source"] in ("ai", "rules")


def test_extract_preview_public_and_rate_limit(client: TestClient) -> None:
    preview_rate_limiter.clear()
    payload = {
        "name": "Maya",
        "role": "founder",
        "text": "Running a seed-stage SaaS startup, focused on customer calls and product roadmap.",
    }
    headers = {"x-forwarded-for": "198.51.100.42"}
    for _ in range(5):
        resp = client.post(
            f"{settings.API_V1_STR}/profile/extract-preview",
            json=payload,
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Maya"

    # 6th request within an hour must be rate-limited
    blocked = client.post(
        f"{settings.API_V1_STR}/profile/extract-preview",
        json=payload,
        headers=headers,
    )
    assert blocked.status_code == 429
    preview_rate_limiter.clear()


def test_export_and_delete_profile(
    client: TestClient, guest_session_headers: dict[str, str]
) -> None:
    export_resp = client.get(
        f"{settings.API_V1_STR}/profile/export",
        headers=guest_session_headers,
    )
    assert export_resp.status_code == 200
    exported = export_resp.json()
    assert "user" in exported
    assert "tasks" in exported
    assert "projects" in exported

    del_resp = client.delete(
        f"{settings.API_V1_STR}/profile",
        headers=guest_session_headers,
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["message"] == "Profile deleted"
