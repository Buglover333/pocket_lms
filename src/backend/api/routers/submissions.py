"""Сдача заданий, проверка и журнал оценок."""

from asyncio import to_thread
from datetime import datetime, timezone
from decimal import Decimal
import logging
from typing import Any
from uuid import UUID, uuid4

import psycopg
from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)

from backend.api.access import assignment_access, course_access, submission_access
from backend.api.dependencies import (
    AuthUser,
    Connection,
    ShortAuthUser,
    check_is_teacher_or_admin,
    open_db_connection,
)
from backend.api.errors import PROTECTED_ERRORS
from backend.db import methods
from backend.s3 import storage
from backend.schemas.api import (
    AssignmentStudentSubmissionResponse,
    GradeResponse,
    GradeSubmissionRequest,
    RecentSubmissionItem,
    SubmissionDataResponse,
    SubmissionsResponse,
)
from backend.schemas.data import (
    FileCreateRequest,
    SubmissionCreateRequest,
    SubmissionResponse,
    SubmissionReviewRequest,
    SubmissionUpdateRequest,
)
from backend.services.file_validation import validate_and_spool_upload

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Сдачи и оценки"], responses=PROTECTED_ERRORS)

GRADED_CONFLICT_DETAIL = "Работа уже оценена, замена файла невозможна"


