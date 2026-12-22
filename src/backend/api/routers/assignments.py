"""Задания и календарь дедлайнов."""

from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status

from backend.api.access import (
    assignment_access,
    can_delete_content,
    course_access,
    material_access,
)
from backend.api.dependencies import (
    AuthUser,
    Connection,
    check_is_teacher_or_admin,
    resolve_course_role,
)
from backend.api.errors import PROTECTED_ERRORS
from backend.db import methods
from backend.schemas.api import (
    AssignmentComment,
    AssignmentCommentCreate,
    AssignmentDataResponse,
    CourseAssignmentItem,
    DeadlineItem,
)
from backend.schemas.data import (
    AssignmentCreateRequest,
    AssignmentResponse,
    AssignmentUpdateRequest,
)
from backend.schemas.identity import SuccessResponse

router = APIRouter(tags=["Задания"], responses=PROTECTED_ERRORS)


def _format_score(value: Any) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


@router.get("/get_assignments", response_model=list[CourseAssignmentItem])
async def get_assignments(
    course_id: UUID | None = Query(None),
    lesson_id: UUID | None = Query(None),
    user: AuthUser = None,
    conn: Connection = None,
) -> list[dict[str, Any]]:
    if course_id is None and lesson_id is None:
        raise HTTPException(422, "Укажите course_id или lesson_id")
    if lesson_id is not None:
        lesson, staff = await material_access(conn, user, lesson_id)
        disc_id = lesson["discipline_id"]
        if course_id is not None and disc_id != course_id:
            raise HTTPException(422, "Урок не принадлежит указанному курсу")
    else:
        _, staff, _ = await course_access(conn, user, course_id)
        disc_id = course_id

    rows = await methods.get_assignments_by_discipline(
        conn,
        disc_id,
        user_id=user["id"],
        staff=staff,
        lesson_id=lesson_id,
    )
    return [{**row, "score": _format_score(row.get("score"))} for row in rows]


