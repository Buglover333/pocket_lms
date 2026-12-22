"""Tests for POST /api/demo/start using FastAPI TestClient with mocked DB."""

from unittest.mock import AsyncMock, patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from backend.api.dependencies import get_connection
from backend.api.main import app


TEACHER_ID = UUID("00000000-0000-0000-0000-000000000101")
STUDENT_ID = UUID("00000000-0000-0000-0000-000000000102")
TEACHER_SESSION_ID = UUID("00000000-0000-0000-0000-000000000201")
STUDENT_SESSION_ID = UUID("00000000-0000-0000-0000-000000000202")


async def _dummy_conn():
    yield object()


@pytest.fixture
def client():
    app.dependency_overrides[get_connection] = _dummy_conn
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("role", "user_id", "session_id"),
    [
        ("teacher", TEACHER_ID, TEACHER_SESSION_ID),
        ("student", STUDENT_ID, STUDENT_SESSION_ID),
    ],
)
def test_demo_start_existing_user(client, role, user_id, session_id):
    with (
        patch("backend.api.routers.auth.ensure_token_configuration"),
        patch("backend.api.routers.auth.throttle", new=AsyncMock()),
        patch(
            "backend.api.routers.auth.identity.credentials_for_update",
            new=AsyncMock(return_value={"id": user_id}),
        ),
        patch(
            "backend.api.routers.auth.identity.create_session",
            new=AsyncMock(return_value={"id": session_id, "user_id": user_id}),
        ),
        patch("backend.api.routers.auth.identity.event", new=AsyncMock()) as event_mock,
    ):
        response = client.post("/api/demo/start", json={"role": role})

    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert body["token_type"] == "bearer"
    assert body["user_id"] == str(user_id)
    assert body["session_id"] == str(session_id)
    assert body["expires_in"] == 900
    assert "pocket_lms_refresh=" in response.headers.get("set-cookie", "")
    assert "httponly" in response.headers.get("set-cookie", "").lower()
    event_mock.assert_awaited_once()


def test_demo_start_creates_user_if_missing(client):
    create_user_mock = AsyncMock(return_value={"id": STUDENT_ID})
    with (
        patch("backend.api.routers.auth.ensure_token_configuration"),
        patch("backend.api.routers.auth.throttle", new=AsyncMock()),
        patch(
            "backend.api.routers.auth.identity.credentials_for_update",
            new=AsyncMock(return_value=None),
        ),
        patch("backend.api.routers.auth.methods.create_user", new=create_user_mock),
        patch(
            "backend.api.routers.auth.identity.create_session",
            new=AsyncMock(
                return_value={"id": STUDENT_SESSION_ID, "user_id": STUDENT_ID}
            ),
        ),
        patch("backend.api.routers.auth.identity.event", new=AsyncMock()),
    ):
        response = client.post("/api/demo/start", json={"role": "student"})

    assert response.status_code == 200
    create_user_mock.assert_awaited_once()
    assert response.json()["user_id"] == str(STUDENT_ID)


@pytest.mark.parametrize("payload", [{"role": "admin"}, {"role": ""}, {}])
def test_demo_start_invalid_role_returns_422(client, payload):
    response = client.post("/api/demo/start", json=payload)
    assert response.status_code == 422