def _format_score(value: Any) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return int(value) if value == int(value) else float(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _assignment_discipline_id(assignment: dict[str, Any], material: dict[str, Any] | None = None) -> UUID | None:
    return assignment.get("discipline_id") or (material["discipline_id"] if material else None)


@router.post(
    "/submit_work",
    response_model=SubmissionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_work(
    data: SubmissionCreateRequest,
    user: AuthUser,
    conn: Connection,
) -> dict[str, Any]:
    if data.submitted_by != user["id"] and not user.get("is_admin"):
        raise HTTPException(
            status_code=403, detail="Нельзя сдать работу от чужого имени"
        )
    if (
        data.status
        and data.status in ("graded", "returned")
        and not user.get("is_admin")
    ):
        raise HTTPException(
            status_code=403,
            detail="Студент не может выставлять статус проверки 'graded' или 'returned'",
        )
    if not user.get("is_admin"):
        data = data.model_copy(update={"status": "submitted"})
    assignment, material, staff = await assignment_access(
        conn, user, data.assignment_id
    )
    disc_id = _assignment_discipline_id(assignment, material)
    if not user.get("is_admin"):
        _, _, member = await course_access(conn, user, disc_id)
        if member is None or member["role"] != "student":
            raise HTTPException(403, "Сдавать работу может назначенный студент")
        if assignment["is_team_work"]:
            team = (
                await methods.get_team_by_id(conn, data.team_id)
                if data.team_id
                else None
            )
            if (
                not team
                or team["discipline_id"] != disc_id
                or member.get("team_id") != data.team_id
            ):
                raise HTTPException(403, "Вы не участник указанной команды курса")
        elif data.team_id is not None:
            raise HTTPException(
                422, "Для индивидуального задания team_id не передаётся"
            )
    try:
        return await methods.submit_work_atomic(
            conn,
            discipline_id=disc_id,
            data=data,
            user_id=user["id"],
            is_admin=bool(user.get("is_admin")),
            is_team_work=bool(assignment.get("is_team_work", False)),
            due_date=assignment.get("due_date"),
        )
    except methods.SubmissionGradedError as exc:
        raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL) from exc
    except methods.SubmissionFileAccessError as exc:
        raise HTTPException(
            403, "Нет доступа к вложениям или загрузка не завершена"
        ) from exc
    except methods.SubmissionAlreadyExistsError as exc:
        raise HTTPException(
            status_code=409,
            detail="Работа по этому заданию уже сдана; для замены файла используйте /api/assignments/{assignment_id}/submit или /api/resubmit_work",
        ) from exc
    except psycopg.errors.UniqueViolation as exc:
        raise HTTPException(
            status_code=409,
            detail="Параллельная отправка работы, повторите попытку",
        ) from exc


@router.post(
    "/assignments/{assignment_id}/submit",
    response_model=SubmissionDataResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_submission_file(
    assignment_id: UUID,
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    answer_text: str | None = Form(None),
    team_id: UUID | None = Form(None),
    user: ShortAuthUser = None,
) -> dict[str, Any]:
    """Загрузка или свободная замена файла сдачи в S3 до выставления оценки."""
    # Step 1: Fast pre-check SELECT on a short-lived DB connection that closes BEFORE S3 I/O.
    async with open_db_connection(request) as conn:
        assignment, material, _ = await assignment_access(conn, user, assignment_id)
        disc_id = _assignment_discipline_id(assignment, material)
        is_team_work = bool(assignment.get("is_team_work", False))
        due_date = assignment.get("due_date")
        if not user.get("is_admin"):
            _, _, member = await course_access(conn, user, disc_id)
            if member is None or member["role"] != "student":
                raise HTTPException(403, "Сдавать работу может назначенный студент")
            if is_team_work:
                team = (
                    await methods.get_team_by_id(conn, team_id)
                    if team_id is not None
                    else None
                )
                if (
                    not team
                    or team["discipline_id"] != disc_id
                    or member.get("team_id") != team_id
                ):
                    raise HTTPException(403, "Вы не участник указанной команды курса")
            elif team_id is not None:
                raise HTTPException(
                    422, "Для индивидуального задания team_id не передаётся"
                )

        if await methods.has_graded_submission(
            conn,
            assignment_id,
            user["id"],
            is_team_work=is_team_work,
            team_id=team_id,
        ):
            raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL)

        existing = await methods.get_latest_student_submission(
            conn, assignment_id, user["id"]
        )
        if existing is not None and (
            existing["status"] == "graded" or existing.get("score") is not None
        ):
            raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL)

    # DB connection is now completely CLOSED before file validation & S3 network upload.

    # Step 2: Validate UploadFile in-place in worker thread (0 < size <= 25 MB, allowlist, magic bytes, OOXML).
    validated = await validate_and_spool_upload(file)
    target_submission_id = existing["id"] if existing is not None else uuid4()
    new_s3_key = f"submissions/{target_submission_id}/{uuid4().hex}_{validated.safe_filename}"

    # Step 3: Upload new object to S3 under a fresh unique key (never overwrite old key).
    try:
        bucket = await to_thread(
            storage.upload_fileobj,
            new_s3_key,
            validated.spool_file,
            validated.mime_type,
        )
    finally:
        validated.close()

    # Step 4: Separate short-lived DB connection for atomic FOR UPDATE + file swap + COMMIT.
    file_req = FileCreateRequest(
        uploader_id=user["id"],
        submission_id=target_submission_id,
        file_type=validated.file_type,
        url=f"s3://{bucket}/{new_s3_key}",
        file_name=validated.display_name,
        size_bytes=validated.size_bytes,
        mime_type=validated.mime_type,
        meta={
            "storage": "s3",
            "bucket": bucket,
            "key": new_s3_key,
            "s3_key": new_s3_key,
            "upload_status": "ready",
        },
    )
    try:
        async with open_db_connection(request) as conn:
            submission_row, file_row, old_s3_objects, created = (
                await methods.replace_submission_file_atomic(
                    conn,
                    submission_id=target_submission_id,
                    assignment_id=assignment_id,
                    submitted_by=user["id"],
                    team_id=team_id,
                    answer_text=answer_text,
                    due_date=due_date,
                    file_data=file_req,
                    is_team_work=is_team_work,
                )
            )
    except methods.SubmissionGradedError as exc:
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            new_s3_key,
            context="orphan-after-graded-race",
        )
        raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL) from exc
    except psycopg.errors.UniqueViolation as exc:
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            new_s3_key,
            context="orphan-after-concurrent-insert",
        )
        raise HTTPException(
            status_code=409, detail="Параллельная отправка работы, повторите попытку"
        ) from exc
    except Exception as exc:
        logger.exception(
            "Database error while saving submission file; cleaning up orphan S3 key=%s",
            new_s3_key,
        )
        await to_thread(
            storage.delete_object_best_effort,
            bucket,
            new_s3_key,
            context="orphan-after-db-error",
        )
        raise HTTPException(
            status_code=500, detail="Не удалось сохранить сдачу, повторите попытку"
        ) from exc
    except BaseException:
        # Handle asyncio.CancelledError / task cancellation without leaking orphan S3 object.
        storage.delete_object_best_effort(
            bucket,
            new_s3_key,
            context="orphan-after-cancelled",
        )
        raise

    # Step 5: Strictly AFTER PostgreSQL COMMIT and connection close, delete old S3 keys (best-effort).
    for old_bucket, old_key in old_s3_objects:
        if old_key != new_s3_key:
            await to_thread(
                storage.delete_object_best_effort,
                old_bucket,
                old_key,
                context="post-commit-old-file-cleanup",
            )

    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return {"submission": submission_row, "files": [file_row]}