@router.get("/get_assignment_data", response_model=AssignmentDataResponse)
async def get_assignment_data(
    assignment_id: UUID = Query(...),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    assignment, material, staff = await assignment_access(conn, user, assignment_id)
    targets = await methods.get_assignment_targets(conn, assignment_id) if staff else []
    disc_id = assignment.get("discipline_id") or (
        material["discipline_id"] if material else None
    )
    discipline_title: str | None = None
    role: str | None = None
    if disc_id is not None:
        course = await methods.get_discipline_by_id(conn, disc_id)
        if course is not None:
            discipline_title = course.get("title")
            role = await resolve_course_role(
                conn,
                user["id"],
                disc_id,
                course=course,
            )
    return {
        "assignment": assignment,
        "targets": targets,
        "discipline_title": discipline_title,
        "role": role,
    }


@router.post(
    "/create_assignment",
    response_model=AssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_assignment(
    data: AssignmentCreateRequest,
    user: AuthUser,
    conn: Connection,
) -> dict[str, Any]:
    lesson = None
    if data.lesson_id is not None:
        lesson = await methods.get_lesson_by_id(conn, data.lesson_id)
        if lesson is None:
            raise HTTPException(404, "Материал не найден")
        disc_id = data.discipline_id or lesson["discipline_id"]
    else:
        disc_id = data.discipline_id
        course = await methods.get_discipline_by_id(conn, disc_id)
        if course is None:
            raise HTTPException(404, "Курс не найден")

    if not await check_is_teacher_or_admin(conn, user, disc_id):
        raise HTTPException(
            status_code=403, detail="Только преподаватель курса может создавать задания"
        )

    if lesson is not None and lesson["discipline_id"] != disc_id:
        raise HTTPException(422, "Урок не принадлежит указанному курсу")

    updates: dict[str, Any] = {}
    if data.discipline_id != disc_id:
        updates["discipline_id"] = disc_id
    if data.student_ids and data.target_type == "all":
        updates["target_type"] = "selective"
    if updates:
        data = data.model_copy(update=updates)

    resolved_members: list[UUID] = []
    if data.student_ids is not None:
        resolved_members, missing = await methods.resolve_course_member_ids(
            conn, disc_id, data.student_ids
        )
        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Студенты не найдены среди участников курса: {', '.join(str(m) for m in missing)}",
            )

    created = await methods.create_assignment(conn, data, created_by=user["id"])

    if data.student_ids is not None:
        targets = await methods.set_assignment_targets(
            conn, created["id"], resolved_members
        )
        created = {**created, "student_ids": [t["user_id"] for t in targets]}

    return created


@router.patch("/update_assignment", response_model=AssignmentResponse)
async def update_assignment(
    assignment_id: UUID = Query(...),
    data: AssignmentUpdateRequest = ...,
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    assignment = await methods.get_assignment_by_id(conn, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Задание не найдено")
    disc_id = assignment.get("discipline_id")
    if disc_id is None and assignment.get("lesson_id") is not None:
        lesson = await methods.get_lesson_by_id(conn, assignment["lesson_id"])
        if lesson is None:
            raise HTTPException(404, "Материал не найден")
        disc_id = lesson["discipline_id"]
    if disc_id is None:
        raise HTTPException(404, "Курс задания не найден")
    if not await check_is_teacher_or_admin(conn, user, disc_id):
        raise HTTPException(
            status_code=403,
            detail="Только преподаватель курса может редактировать задания",
        )

    if "lesson_id" in data.model_fields_set and data.lesson_id is not None:
        new_lesson = await methods.get_lesson_by_id(conn, data.lesson_id)
        if new_lesson is None:
            raise HTTPException(404, "Материал не найден")
        if new_lesson["discipline_id"] != disc_id:
            raise HTTPException(422, "Урок не принадлежит указанному курсу")

    if (
        data.student_ids is not None
        and data.target_type is None
        and assignment.get("target_type") != "selective"
    ):
        data = data.model_copy(update={"target_type": "selective"})

    resolved_members: list[UUID] | None = None
    if data.student_ids is not None:
        resolved_members, missing = await methods.resolve_course_member_ids(
            conn, disc_id, data.student_ids
        )
        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Студенты не найдены среди участников курса: {', '.join(str(m) for m in missing)}",
            )

    updated = await methods.update_assignment(conn, assignment_id, data)

    if resolved_members is not None:
        targets = await methods.set_assignment_targets(
            conn, assignment_id, resolved_members
        )
        updated = {**updated, "student_ids": [t["user_id"] for t in targets]}
    elif data.target_type == "all":
        await methods.clear_assignment_targets(conn, assignment_id)
        updated = {**updated, "student_ids": []}
    elif updated.get("target_type") == "selective":
        targets = await methods.get_assignment_targets(conn, assignment_id)
        updated = {**updated, "student_ids": [t["user_id"] for t in targets]}

    return updated


@router.delete("/delete_assignment", response_model=SuccessResponse)
async def delete_assignment(
    assignment_id: UUID = Query(...),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    assignment = await methods.get_assignment_by_id(conn, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Задание не найдено")
    disc_id = assignment.get("discipline_id")
    if disc_id is None and assignment.get("lesson_id") is not None:
        lesson = await methods.get_lesson_by_id(conn, assignment["lesson_id"])
        if lesson is None:
            raise HTTPException(404, "Материал не найден")
        disc_id = lesson["discipline_id"]
    if disc_id is None:
        raise HTTPException(404, "Курс задания не найден")
    if not await can_delete_content(conn, user, assignment, disc_id):
        raise HTTPException(403, "Удалять задание может его автор или создатель модуля")
    await methods.delete_assignment(conn, assignment_id)
    return {"ok": True}


@router.get("/get_calendar")
async def get_calendar(
    course_id: UUID = Query(...),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    _, staff, _ = await course_access(conn, user, course_id)
    deadlines = await methods.get_discipline_deadlines(conn, course_id)
    visible = []
    for item in deadlines:
        if staff:
            visible.append(item)
            continue
        try:
            await assignment_access(conn, user, item["id"])
            visible.append(item)
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
    return {"items": visible}


@router.get("/deadlines", response_model=list[DeadlineItem])
async def get_deadlines(
    limit: int = Query(10, ge=1, le=50),
    days: int | None = Query(None, ge=1, le=365),
    only_unsubmitted: bool = Query(True),
    role: Literal["student", "teacher", "all"] = Query("all"),
    user: AuthUser = None,
    conn: Connection = None,
) -> list[dict[str, Any]]:
    """Ближайшие дедлайны по всем курсам текущего пользователя."""
    return await methods.get_user_upcoming_deadlines(
        conn,
        user["id"],
        limit=limit,
        days=days,
        only_unsubmitted=only_unsubmitted,
        role=role,
    )


async def _check_thread(conn, user, assignment_id, student_id):
    assignment, material, _ = await assignment_access(conn, user, assignment_id)
    course_id = assignment.get("discipline_id") or material["discipline_id"]
    if student_id != user["id"]:
        role = await resolve_course_role(conn, user["id"], course_id)
        if role not in ("owner", "teacher"):
            raise HTTPException(403, "Нет доступа к переписке")
    if not await methods.is_assignment_student(conn, assignment_id, course_id, student_id):
        raise HTTPException(403, "Нет доступа к переписке")


@router.get(
    "/assignments/{assignment_id}/students/{student_id}/comments",
    response_model=list[AssignmentComment],
    summary="Последние 50 сообщений по заданию в порядке отправки",
)
async def list_comments(
    assignment_id: UUID,
    student_id: UUID,
    user: AuthUser,
    conn: Connection,
    before: int | None = Query(None, gt=0, le=9223372036854775807),
):
    await _check_thread(conn, user, assignment_id, student_id)
    return await methods.get_assignment_comments(conn, assignment_id, student_id, before)


@router.post(
    "/assignments/{assignment_id}/students/{student_id}/comments",
    response_model=AssignmentComment,
    status_code=201,
    summary="Отправить сообщение по заданию независимо от сдачи и оценки",
)
async def send_comment(
    assignment_id: UUID,
    student_id: UUID,
    data: AssignmentCommentCreate,
    user: AuthUser,
    conn: Connection,
):
    await _check_thread(conn, user, assignment_id, student_id)
    comment = await methods.add_assignment_comment(
        conn, assignment_id, student_id, user["id"], data
    )
    if comment["body"] != data.body:
        raise HTTPException(409, "Идентификатор сообщения уже использован")
    return comment
