"""Общие зависимости подключения и проверки текущего пользователя."""

from collections.abc import AsyncIterator
from typing import Annotated, Any
from uuid import UUID

import psycopg
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.api.security import token_claims
from backend.db import identity, methods
from backend.db.connection import DatabaseConfigurationError, connection


async def get_connection() -> AsyncIterator[psycopg.AsyncConnection]:
    try:
        async with connection() as conn:
            yield conn
    except DatabaseConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except psycopg.OperationalError as exc:
        raise HTTPException(status_code=503, detail="База данных недоступна") from exc


Connection = Annotated[psycopg.AsyncConnection, Depends(get_connection)]
bearer = HTTPBearer(
    auto_error=False,
    description="Вставьте только access_token, без слова Bearer и без кавычек.",
)


async def require_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            401, "Требуется авторизация", headers={"WWW-Authenticate": "Bearer"}
        )
    token_claims(credentials.credentials)
    return credentials.credentials


async def require_auth_user(
    raw_token: Annotated[str, Depends(require_bearer_token)],
    conn: Connection,
) -> dict[str, Any]:
    uid, sid = token_claims(raw_token)
    user = await methods.get_user_by_id(conn, uid)
    if user is None or not await identity.session_user(conn, sid, uid):
        raise HTTPException(
            401,
            "Сессия завершена. Войдите снова",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user["_session_id"] = sid
    return user


AuthUser = Annotated[dict[str, Any], Depends(require_auth_user)]

# Точка интеграции: зависимость для работы с файлами и общими роутами
get_current_user = require_auth_user


async def require_current_user(user_id: UUID, user: AuthUser) -> dict[str, Any]:
    if user_id != user["id"]:
        raise HTTPException(403, "Нельзя запрашивать данные другого пользователя")
    return user


CurrentUser = Annotated[dict[str, Any], Depends(require_current_user)]


async def resolve_course_role(
    conn: psycopg.AsyncConnection,
    user_id: UUID,
    discipline_id: UUID,
    *,
    course: dict[str, Any] | None = None,
    members: list[dict[str, Any]] | None = None,
) -> str | None:
    """Единый helper для определения роли пользователя в курсе."""
    course_row = course or await methods.get_discipline_by_id(conn, discipline_id)
    if course_row is None:
        return None
    if course_row.get("author_id") == user_id:
        return "owner"
    module = (
        await methods.get_module_by_id(conn, course_row["module_id"])
        if course_row.get("module_id")
        else None
    )
    if module and module.get("curator_id") == user_id:
        return "owner"
    course_members = (
        members
        if members is not None
        else await methods.get_discipline_members(conn, discipline_id)
    )
    return methods.determine_course_role(user_id, course_row, course_members, module)


async def check_is_teacher_or_admin(
    conn: psycopg.AsyncConnection,
    user: dict[str, Any],
    discipline_id: UUID | None = None,
) -> bool:
    """Проверяет, является ли пользователь преподавателем курса или администратором."""
    if user.get("is_admin"):
        return True
    if discipline_id is None:
        disciplines = await methods.get_user_disciplines(
            conn, user["id"], active_only=True
        )
        return any(d.get("member_role") in ("owner", "teacher") for d in disciplines)
    role = await resolve_course_role(conn, user["id"], discipline_id)
    return role in ("owner", "teacher")