@router.post("/resubmit_work", response_model=SubmissionResponse)
async def resubmit_work(
    submission_id: UUID = Query(...),
    data: SubmissionUpdateRequest = ...,
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    submission = await methods.get_submission_by_id(conn, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")
    if submission["submitted_by"] != user["id"] and not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Нельзя изменять чужую работу")

    if (
        data.status
        and data.status in ("graded", "returned")
        and not user.get("is_admin")
    ):
        raise HTTPException(
            status_code=403,
            detail="Студент не может менять статус на 'graded' или 'returned'",
        )

    if data.status is None or not user.get("is_admin"):
        data = data.model_copy(update={"status": "submitted"})

    _, assignment, _ = await submission_access(conn, user, submission_id)
    if (
        submission["status"] == "graded" or submission.get("score") is not None
    ) and not user.get("is_admin"):
        raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL)

    try:
        updated, old_s3_objects = await methods.resubmit_work_atomic(
            conn,
            submission_id=submission_id,
            user_id=user["id"],
            is_admin=bool(user.get("is_admin")),
            data=data,
            due_date=assignment.get("due_date"),
        )
    except methods.SubmissionGradedError as exc:
        raise HTTPException(status_code=409, detail=GRADED_CONFLICT_DETAIL) from exc
    except methods.SubmissionFileAccessError as exc:
        raise HTTPException(
            403, "Нет доступа к вложениям или загрузка не завершена"
        ) from exc

    if updated is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")

    for old_bucket, old_key in old_s3_objects:
        await to_thread(
            storage.delete_object_best_effort,
            old_bucket,
            old_key,
            context="post-commit-resubmit-cleanup",
        )
    return updated


@router.get("/get_submissions", response_model=SubmissionsResponse)
async def get_submissions(
    assignment_id: UUID = Query(...),
    student_id: UUID | None = Query(None),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    assignment, material, staff = await assignment_access(conn, user, assignment_id)
    disc_id = _assignment_discipline_id(assignment, material)
    target_id = student_id or user["id"]
    if target_id != user["id"] and not staff:
        raise HTTPException(403, "Нельзя запрашивать сдачи другого студента")
    if target_id != user["id"]:
        members = await methods.get_discipline_members(conn, disc_id)
        if not any(
            m["user_id"] == target_id
            and m.get("status") == "active"
            and m.get("role") == "student"
            for m in members
        ):
            raise HTTPException(403, "Студент не является участником курса")
    submissions = await methods.get_user_submissions(conn, target_id, assignment_id)
    return {"items": submissions}


@router.get(
    "/submissions/recent",
    response_model=list[RecentSubmissionItem],
    responses={
        200: {
            "headers": {
                "X-Total-Count": {
                    "description": "Общее количество сдач до применения limit",
                    "schema": {"type": "integer"},
                }
            }
        }
    },
)
async def get_recent_submissions(
    response: Response,
    limit: int = Query(10, ge=1, le=50),
    only_ungraded: bool = Query(True),
    user: AuthUser = None,
    conn: Connection = None,
) -> list[dict[str, Any]]:
    """Лента последних сданных работ по всем опубликованным курсам преподавателя."""
    rows = await methods.get_teacher_recent_submissions(
        conn,
        user["id"],
        limit=limit,
        only_ungraded=only_ungraded,
    )
    total = int(rows[0]["total_count"]) if rows and "total_count" in rows[0] else len(rows)
    response.headers["X-Total-Count"] = str(total)
    return [{k: v for k, v in row.items() if k != "total_count"} for row in rows]


@router.get(
    "/assignments/{assignment_id}/submissions",
    response_model=list[AssignmentStudentSubmissionResponse],
)
async def get_assignment_submissions(
    assignment_id: UUID,
    user: AuthUser = None,
    conn: Connection = None,
) -> list[dict[str, Any]]:
    """Список всех активных студентов курса по заданию (включая статус not_submitted)."""
    assignment = await methods.get_assignment_by_id(conn, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="Задание не найдено")
    disc_id = assignment["discipline_id"]
    if not await check_is_teacher_or_admin(conn, user, disc_id):
        raise HTTPException(
            status_code=403,
            detail="Только преподаватель курса может просматривать сдачи студентов",
        )
    rows = await methods.get_assignment_student_submissions(
        conn,
        assignment_id,
        disc_id,
        target_type=assignment.get("target_type", "all"),
        is_team_work=bool(assignment.get("is_team_work", False)),
    )
    items: list[dict[str, Any]] = []
    for row in rows:
        file_info = (
            {
                "file_id": row["file_id"],
                "file_name": row["file_name"],
                "size_bytes": row["size_bytes"],
                "mime_type": row["mime_type"],
                "download_url": f"/api/files/{row['file_id']}/download",
            }
            if row["file_id"] is not None
            else None
        )
        items.append(
            {
                "user_id": row["user_id"],
                "first_name": row["first_name"],
                "last_name": row["last_name"],
                "middle_name": row["middle_name"],
                "email": row["email"],
                "status": row["status"],
                "submission_id": row["submission_id"],
                "submitted_at": row["submitted_at"],
                "is_late": row["is_late"],
                "score": _format_score(row["score"]),
                "feedback": row["feedback"],
                "graded_at": row["graded_at"],
                "file": file_info,
            }
        )
    return items


@router.get("/get_submission_data", response_model=SubmissionDataResponse)
async def get_submission_data(
    submission_id: UUID = Query(...),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    submission, _, _ = await submission_access(conn, user, submission_id)

    files = await methods.get_files_by_submission(conn, submission_id)
    return {"submission": submission, "files": files}


@router.post("/grade_submission", response_model=SubmissionResponse)
async def grade_submission(
    submission_id: UUID | None = Query(None),
    assignment_id: UUID | None = Query(None),
    student_id: UUID | None = Query(None),
    data: GradeSubmissionRequest = ...,
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    if submission_id is None and (assignment_id is None or student_id is None):
        raise HTTPException(
            status_code=422,
            detail="Укажите submission_id или пару assignment_id и student_id",
        )

    submission: dict[str, Any] | None = None
    assignment: dict[str, Any] | None = None

    if submission_id is not None:
        submission = await methods.get_submission_by_id(conn, submission_id)
        if submission is None:
            raise HTTPException(status_code=404, detail="Сдача не найдена")
        assignment = await methods.get_assignment_by_id(
            conn, submission["assignment_id"]
        )
    else:
        assignment = await methods.get_assignment_by_id(conn, assignment_id)
        if assignment is None:
            raise HTTPException(status_code=404, detail="Задание не найдено")

    if assignment is not None:
        disc_id = assignment.get("discipline_id")
        if disc_id is None and assignment.get("lesson_id") is not None:
            lesson = await methods.get_lesson_by_id(conn, assignment["lesson_id"])
            disc_id = lesson["discipline_id"] if lesson else None
        if not await check_is_teacher_or_admin(conn, user, disc_id):
            raise HTTPException(
                status_code=403,
                detail="Только преподаватель курса может выставлять оценку",
            )
    elif not user.get("is_admin"):
        raise HTTPException(
            status_code=403, detail="Только преподаватель курса может выставлять оценку"
        )

    if assignment is None:
        raise HTTPException(404, "Задание не найдено")

    if submission is None:
        submission = await methods.get_latest_student_submission(
            conn, assignment["id"], student_id
        )
        if submission is None:
            raise HTTPException(
                status_code=409,
                detail="Нельзя оценить работу со статусом not_submitted: студент ещё не сдал задание",
            )

    if submission.get("status") == "draft":
        raise HTTPException(
            status_code=409,
            detail="Нельзя оценить черновик работы до отправки студентом",
        )

    if data.score > 999:
        raise HTTPException(422, "Балл не может превышать 999")
    if data.score > assignment["max_score"]:
        raise HTTPException(422, "Балл не может превышать максимум задания")

    grader_id = data.grader_id if (data.grader_id and user.get("is_admin")) else user["id"]
    feedback = (
        data.feedback
        if "feedback" in data.model_fields_set
        else submission.get("feedback")
    )
    review_payload = SubmissionReviewRequest(
        status="graded",
        score=int(data.score),
        feedback=feedback,
        grader_id=grader_id,
    )

    reviewed = await methods.review_submission(conn, submission["id"], review_payload)
    if reviewed is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")
    return reviewed


@router.post("/return_submission", response_model=SubmissionResponse)
async def return_submission(
    submission_id: UUID = Query(...),
    feedback: str | None = Query(None),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    submission = await methods.get_submission_by_id(conn, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")
    assignment = await methods.get_assignment_by_id(conn, submission["assignment_id"])
    if assignment:
        disc_id = assignment.get("discipline_id")
        if disc_id is None and assignment.get("lesson_id") is not None:
            lesson = await methods.get_lesson_by_id(conn, assignment["lesson_id"])
            disc_id = lesson["discipline_id"] if lesson else None
        if not await check_is_teacher_or_admin(conn, user, disc_id):
            raise HTTPException(
                status_code=403,
                detail="Только преподаватель курса может возвращать работу на доработку",
            )
    elif not user.get("is_admin"):
        raise HTTPException(
            status_code=403,
            detail="Только преподаватель курса может возвращать работу на доработку",
        )

    review_data = SubmissionReviewRequest(
        status="returned",
        feedback=feedback,
        grader_id=user["id"],
        score=None,
    )
    reviewed = await methods.review_submission(conn, submission_id, review_data)
    if reviewed is None:
        raise HTTPException(status_code=404, detail="Сдача не найдена")
    return reviewed


@router.get("/get_grades", response_model=list[GradeResponse])
async def get_grades(
    course_id: UUID = Query(...),
    user_id: UUID | None = Query(None),
    user: AuthUser = None,
    conn: Connection = None,
) -> dict[str, Any]:
    _, staff, _ = await course_access(conn, user, course_id)
    target_user_id = user_id or user["id"]
    if target_user_id != user["id"] and not staff:
        raise HTTPException(403, "Нельзя запрашивать оценки другого студента")
    if target_user_id != user["id"]:
        members = await methods.get_discipline_members(conn, course_id)
        if not any(
            m["user_id"] == target_user_id and m.get("status") == "active"
            for m in members
        ):
            raise HTTPException(403, "Студент не состоит в курсе")
    grades = await methods.get_student_discipline_grades(
        conn, course_id, target_user_id
    )
    return grades
