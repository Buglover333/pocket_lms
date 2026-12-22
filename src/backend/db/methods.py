import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

try:
    from backend.schemas.data import (
        AssignmentCreateRequest,
        AssignmentTargetCreateRequest,
        AssignmentUpdateRequest,
        DisciplineCreateRequest,
        DisciplineMemberCreateRequest,
        DisciplineMemberUpdateRequest,
        DisciplineUpdateRequest,
        FileCreateRequest,
        LessonCreateRequest,
        LessonUpdateRequest,
        ModuleCreateRequest,
        ModuleUpdateRequest,
        SubmissionCreateRequest,
        SubmissionReviewRequest,
        SubmissionUpdateRequest,
        TeamCreateRequest,
        TeamUpdateRequest,
        UserCreate,
        UserUpdate,
    )
except (ImportError, ValueError):
    from ..schemas.data import (
        AssignmentCreateRequest,
        AssignmentTargetCreateRequest,
        AssignmentUpdateRequest,
        DisciplineCreateRequest,
        DisciplineMemberCreateRequest,
        DisciplineMemberUpdateRequest,
        DisciplineUpdateRequest,
        FileCreateRequest,
        LessonCreateRequest,
        LessonUpdateRequest,
        ModuleCreateRequest,
        ModuleUpdateRequest,
        SubmissionCreateRequest,
        SubmissionReviewRequest,
        SubmissionUpdateRequest,
        TeamCreateRequest,
        TeamUpdateRequest,
        UserCreate,
        UserUpdate,
    )


# ==============================================================================
# 1. ПОЛЬЗОВАТЕЛИ (Таблица users)
# ==============================================================================


async def create_user(
    conn: psycopg.AsyncConnection, user: UserCreate
) -> dict[str, Any]:
    """Создать пользователя. Сохраняется безопасный хэш пароля."""
    query = """
        INSERT INTO users (email, password_hash, first_name, last_name)
        VALUES (%s, %s, %s, %s)
        RETURNING id, email, first_name, last_name, is_active, created_at, updated_at;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            query, (user.email, user.password_hash, user.first_name, user.last_name)
        )
        return await cur.fetchone()


async def get_user_by_id(
    conn: psycopg.AsyncConnection, user_id: UUID, *, include_inactive: bool = False
) -> dict[str, Any] | None:
    """Получить пользователя по ID."""
    query = "SELECT id, email, first_name, last_name, middle_name, avatar_id, is_admin, is_active, created_at, updated_at FROM users WHERE id = %s"
    if not include_inactive:
        query += " AND is_active = TRUE"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (user_id,))
        return await cur.fetchone()


async def get_user_by_email(
    conn: psycopg.AsyncConnection, email: str, *, include_inactive: bool = False
) -> dict[str, Any] | None:
    """Найти пользователя по email без учёта регистра; секретные поля не возвращаются."""
    query = "SELECT id, email, first_name, last_name, is_active, created_at, updated_at FROM users WHERE lower(email) = lower(%s)"
    if not include_inactive:
        query += " AND is_active = TRUE"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (email,))
        return await cur.fetchone()


async def get_user_credentials(
    conn: psycopg.AsyncConnection, email: str
) -> dict[str, Any] | None:
    """Учётные данные активного пользователя только для проверки пароля при входе."""
    query = "SELECT id, password_hash FROM users WHERE lower(email) = lower(%s) AND is_active = TRUE"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (email,))
        return await cur.fetchone()


async def get_users(
    conn: psycopg.AsyncConnection,
    *,
    include_inactive: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Список пользователей с пагинацией."""
    query = "SELECT id, email, first_name, last_name, is_active, created_at, updated_at FROM users"
    if not include_inactive:
        query += " WHERE is_active = TRUE"
    query += " ORDER BY created_at DESC LIMIT %s OFFSET %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (limit, offset))
        return await cur.fetchall()


async def update_user(
    conn: psycopg.AsyncConnection, user_id: UUID, user: UserUpdate
) -> dict[str, Any] | None:
    """Обновление данных пользователя."""
    changes = user.model_dump(exclude_unset=True)
    if not changes:
        return await get_user_by_id(conn, user_id, include_inactive=True)

    allowed_columns = {
        "email",
        "password_hash",
        "first_name",
        "last_name",
        "middle_name",
        "avatar_id",
    }
    if not set(changes).issubset(allowed_columns):
        raise ValueError("UserUpdate содержит неподдерживаемые поля")

    assignments = [
        sql.SQL("{} = %s").format(sql.Identifier(column)) for column in changes
    ]
    assignments.append(sql.SQL("updated_at = CURRENT_TIMESTAMP"))
    query = sql.SQL(
        "UPDATE users SET {} WHERE id = %s AND is_active = TRUE "
        "RETURNING id, email, first_name, last_name, middle_name, avatar_id, is_admin, is_active, created_at, updated_at;"
    ).format(sql.SQL(", ").join(assignments))
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (*changes.values(), user_id))
        return await cur.fetchone()


async def delete_user(conn: psycopg.AsyncConnection, user_id: UUID) -> bool:
    """Мягкое удаление пользователя (soft delete через is_active = FALSE)."""
    query = """
        UPDATE users
        SET is_active = FALSE, updated_at = CURRENT_TIMESTAMP
        WHERE id = %s AND is_active = TRUE;
    """
    async with conn.cursor() as cur:
        await cur.execute(query, (user_id,))
        return cur.rowcount > 0


# ==============================================================================
# 2. МОДУЛИ (Таблица modules)
# ==============================================================================


async def create_module(
    conn: psycopg.AsyncConnection, data: ModuleCreateRequest
) -> dict:
    """Создает новый образовательный модуль."""
    query = """
        INSERT INTO modules (title, description, curator_id)
        VALUES (%s, %s, %s)
        RETURNING *;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (data.title, data.description, data.curator_id))
        return await cur.fetchone()


async def get_module_by_id(
    conn: psycopg.AsyncConnection, module_id: UUID
) -> dict | None:
    """Возвращает модуль по его ID."""
    query = "SELECT * FROM modules WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (module_id,))
        return await cur.fetchone()


async def get_modules_list(
    conn: psycopg.AsyncConnection, limit: int = 100, offset: int = 0
) -> list[dict]:
    """Возвращает список образовательных модулей с пагинацией."""
    query = "SELECT * FROM modules ORDER BY created_at DESC LIMIT %s OFFSET %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (limit, offset))
        return await cur.fetchall()


async def update_module(
    conn: psycopg.AsyncConnection, module_id: UUID, data: ModuleUpdateRequest
) -> dict | None:
    """Обновляет только переданные поля модуля."""
    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        return await get_module_by_id(conn, module_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    set_clauses.append(sql.SQL("updated_at = now()"))

    query = sql.SQL("UPDATE modules SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [module_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def delete_module(conn: psycopg.AsyncConnection, module_id: UUID) -> bool:
    """Удаляет модуль по ID. Возвращает True, если строка была удалена."""
    query = "DELETE FROM modules WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (module_id,))
        return cur.rowcount > 0


# ==============================================================================
# 3. ДИСЦИПЛИНЫ / КУРСЫ (Таблица disciplines)
# ==============================================================================


async def create_discipline(
    conn: psycopg.AsyncConnection, data: DisciplineCreateRequest
) -> dict:
    """Создает новый курс/дисциплину."""
    query = """
        INSERT INTO disciplines (
            module_id, author_id, title, discipline_type,
            status, description, invite_code, cover_file_id, ends_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    values = (
        data.module_id,
        data.author_id,
        data.title,
        data.discipline_type,
        data.status,
        data.description,
        data.invite_code,
        data.cover_file_id,
        data.ends_at,
    )
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        course = await cur.fetchone()
        await cur.execute(
            "INSERT INTO discipline_members(discipline_id,user_id,role) VALUES (%s,%s,'owner')",
            (course["id"], data.author_id),
        )
        return course


async def get_discipline_by_id(
    conn: psycopg.AsyncConnection, discipline_id: UUID
) -> dict | None:
    """Возвращает курс по ID вместе с именем и фамилией автора."""
    query = """
        SELECT d.*, u.first_name AS author_first_name, u.last_name AS author_last_name
        FROM disciplines d
        JOIN users u ON u.id = d.author_id
        WHERE d.id = %s;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (discipline_id,))
        return await cur.fetchone()


async def get_discipline_by_invite_code(
    conn: psycopg.AsyncConnection, invite_code: str
) -> dict | None:
    """Находит курс по коду приглашения (без учёта регистра)."""
    query = "SELECT * FROM disciplines WHERE upper(invite_code) = upper(%s);"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (invite_code,))
        return await cur.fetchone()


async def get_disciplines_by_module(
    conn: psycopg.AsyncConnection, module_id: UUID
) -> list[dict]:
    """Возвращает список курсов, привязанных к конкретному модулю."""
    query = "SELECT * FROM disciplines WHERE module_id = %s ORDER BY created_at DESC;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (module_id,))
        return await cur.fetchall()


async def get_disciplines_list(
    conn: psycopg.AsyncConnection, limit: int = 100, offset: int = 0
) -> list[dict]:
    """Возвращает список всех курсов с пагинацией."""
    query = "SELECT * FROM disciplines ORDER BY created_at DESC LIMIT %s OFFSET %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (limit, offset))
        return await cur.fetchall()


async def update_discipline(
    conn: psycopg.AsyncConnection, discipline_id: UUID, data: DisciplineUpdateRequest
) -> dict | None:
    """Обновляет только переданные поля курса."""
    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        return await get_discipline_by_id(conn, discipline_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    set_clauses.append(sql.SQL("updated_at = now()"))

    query = sql.SQL("UPDATE disciplines SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [discipline_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def delete_discipline(conn: psycopg.AsyncConnection, discipline_id: UUID) -> bool:
    """Удаляет курс по ID. Возвращает True, если запись была удалена."""
    query = "DELETE FROM disciplines WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (discipline_id,))
        return cur.rowcount > 0


# ==============================================================================
# 4. КОМАНДЫ (Таблица teams)
# ==============================================================================


async def create_team(conn: psycopg.AsyncConnection, data: TeamCreateRequest) -> dict:
    """Создать команду внутри курса."""
    query = """
        INSERT INTO teams (discipline_id, name, description)
        VALUES (%s, %s, %s)
        RETURNING *;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (data.discipline_id, data.name, data.description))
        return await cur.fetchone()


async def get_team_by_id(conn: psycopg.AsyncConnection, team_id: UUID) -> dict | None:
    """Получить команду по ID."""
    query = "SELECT * FROM teams WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (team_id,))
        return await cur.fetchone()


async def get_teams_by_discipline(
    conn: psycopg.AsyncConnection, discipline_id: UUID
) -> list[dict]:
    """Список всех команд конкретного курса."""
    query = "SELECT * FROM teams WHERE discipline_id = %s ORDER BY created_at ASC;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (discipline_id,))
        return await cur.fetchall()


async def get_team_members(conn: psycopg.AsyncConnection, team_id: UUID) -> list[dict]:
    """Получить список участников команды со сведениями о студентах (для командного оценивания)."""
    query = """
        SELECT u.id,dm.id AS member_id,dm.discipline_id,dm.user_id,dm.role,dm.status,dm.team_id,dm.enrolled_at,
               u.email,u.first_name,u.last_name,u.middle_name,u.avatar_id,u.is_active,u.created_at,u.updated_at
        FROM discipline_members dm JOIN users u ON dm.user_id=u.id
        JOIN teams t ON t.id=dm.team_id AND t.discipline_id=dm.discipline_id
        WHERE dm.team_id=%s AND dm.status='active' AND u.is_active
        ORDER BY u.last_name,u.first_name
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (team_id,))
        return await cur.fetchall()


async def update_team(
    conn: psycopg.AsyncConnection, team_id: UUID, data: TeamUpdateRequest
) -> dict | None:
    """Обновить название или описание команды."""
    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        return await get_team_by_id(conn, team_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    query = sql.SQL("UPDATE teams SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [team_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def delete_team(conn: psycopg.AsyncConnection, team_id: UUID) -> bool:
    """Удалить команду."""
    query = "DELETE FROM teams WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (team_id,))
        return cur.rowcount > 0


# ==============================================================================
# 5. УЧАСТНИКИ КУРСА (Таблица discipline_members)
# ==============================================================================


async def add_discipline_member(
    conn: psycopg.AsyncConnection, data: DisciplineMemberCreateRequest
) -> dict:
    """Записать пользователя (студента/преподавателя) на курс."""
    query = """
        INSERT INTO discipline_members (discipline_id, user_id, role, status, team_id)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING *;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            query,
            (data.discipline_id, data.user_id, data.role, data.status, data.team_id),
        )
        return await cur.fetchone()


async def get_discipline_member_by_id(
    conn: psycopg.AsyncConnection, member_id: UUID
) -> dict | None:
    """Получить запись участника по ID."""
    query = "SELECT * FROM discipline_members WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (member_id,))
        return await cur.fetchone()


async def get_discipline_members(
    conn: psycopg.AsyncConnection, discipline_id: UUID, role: str | None = None
) -> list[dict]:
    """Список участников курса с опциональной фильтрацией по роли."""
    query = "SELECT dm.*,u.is_active AS user_is_active FROM discipline_members dm JOIN users u ON u.id=dm.user_id WHERE dm.discipline_id = %s"
    params: list[Any] = [discipline_id]
    if role:
        query += " AND role = %s"
        params.append(role)
    query += " ORDER BY enrolled_at ASC;"

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return await cur.fetchall()


async def get_discipline_members_with_profiles(
    conn: psycopg.AsyncConnection, discipline_id: UUID
) -> list[dict]:
    """Список участников с контактными данными из users (для раздела Контакты)."""
    query = """
        SELECT u.id, dm.id AS member_id, dm.discipline_id, dm.user_id, dm.role, dm.status, dm.team_id, dm.enrolled_at,
               u.email,u.first_name,u.last_name,u.middle_name,u.avatar_id,u.is_active,u.created_at,u.updated_at
        FROM discipline_members dm
        JOIN users u ON dm.user_id = u.id
        WHERE dm.discipline_id = %s AND dm.status='active' AND u.is_active
        ORDER BY dm.role, u.last_name, u.first_name;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (discipline_id,))
        return await cur.fetchall()


def determine_course_role(
    user_id: UUID,
    course: dict[str, Any],
    members: list[dict[str, Any]],
    module: dict[str, Any] | None = None,
) -> str | None:
    """Единый источник правды для вычисления роли пользователя в курсе."""
    if course.get("author_id") == user_id:
        return "owner"
    if module is not None and module.get("curator_id") == user_id:
        return "owner"
    for member in members:
        if member["user_id"] == user_id and member.get("status") == "active":
            return member.get("role")
    return None


async def get_user_disciplines(
    conn, user_id: UUID, *, active_only: bool = False
) -> list[dict]:
    query = """
        SELECT d.*,
            u.first_name AS author_first_name,
            u.last_name AS author_last_name,
            CASE WHEN d.author_id=%s OR m.curator_id=%s THEN 'owner' ELSE dm.role END AS member_role,
            COALESCE(dm.status,'active') AS member_status, dm.team_id
        FROM disciplines d
        JOIN users u ON u.id=d.author_id
        LEFT JOIN modules m ON m.id=d.module_id
        LEFT JOIN discipline_members dm ON dm.discipline_id=d.id AND dm.user_id=%s
        WHERE d.author_id=%s OR m.curator_id=%s OR (dm.user_id=%s
    """
    if active_only:
        query += " AND dm.status='active'"
    query += ") ORDER BY d.created_at DESC,d.id"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (user_id,) * 6)
        return await cur.fetchall()


async def get_user_modules(conn, user_id: UUID) -> list[dict]:
    query = """SELECT m.* FROM modules m
        WHERE m.curator_id=%s OR EXISTS(SELECT 1 FROM module_members mm
            WHERE mm.module_id=m.id AND mm.user_id=%s AND mm.status='active')
        OR EXISTS(SELECT 1 FROM disciplines d LEFT JOIN discipline_members dm ON dm.discipline_id=d.id
            AND dm.user_id=%s AND dm.status='active' WHERE d.module_id=m.id AND (d.author_id=%s OR dm.id IS NOT NULL))
        ORDER BY m.title,m.id"""
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (user_id,) * 4)
        return await cur.fetchall()


async def update_discipline_member(
    conn: psycopg.AsyncConnection, member_id: UUID, data: DisciplineMemberUpdateRequest
) -> dict | None:
    """Изменить роль, статус или команду участника."""
    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        return await get_discipline_member_by_id(conn, member_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    query = sql.SQL(
        "UPDATE discipline_members SET {} WHERE id = %s RETURNING *;"
    ).format(sql.SQL(", ").join(set_clauses))
    values = list(update_data.values()) + [member_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def remove_discipline_member(
    conn: psycopg.AsyncConnection, member_id: UUID
) -> bool:
    """Исключить участника с курса."""
    query = "DELETE FROM discipline_members WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (member_id,))
        return cur.rowcount > 0


# ==============================================================================
# 6. УРОКИ (Таблица lessons)
# ==============================================================================


async def create_lesson(
    conn: psycopg.AsyncConnection,
    data: LessonCreateRequest,
    *,
    created_by: UUID | None = None,
) -> dict:
    """Создать урок в курсе."""
    query = """
        INSERT INTO lessons (discipline_id, title, order_index, content_markdown, is_published, created_by)
        VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    values = (
        data.discipline_id,
        data.title,
        data.order_index,
        data.content_markdown,
        data.is_published,
        created_by,
    )
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def get_lesson_by_id(
    conn: psycopg.AsyncConnection, lesson_id: UUID
) -> dict | None:
    """Получить урок по ID."""
    query = "SELECT * FROM lessons WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (lesson_id,))
        return await cur.fetchone()


async def get_lessons_by_discipline(
    conn: psycopg.AsyncConnection, discipline_id: UUID, only_published: bool = False
) -> list[dict]:
    """Список уроков курса в порядке очередности с готовыми файлами и ссылками."""
    published_filter = " AND l.is_published = TRUE" if only_published else ""
    query = f"""
        SELECT l.*,
               COALESCE(f.files, '[]'::json) AS files
        FROM lessons l
        LEFT JOIN LATERAL (
            SELECT json_agg(
                       json_build_object(
                           'id', fl.id,
                           'file_type', fl.file_type,
                           'file_name', fl.file_name,
                           'mime_type', fl.mime_type,
                           'size_bytes', fl.size_bytes
                       )
                       ORDER BY fl.created_at ASC, fl.id ASC
                   ) AS files
            FROM files fl
            WHERE fl.lesson_id = l.id
              AND (
                  COALESCE(fl.meta->>'storage', '') <> 's3'
                  OR fl.meta->>'upload_status' = 'ready'
              )
        ) f ON TRUE
        WHERE l.discipline_id = %s{published_filter}
        ORDER BY l.order_index ASC, l.created_at ASC, l.id ASC;
    """

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (discipline_id,))
        return await cur.fetchall()


async def update_lesson(
    conn: psycopg.AsyncConnection, lesson_id: UUID, data: LessonUpdateRequest
) -> dict | None:
    """Обновить урок."""
    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        return await get_lesson_by_id(conn, lesson_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    set_clauses.append(sql.SQL("updated_at = now()"))
    query = sql.SQL("UPDATE lessons SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [lesson_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def delete_lesson(conn: psycopg.AsyncConnection, lesson_id: UUID) -> bool:
    """Удалить урок."""
    query = "DELETE FROM lessons WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (lesson_id,))
        return cur.rowcount > 0


# ==============================================================================
# 7. ЗАДАНИЯ (Таблица assignments)
# ==============================================================================


async def create_assignment(
    conn: psycopg.AsyncConnection,
    data: AssignmentCreateRequest,
    *,
    created_by: UUID | None = None,
) -> dict:
    """Создать задание в курсе (с опциональной привязкой к уроку)."""
    query = """
        INSERT INTO assignments (
            discipline_id, lesson_id, title, description_markdown, target_type,
            is_team_work, max_score, due_date, template_file_id, is_published, created_by
        )
        VALUES (
            COALESCE(%s, (SELECT discipline_id FROM lessons WHERE id = %s)),
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        RETURNING *;
    """
    values = (
        data.discipline_id,
        data.lesson_id,
        data.lesson_id,
        data.title,
        data.description_markdown,
        data.target_type,
        data.is_team_work,
        data.max_score,
        data.due_date,
        data.template_file_id,
        data.is_published,
        created_by,
    )
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def get_assignment_by_id(
    conn: psycopg.AsyncConnection, assignment_id: UUID
) -> dict | None:
    """Получить задание по ID."""
    query = "SELECT * FROM assignments WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (assignment_id,))
        return await cur.fetchone()


async def get_assignments_by_lesson(
    conn: psycopg.AsyncConnection, lesson_id: UUID
) -> list[dict]:
    """Получить все задания урока."""
    query = "SELECT * FROM assignments WHERE lesson_id = %s ORDER BY created_at ASC;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (lesson_id,))
        return await cur.fetchall()


async def get_assignments_by_discipline(
    conn: psycopg.AsyncConnection,
    discipline_id: UUID,
    *,
    user_id: UUID | None = None,
    staff: bool = False,
    lesson_id: UUID | None = None,
) -> list[dict]:
    """Список заданий курса (включая самостоятельные с lesson_id IS NULL) за один SQL-запрос."""
    if staff:
        query = """
            SELECT a.*,
                   NULL::uuid AS submission_id,
                   NULL::text AS submission_status,
                   NULL::numeric AS score,
                   counts.student_count,
                   COALESCE(counts.submitted_count, 0)::integer AS submitted_count,
                   COALESCE(counts.ungraded_count, 0)::integer AS ungraded_count
            FROM assignments a
            LEFT JOIN LATERAL (
                SELECT COUNT(*)::integer AS student_count,
                       COUNT(*) FILTER (
                           WHERE s.status IN ('submitted', 'in_review', 'graded')
                       ) AS submitted_count,
                       COUNT(*) FILTER (
                           WHERE s.status IN ('submitted', 'in_review')
                             AND s.score IS NULL
                       ) AS ungraded_count
                FROM discipline_members dm
                JOIN users u
                  ON u.id = dm.user_id
                 AND u.is_active = TRUE
                LEFT JOIN LATERAL (
                    SELECT sub.status, sub.score
                    FROM submissions sub
                    WHERE sub.assignment_id = a.id
                      AND (
                          sub.submitted_by = dm.user_id
                          OR (
                              a.is_team_work = TRUE
                              AND dm.team_id IS NOT NULL
                              AND sub.team_id = dm.team_id
                              AND EXISTS (
                                  SELECT 1
                                  FROM teams t
                                  WHERE t.id = dm.team_id
                                    AND t.discipline_id = a.discipline_id
                              )
                          )
                      )
                    ORDER BY sub.attempt_number DESC, sub.submitted_at DESC, sub.id DESC
                    LIMIT 1
                ) s ON TRUE
                WHERE dm.discipline_id = a.discipline_id
                  AND dm.role = 'student'
                  AND dm.status = 'active'
                  AND (
                      a.target_type <> 'selective'
                      OR EXISTS (
                          SELECT 1
                          FROM assignment_targets atg
                          WHERE atg.assignment_id = a.id
                            AND atg.member_id = dm.id
                      )
                  )
            ) counts ON TRUE
            WHERE a.discipline_id = %s
        """
        params: list[Any] = [discipline_id]
        if lesson_id is not None:
            query += " AND a.lesson_id = %s"
            params.append(lesson_id)
            query += " ORDER BY a.created_at ASC, a.id ASC;"
        else:
            query += " ORDER BY a.due_date ASC NULLS LAST, a.created_at ASC, a.id ASC;"
    elif user_id is None:
        query = """
            SELECT a.*,
                   NULL::uuid AS submission_id,
                   NULL::text AS submission_status,
                   NULL::numeric AS score,
                   NULL::integer AS submitted_count,
                   NULL::integer AS ungraded_count
            FROM assignments a
            WHERE a.discipline_id = %s
        """
        params = [discipline_id]
        if lesson_id is not None:
            query += " AND a.lesson_id = %s"
            params.append(lesson_id)
            query += " ORDER BY a.created_at ASC, a.id ASC;"
        else:
            query += " ORDER BY a.due_date ASC NULLS LAST, a.created_at ASC, a.id ASC;"
    else:
        query = """
            SELECT a.*,
                   s.id AS submission_id,
                   COALESCE(s.status, 'not_submitted') AS submission_status,
                   s.score AS score,
                   NULL::integer AS submitted_count,
                   NULL::integer AS ungraded_count
            FROM assignments a
            LEFT JOIN lessons l ON l.id = a.lesson_id
            LEFT JOIN LATERAL (
                SELECT sub.id, sub.status, sub.score
                FROM submissions sub
                WHERE sub.assignment_id = a.id
                  AND (
                      sub.submitted_by = %s
                      OR (
                          a.is_team_work = TRUE
                          AND sub.team_id IS NOT NULL
                          AND EXISTS (
                              SELECT 1
                              FROM discipline_members dm
                              JOIN teams t ON t.id = dm.team_id
                              WHERE dm.user_id = %s
                                AND dm.discipline_id = a.discipline_id
                                AND dm.status = 'active'
                                AND dm.team_id = sub.team_id
                                AND t.discipline_id = a.discipline_id
                          )
                      )
                  )
                ORDER BY sub.attempt_number DESC, sub.submitted_at DESC, sub.id DESC
                LIMIT 1
            ) s ON TRUE
            WHERE a.discipline_id = %s
              AND a.is_published = TRUE
              AND (l.id IS NULL OR l.is_published = TRUE)
              AND (
                  a.target_type = 'all'
                  OR EXISTS (
                      SELECT 1
                      FROM assignment_targets atg
                      JOIN discipline_members target ON target.id = atg.member_id
                      WHERE atg.assignment_id = a.id
                        AND target.user_id = %s
                        AND target.discipline_id = a.discipline_id
                        AND target.status = 'active'
                  )
              )
        """
        params = [user_id, user_id, discipline_id, user_id]
        if lesson_id is not None:
            query += " AND a.lesson_id = %s"
            params.append(lesson_id)
            query += " ORDER BY a.created_at ASC, a.id ASC;"
        else:
            query += " ORDER BY a.due_date ASC NULLS LAST, a.created_at ASC, a.id ASC;"

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return await cur.fetchall()


async def get_discipline_deadlines(
    conn: psycopg.AsyncConnection, discipline_id: UUID
) -> list[dict]:
    """Задания с дедлайнами для отображения в Календаре (включая задания без урока)."""
    query = """
        SELECT a.id, a.discipline_id, a.lesson_id, a.title, a.due_date, a.max_score, a.is_team_work, l.title AS lesson_title
        FROM assignments a
        LEFT JOIN lessons l ON a.lesson_id = l.id
        WHERE a.discipline_id = %s AND a.due_date IS NOT NULL AND a.is_published = TRUE
        ORDER BY a.due_date ASC, a.id ASC;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (discipline_id,))
        return await cur.fetchall()


async def get_user_upcoming_deadlines(
    conn: psycopg.AsyncConnection,
    user_id: UUID,
    *,
    limit: int = 10,
    days: int | None = None,
    only_unsubmitted: bool = True,
    role: str = "all",
) -> list[dict]:
    """Ближайшие дедлайны пользователя по всем активным опубликованным курсам одним SQL-запросом."""
    conditions = [
        "dm.user_id = %s",
        "dm.status = 'active'",
        "d.status = 'published'",
        "a.is_published = TRUE",
        "a.due_date IS NOT NULL",
        "a.due_date >= now()",
    ]
    params: list[Any] = [user_id]

    if days is not None:
        conditions.append("a.due_date <= now() + make_interval(days => %s)")
        params.append(days)

    if role == "student":
        conditions.append("dm.role = 'student'")
    elif role == "teacher":
        conditions.append("dm.role IN ('owner', 'teacher')")

    conditions.append(
        """(
            dm.role IN ('owner', 'teacher')
            OR (
                (l.id IS NULL OR l.is_published = TRUE)
                AND (
                    a.target_type = 'all'
                    OR EXISTS (
                        SELECT 1 FROM assignment_targets atg
                        WHERE atg.assignment_id = a.id
                          AND atg.member_id = dm.id
                    )
                )
            )
        )"""
    )

    if only_unsubmitted:
        conditions.append(
            "(dm.role IN ('owner', 'teacher') OR s.status IS NULL OR s.status IN ('draft', 'returned'))"
        )

    where_sql = "\n          AND ".join(conditions)
    params.append(limit)

    query = f"""
        SELECT a.id AS assignment_id,
               a.title,
               a.due_date,
               d.id AS discipline_id,
               d.title AS discipline_title,
               dm.role AS course_role,
               CASE
                   WHEN dm.role = 'student' THEN COALESCE(s.status, 'not_submitted')
                   ELSE NULL
               END AS submission_status
        FROM discipline_members dm
        JOIN disciplines d ON d.id = dm.discipline_id
        JOIN assignments a ON a.discipline_id = d.id
        LEFT JOIN lessons l ON l.id = a.lesson_id
        LEFT JOIN LATERAL (
            SELECT sub.status
            FROM submissions sub
            WHERE dm.role = 'student'
              AND sub.assignment_id = a.id
              AND (
                  sub.submitted_by = dm.user_id
                  OR (
                      a.is_team_work = TRUE
                      AND dm.team_id IS NOT NULL
                      AND sub.team_id = dm.team_id
                      AND EXISTS (
                          SELECT 1 FROM teams t
                          WHERE t.id = dm.team_id AND t.discipline_id = d.id
                      )
                  )
              )
            ORDER BY sub.attempt_number DESC, sub.submitted_at DESC, sub.id DESC
            LIMIT 1
        ) s ON TRUE
        WHERE {where_sql}
        ORDER BY a.due_date ASC, a.id ASC
        LIMIT %s;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return await cur.fetchall()


async def update_assignment(
    conn: psycopg.AsyncConnection, assignment_id: UUID, data: AssignmentUpdateRequest
) -> dict | None:
    """Обновить параметры задания."""
    update_data = data.model_dump(exclude_unset=True)
    update_data.pop("student_ids", None)
    if not update_data:
        return await get_assignment_by_id(conn, assignment_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    set_clauses.append(sql.SQL("updated_at = now()"))
    query = sql.SQL("UPDATE assignments SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [assignment_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def delete_assignment(conn: psycopg.AsyncConnection, assignment_id: UUID) -> bool:
    """Удалить задание."""
    query = "DELETE FROM assignments WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (assignment_id,))
        return cur.rowcount > 0


# ==============================================================================
# 8. ПЕРСОНАЛЬНЫЕ НАЗНАЧЕНИЯ ЗАДАНИЙ (Таблица assignment_targets)
# ==============================================================================


async def add_assignment_target(
    conn: psycopg.AsyncConnection, data: AssignmentTargetCreateRequest
) -> dict:
    """Назначить задание персонально студенту."""
    query = """
        INSERT INTO assignment_targets (assignment_id, member_id)
        VALUES (%s, %s)
        RETURNING *;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (data.assignment_id, data.member_id))
        return await cur.fetchone()


async def get_assignment_targets(
    conn: psycopg.AsyncConnection, assignment_id: UUID
) -> list[dict]:
    """Список персонально назначенных студентов."""
    query = """
        SELECT at.id, at.assignment_id, at.member_id, at.assigned_at,
               dm.user_id, u.first_name, u.last_name, u.email
        FROM assignment_targets at
        JOIN discipline_members dm ON at.member_id = dm.id
        JOIN users u ON dm.user_id = u.id
        WHERE at.assignment_id = %s;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (assignment_id,))
        return await cur.fetchall()


async def remove_assignment_target(
    conn: psycopg.AsyncConnection, target_id: UUID
) -> bool:
    """Отозвать персональное назначение."""
    query = "DELETE FROM assignment_targets WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (target_id,))
        return cur.rowcount > 0


async def set_assignment_targets(
    conn: psycopg.AsyncConnection, assignment_id: UUID, member_ids: list[UUID]
) -> list[dict]:
    """Синхронизировать персональные назначения задания со списком member_id."""
    if member_ids:
        async with conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM assignment_targets WHERE assignment_id = %s AND NOT (member_id = ANY(%s));",
                (assignment_id, member_ids),
            )
            query = """
                INSERT INTO assignment_targets (assignment_id, member_id)
                VALUES (%s, %s)
                ON CONFLICT (assignment_id, member_id) DO NOTHING;
            """
            for mid in member_ids:
                await cur.execute(query, (assignment_id, mid))
    else:
        async with conn.cursor() as cur:
            await cur.execute(
                "DELETE FROM assignment_targets WHERE assignment_id = %s;",
                (assignment_id,),
            )
    return await get_assignment_targets(conn, assignment_id)


async def clear_assignment_targets(
    conn: psycopg.AsyncConnection, assignment_id: UUID
) -> bool:
    """Удалить все персональные назначения задания."""
    query = "DELETE FROM assignment_targets WHERE assignment_id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (assignment_id,))
        return cur.rowcount > 0


async def resolve_course_member_ids(
    conn: psycopg.AsyncConnection,
    discipline_id: UUID,
    student_ids: list[UUID],
) -> tuple[list[UUID], list[UUID]]:
    """Находит member_id для переданных user_id или member_id в рамках курса.

    Возвращает (найденные member_id, ненайденные ID).
    """
    members = await get_discipline_members(conn, discipline_id)
    id_to_member_id: dict[UUID, UUID] = {}
    for m in members:
        if (
            m.get("status") == "active"
            and m.get("role") == "student"
            and m.get("user_is_active", True)
        ):
            id_to_member_id[m["user_id"]] = m["id"]
            id_to_member_id[m["id"]] = m["id"]

    resolved: list[UUID] = []
    missing: list[UUID] = []
    seen = set()
    for sid in student_ids:
        if sid in id_to_member_id:
            mid = id_to_member_id[sid]
            if mid not in seen:
                seen.add(mid)
                resolved.append(mid)
        else:
            missing.append(sid)
    return resolved, missing


# ==============================================================================
# 9. СДАЧИ ЗАДАНИЙ И ОЦЕНИВАНИЕ (Таблица submissions)
# ==============================================================================


class SubmissionGradedError(Exception):
    """Raised when attempting to modify a submission that is already graded."""


class SubmissionAlreadyExistsError(Exception):
    """Raised when attempting to create a duplicate active submission instead of replacing."""


class SubmissionFileAccessError(Exception):
    """Raised when attached file_ids are not owned/ready for a submission."""


def _extract_s3_object(meta: Any) -> tuple[str, str] | None:
    if not isinstance(meta, dict):
        return None
    if meta.get("storage") != "s3":
        return None
    bucket = meta.get("bucket")
    key = meta.get("key") or meta.get("s3_key")
    if bucket and key:
        return str(bucket), str(key)
    return None


async def release_read_transaction(conn: psycopg.AsyncConnection) -> None:
    """Close any implicit read transaction before slow network I/O (e.g. S3 uploads)."""
    await conn.rollback()


async def create_submission(
    conn: psycopg.AsyncConnection,
    data: SubmissionCreateRequest,
    *,
    is_late: bool = False,
) -> dict:
    """Сдать работу (создать новую попытку сдачи)."""
    # Рассчитываем номер попытки attempt_number
    count_query = """
        SELECT COALESCE(MAX(attempt_number), 0) + 1 AS next_attempt
        FROM submissions
        WHERE assignment_id = %s AND submitted_by = %s;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(count_query, (data.assignment_id, data.submitted_by))
        next_attempt = (await cur.fetchone())["next_attempt"]

        insert_query = """
            INSERT INTO submissions (
                assignment_id, team_id, submitted_by, status, attempt_number, answer_text, is_late
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING *;
        """
        values = (
            data.assignment_id,
            data.team_id,
            data.submitted_by,
            data.status,
            next_attempt,
            data.answer_text,
            is_late,
        )
        await cur.execute(insert_query, values)
        return await cur.fetchone()


async def has_graded_submission(
    conn: psycopg.AsyncConnection,
    assignment_id: UUID,
    user_id: UUID,
    *,
    is_team_work: bool = False,
    team_id: UUID | None = None,
) -> bool:
    """Check if ANY attempt for this assignment & student/team is already graded."""
    query = """
        SELECT 1
        FROM submissions s
        WHERE s.assignment_id = %s
          AND (
              s.submitted_by = %s
              OR (%s = TRUE AND %s::uuid IS NOT NULL AND s.team_id = %s::uuid)
          )
          AND (s.status = 'graded' OR s.score IS NOT NULL)
        LIMIT 1;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            query, (assignment_id, user_id, is_team_work, team_id, team_id)
        )
        return (await cur.fetchone()) is not None


async def submit_work_atomic(
    conn: psycopg.AsyncConnection,
    *,
    discipline_id: UUID,
    data: SubmissionCreateRequest,
    user_id: UUID,
    is_admin: bool,
    is_team_work: bool,
    due_date: datetime | None,
) -> dict:
    """Atomically serialize submission creation under FOR UPDATE, enforcing graded & single-attempt rules."""
    now_utc = datetime.now(timezone.utc)
    is_late = bool(due_date is not None and now_utc > due_date)

    try:
        async with conn.cursor(row_factory=dict_row) as cur:
            # Serialize concurrent submit_work calls for the same student (and team).
            await cur.execute(
                "SELECT id FROM discipline_members WHERE discipline_id = %s AND user_id = %s FOR UPDATE;",
                (discipline_id, data.submitted_by),
            )
            if is_team_work and data.team_id is not None:
                await cur.execute(
                    "SELECT id FROM teams WHERE id = %s FOR UPDATE;",
                    (data.team_id,),
                )

            await cur.execute(
                """
                SELECT id, status, score
                FROM submissions
                WHERE assignment_id = %s
                  AND (
                      submitted_by = %s
                      OR (%s = TRUE AND %s::uuid IS NOT NULL AND team_id = %s::uuid)
                  )
                FOR UPDATE;
                """,
                (
                    data.assignment_id,
                    data.submitted_by,
                    is_team_work,
                    data.team_id,
                    data.team_id,
                ),
            )
            existing_rows = await cur.fetchall()

            if not is_admin and any(
                r["status"] == "graded" or r["score"] is not None
                for r in existing_rows
            ):
                raise SubmissionGradedError()

        if len(data.file_ids) != len(set(data.file_ids)) or not await lock_submission_files(
            conn, data.file_ids, user_id
        ):
            raise SubmissionFileAccessError()

        if not is_admin and existing_rows:
            raise SubmissionAlreadyExistsError()

        result = await create_submission(conn, data, is_late=is_late)
        await attach_submission_files(conn, data.file_ids, result["id"])
        await conn.commit()
        return result
    except Exception:
        await conn.rollback()
        raise


async def replace_submission_file_atomic(
    conn: psycopg.AsyncConnection,
    *,
    submission_id: UUID,
    assignment_id: UUID,
    submitted_by: UUID,
    team_id: UUID | None,
    answer_text: str | None,
    due_date: datetime | None,
    file_data: FileCreateRequest,
    is_team_work: bool = False,
) -> tuple[dict, dict, list[tuple[str, str]], bool]:
    """Atomically lock/upsert a submission, replace its file row, and COMMIT.

    Returns (submission_row, new_file_row, old_s3_objects, created).
    Old S3 objects MUST be deleted only after this function returns (post-COMMIT).
    """
    now_utc = datetime.now(timezone.utc)
    is_late = bool(due_date is not None and now_utc > due_date)
    old_s3_objects: list[tuple[str, str]] = []

    try:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                """
                SELECT *
                FROM submissions
                WHERE assignment_id = %s
                  AND (
                      submitted_by = %s
                      OR (%s = TRUE AND %s::uuid IS NOT NULL AND team_id = %s::uuid)
                  )
                ORDER BY attempt_number DESC, submitted_at DESC, id DESC
                FOR UPDATE;
                """,
                (assignment_id, submitted_by, is_team_work, team_id, team_id),
            )
            all_rows = await cur.fetchall()
            if any(
                row["status"] == "graded" or row["score"] is not None
                for row in all_rows
            ):
                raise SubmissionGradedError()
            locked = all_rows[0] if all_rows else None

            if locked is not None:
                if locked["status"] == "graded" or locked["score"] is not None:
                    raise SubmissionGradedError()
                actual_submission_id = locked["id"]
                await cur.execute(
                    "SELECT id, meta FROM files WHERE submission_id = %s FOR UPDATE;",
                    (actual_submission_id,),
                )
                for row in await cur.fetchall():
                    obj = _extract_s3_object(row.get("meta"))
                    if obj is not None:
                        old_s3_objects.append(obj)
                await cur.execute(
                    "DELETE FROM files WHERE submission_id = %s;",
                    (actual_submission_id,),
                )
                await cur.execute(
                    """
                    UPDATE submissions
                    SET status = 'submitted',
                        submitted_at = %s,
                        updated_at = %s,
                        is_late = %s,
                        answer_text = COALESCE(%s, answer_text)
                    WHERE id = %s
                    RETURNING *;
                    """,
                    (now_utc, now_utc, is_late, answer_text, actual_submission_id),
                )
                submission_row = await cur.fetchone()
                created = False
            else:
                actual_submission_id = submission_id
                await cur.execute(
                    """
                    INSERT INTO submissions (
                        id, assignment_id, team_id, submitted_by, status,
                        attempt_number, answer_text, submitted_at, is_late, updated_at
                    )
                    VALUES (%s, %s, %s, %s, 'submitted', 1, %s, %s, %s, %s)
                    RETURNING *;
                    """,
                    (
                        actual_submission_id,
                        assignment_id,
                        team_id,
                        submitted_by,
                        answer_text,
                        now_utc,
                        is_late,
                        now_utc,
                    ),
                )
                submission_row = await cur.fetchone()
                created = True

            meta_json = json.dumps(file_data.meta) if file_data.meta else None
            await cur.execute(
                """
                INSERT INTO files (
                    uploader_id, lesson_id, submission_id, file_type,
                    url, file_name, size_bytes, mime_type, meta
                )
                VALUES (%s, NULL, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
                """,
                (
                    file_data.uploader_id,
                    actual_submission_id,
                    file_data.file_type,
                    file_data.url,
                    file_data.file_name,
                    file_data.size_bytes,
                    file_data.mime_type,
                    meta_json,
                ),
            )
            file_row = await cur.fetchone()

        await conn.commit()
        return submission_row, file_row, old_s3_objects, created
    except Exception:
        await conn.rollback()
        raise


async def resubmit_work_atomic(
    conn: psycopg.AsyncConnection,
    *,
    submission_id: UUID,
    user_id: UUID,
    is_admin: bool,
    data: SubmissionUpdateRequest,
    due_date: datetime | None,
) -> tuple[dict, list[tuple[str, str]]]:
    """Lock submission FOR UPDATE, allow replacement while ungraded, replace files, and COMMIT."""
    now_utc = datetime.now(timezone.utc)
    is_late = bool(due_date is not None and now_utc > due_date)
    old_s3_objects: list[tuple[str, str]] = []

    try:
        async with conn.cursor(row_factory=dict_row) as cur:
            await cur.execute(
                "SELECT * FROM submissions WHERE id = %s FOR UPDATE;",
                (submission_id,),
            )
            locked = await cur.fetchone()
            if locked is None:
                return None, []
            if not is_admin and (
                locked["status"] == "graded" or locked["score"] is not None
            ):
                raise SubmissionGradedError()

        if len(data.file_ids) != len(set(data.file_ids)) or not await lock_submission_files(
            conn, data.file_ids, user_id, submission_id
        ):
            raise SubmissionFileAccessError()

        async with conn.cursor(row_factory=dict_row) as cur:
            if data.file_ids:
                await cur.execute(
                    "SELECT id, meta FROM files WHERE submission_id = %s AND NOT (id = ANY(%s)) FOR UPDATE;",
                    (submission_id, data.file_ids),
                )
                for row in await cur.fetchall():
                    obj = _extract_s3_object(row.get("meta"))
                    if obj is not None:
                        old_s3_objects.append(obj)
                await cur.execute(
                    "DELETE FROM files WHERE submission_id = %s AND NOT (id = ANY(%s));",
                    (submission_id, data.file_ids),
                )

            update_data = data.model_dump(exclude_unset=True, exclude={"file_ids"})
            if data.status is not None:
                update_data["status"] = data.status
            update_data["submitted_at"] = now_utc
            update_data["updated_at"] = now_utc
            update_data["is_late"] = is_late
            set_clauses = [
                sql.SQL("{} = %s").format(sql.Identifier(col))
                for col in update_data.keys()
            ]
            query = sql.SQL(
                "UPDATE submissions SET {} WHERE id = %s RETURNING *;"
            ).format(sql.SQL(", ").join(set_clauses))
            values = list(update_data.values()) + [submission_id]
            await cur.execute(query, values)
            updated = await cur.fetchone()

        if data.file_ids:
            await attach_submission_files(conn, data.file_ids, submission_id)

        await conn.commit()
        return updated, old_s3_objects
    except Exception:
        await conn.rollback()
        raise


async def get_submission_by_id(
    conn: psycopg.AsyncConnection, submission_id: UUID
) -> dict | None:
    """Получить сдачу по ID."""
    query = "SELECT * FROM submissions WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (submission_id,))
        return await cur.fetchone()


async def lock_submission_for_update(
    conn: psycopg.AsyncConnection, submission_id: UUID
) -> dict | None:
    """Заблокировать строку сдачи FOR UPDATE перед проверкой статуса и изменением файлов."""
    query = "SELECT * FROM submissions WHERE id = %s FOR UPDATE;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (submission_id,))
        return await cur.fetchone()


async def count_submission_files(
    conn: psycopg.AsyncConnection, submission_id: UUID
) -> int:
    """Количество файлов (включая pending), уже привязанных к сдаче."""
    query = "SELECT count(*) AS n FROM files WHERE submission_id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (submission_id,))
        row = await cur.fetchone()
        return int(row["n"]) if row else 0


async def count_remaining_submission_files(
    conn: psycopg.AsyncConnection,
    submission_id: UUID,
    exclude_file_id: UUID,
) -> int:
    """Количество готовых или внешних файлов сдачи, остающихся после удаления exclude_file_id."""
    query = """
        SELECT count(*) AS n
        FROM files
        WHERE submission_id = %s
          AND id <> %s
          AND (
              COALESCE(meta->>'storage', '') <> 's3'
              OR meta->>'upload_status' = 'ready'
          );
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (submission_id, exclude_file_id))
        row = await cur.fetchone()
        return int(row["n"]) if row else 0


async def commit_transaction(conn: psycopg.AsyncConnection) -> None:
    await conn.commit()


async def rollback_transaction(conn: psycopg.AsyncConnection) -> None:
    await conn.rollback()


async def get_submissions_by_assignment(
    conn: psycopg.AsyncConnection, assignment_id: UUID, status: str | None = None
) -> list[dict]:
    """Список сданных работ по заданию (с фильтрацией: проверенные/непроверенные)."""
    query = """
        SELECT s.*, u.first_name, u.last_name, u.email, t.name AS team_name
        FROM submissions s
        JOIN users u ON s.submitted_by = u.id
        LEFT JOIN teams t ON s.team_id = t.id
        WHERE s.assignment_id = %s
    """
    params: list[Any] = [assignment_id]
    if status:
        query += " AND s.status = %s"
        params.append(status)
    query += " ORDER BY s.submitted_at DESC;"

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return await cur.fetchall()


async def get_assignment_student_submissions(
    conn: psycopg.AsyncConnection,
    assignment_id: UUID,
    discipline_id: UUID,
    *,
    target_type: str = "all",
    is_team_work: bool = False,
) -> list[dict]:
    """Ведомость всех активных студентов курса по заданию (включая виртуальный статус not_submitted)."""
    target_join = ""
    params: list[Any] = []
    if target_type == "selective":
        target_join = (
            "JOIN assignment_targets atg ON atg.assignment_id = %s AND atg.member_id = dm.id"
        )
        params.append(assignment_id)

    params.extend([assignment_id, is_team_work, discipline_id])

    query = f"""
        SELECT u.id AS user_id,
               u.first_name,
               u.last_name,
               u.middle_name,
               u.email,
               COALESCE(s.status, 'not_submitted') AS status,
               s.id AS submission_id,
               s.submitted_at,
               s.is_late,
               s.score,
               s.feedback,
               s.graded_at,
               f.id AS file_id,
               f.file_name,
               f.size_bytes,
               f.mime_type
        FROM discipline_members dm
        JOIN users u ON u.id = dm.user_id
        {target_join}
        LEFT JOIN LATERAL (
            SELECT sub.*
            FROM submissions sub
            WHERE sub.assignment_id = %s
              AND (
                  sub.submitted_by = dm.user_id
                  OR (
                      %s = TRUE
                      AND dm.team_id IS NOT NULL
                      AND sub.team_id = dm.team_id
                      AND EXISTS (
                          SELECT 1 FROM teams t
                          WHERE t.id = dm.team_id AND t.discipline_id = dm.discipline_id
                      )
                  )
              )
            ORDER BY sub.attempt_number DESC, sub.submitted_at DESC, sub.id DESC
            LIMIT 1
        ) s ON TRUE
        LEFT JOIN LATERAL (
            SELECT fl.id, fl.file_name, fl.size_bytes, fl.mime_type
            FROM files fl
            WHERE fl.submission_id = s.id
              AND (
                  COALESCE(fl.meta->>'storage', '') <> 's3'
                  OR fl.meta->>'upload_status' = 'ready'
              )
            ORDER BY fl.created_at DESC, fl.id DESC
            LIMIT 1
        ) f ON s.id IS NOT NULL
        WHERE dm.discipline_id = %s
          AND dm.role = 'student'
          AND dm.status = 'active'
          AND u.is_active = TRUE
        ORDER BY
            CASE COALESCE(s.status, 'not_submitted')
                WHEN 'submitted' THEN 1
                WHEN 'in_review' THEN 2
                WHEN 'returned' THEN 3
                WHEN 'graded' THEN 4
                WHEN 'draft' THEN 5
                ELSE 6
            END ASC,
            u.last_name ASC,
            u.first_name ASC,
            u.id ASC;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, params)
        return await cur.fetchall()


async def get_teacher_recent_submissions(
    conn: psycopg.AsyncConnection,
    teacher_id: UUID,
    *,
    limit: int = 10,
    only_ungraded: bool = True,
) -> list[dict]:
    """Лента последних сданных работ по всем опубликованным курсам преподавателя одним SQL-запросом."""
    status_filter = (
        "ls.status = 'submitted' AND ls.score IS NULL"
        if only_ungraded
        else "ls.status IN ('submitted', 'graded')"
    )

    query = f"""
        WITH ranked_submissions AS (
            SELECT s.id AS submission_id,
                   s.assignment_id,
                   a.title AS assignment_title,
                   d.id AS discipline_id,
                   d.title AS discipline_title,
                   s.submitted_by,
                   s.submitted_at,
                   s.is_late,
                   s.status,
                   s.score,
                   ROW_NUMBER() OVER (
                       PARTITION BY s.assignment_id,
                                    (a.is_team_work AND s.team_id IS NOT NULL),
                                    CASE
                                        WHEN a.is_team_work AND s.team_id IS NOT NULL THEN s.team_id
                                        ELSE s.submitted_by
                                    END
                       ORDER BY s.attempt_number DESC, s.submitted_at DESC, s.id DESC
                   ) AS rn
            FROM discipline_members teacher_dm
            JOIN disciplines d
              ON d.id = teacher_dm.discipline_id
             AND d.status = 'published'
            JOIN assignments a
              ON a.discipline_id = d.id
            JOIN submissions s
              ON s.assignment_id = a.id
            WHERE teacher_dm.user_id = %s
              AND teacher_dm.role IN ('owner', 'teacher')
              AND teacher_dm.status = 'active'
        )
        SELECT ls.submission_id,
               ls.assignment_id,
               ls.assignment_title,
               ls.discipline_id,
               ls.discipline_title,
               u.id AS student_id,
               u.first_name AS student_first_name,
               u.last_name AS student_last_name,
               ls.submitted_at,
               ls.is_late,
               ls.status,
               COUNT(*) OVER() AS total_count
        FROM ranked_submissions ls
        JOIN discipline_members student_dm
          ON student_dm.discipline_id = ls.discipline_id
         AND student_dm.user_id = ls.submitted_by
         AND student_dm.role = 'student'
         AND student_dm.status = 'active'
        JOIN users u
          ON u.id = ls.submitted_by
         AND u.is_active = TRUE
        WHERE ls.rn = 1
          AND {status_filter}
          AND (
              NOT EXISTS (
                  SELECT 1
                  FROM files fl
                  WHERE fl.submission_id = ls.submission_id
              )
              OR EXISTS (
                  SELECT 1
                  FROM files fl
                  WHERE fl.submission_id = ls.submission_id
                    AND (
                        COALESCE(fl.meta->>'storage', '') <> 's3'
                        OR fl.meta->>'upload_status' = 'ready'
                    )
              )
          )
        ORDER BY ls.submitted_at DESC, ls.submission_id DESC
        LIMIT %s;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (teacher_id, limit))
        return await cur.fetchall()


async def get_latest_student_submission(
    conn: psycopg.AsyncConnection,
    assignment_id: UUID,
    user_id: UUID,
) -> dict | None:
    """Получить последнюю сдачу студента по заданию."""
    query = """
        SELECT s.*
        FROM submissions s
        WHERE s.assignment_id = %s AND (
            s.submitted_by = %s OR (
                s.team_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM discipline_members dm
                    JOIN teams t ON t.id = dm.team_id
                    JOIN assignments a ON a.id = s.assignment_id
                    WHERE dm.user_id = %s AND dm.status = 'active'
                      AND dm.team_id = s.team_id
                      AND dm.discipline_id = a.discipline_id
                      AND t.discipline_id = a.discipline_id
                )
            )
        )
        ORDER BY s.attempt_number DESC, s.submitted_at DESC, s.id DESC
        LIMIT 1;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (assignment_id, user_id, user_id))
        return await cur.fetchone()


async def get_user_submissions(
    conn: psycopg.AsyncConnection, user_id: UUID, assignment_id: UUID
) -> list[dict]:
    """История попыток сдачи конкретного студента по заданию с готовыми/внешними файлами."""
    query = """
        SELECT s.*,
               COALESCE(f.files, '[]'::json) AS files
        FROM submissions s
        LEFT JOIN LATERAL (
            SELECT json_agg(
                       json_build_object(
                           'id', fl.id,
                           'uploader_id', fl.uploader_id,
                           'lesson_id', fl.lesson_id,
                           'submission_id', fl.submission_id,
                           'file_type', fl.file_type,
                           'url', fl.url,
                           'file_name', fl.file_name,
                           'size_bytes', fl.size_bytes,
                           'mime_type', fl.mime_type,
                           'meta', fl.meta,
                           'created_at', fl.created_at
                       )
                       ORDER BY fl.created_at ASC, fl.id ASC
                   ) AS files
            FROM files fl
            WHERE fl.submission_id = s.id
              AND (
                  COALESCE(fl.meta->>'storage', '') <> 's3'
                  OR fl.meta->>'upload_status' = 'ready'
              )
        ) f ON TRUE
        WHERE s.assignment_id = %s AND (
            s.submitted_by = %s OR (
                s.team_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM discipline_members dm
                    JOIN teams t ON t.id = dm.team_id
                    JOIN assignments a ON a.id = s.assignment_id
                    WHERE dm.user_id = %s AND dm.status = 'active'
                        AND dm.team_id = s.team_id
                        AND dm.discipline_id = a.discipline_id
                        AND t.discipline_id = a.discipline_id
                )
            )
        ) ORDER BY s.attempt_number DESC, s.submitted_at DESC;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (assignment_id, user_id, user_id))
        return await cur.fetchall()


async def get_student_discipline_grades(
    conn: psycopg.AsyncConnection, discipline_id: UUID, user_id: UUID
) -> list[dict]:
    """Журнал баллов студента по всем заданиям курса (включая задания без урока)."""
    query = """
        SELECT a.id AS assignment_id, a.title AS assignment_title, a.max_score, a.due_date,
               s.id AS submission_id, s.status, s.score, s.feedback, s.graded_at, s.attempt_number
        FROM assignments a
        LEFT JOIN lessons l ON a.lesson_id = l.id
        LEFT JOIN submissions s ON s.assignment_id = a.id AND (
            s.submitted_by = %s OR (s.team_id IS NOT NULL AND EXISTS (
                SELECT 1 FROM discipline_members dm JOIN teams t ON t.id = dm.team_id
                WHERE dm.user_id = %s AND dm.status = 'active'
                  AND dm.team_id = s.team_id AND dm.discipline_id = a.discipline_id
                  AND t.discipline_id = a.discipline_id
            ))
        )
        WHERE a.discipline_id = %s
          AND a.is_published = TRUE
          AND (l.id IS NULL OR l.is_published = TRUE)
          AND (a.target_type = 'all' OR EXISTS (
              SELECT 1 FROM assignment_targets atg
              JOIN discipline_members target ON target.id = atg.member_id
              WHERE atg.assignment_id = a.id AND target.user_id = %s
                AND target.discipline_id = a.discipline_id AND target.status = 'active'
          ))
        ORDER BY COALESCE(l.order_index, 2147483647), a.created_at;
    """
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (user_id, user_id, discipline_id, user_id))
        return await cur.fetchall()


async def update_submission(
    conn: psycopg.AsyncConnection, submission_id: UUID, data: SubmissionUpdateRequest
) -> dict | None:
    """Обновление черновика сдачи работы."""
    update_data = data.model_dump(exclude_unset=True, exclude={"file_ids"})
    if not update_data:
        return await get_submission_by_id(conn, submission_id)

    set_clauses = [
        sql.SQL("{} = %s").format(sql.Identifier(col)) for col in update_data.keys()
    ]
    set_clauses.append(sql.SQL("updated_at = now()"))
    query = sql.SQL("UPDATE submissions SET {} WHERE id = %s RETURNING *;").format(
        sql.SQL(", ").join(set_clauses)
    )
    values = list(update_data.values()) + [submission_id]

    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def review_submission(
    conn: psycopg.AsyncConnection, submission_id: UUID, data: SubmissionReviewRequest
) -> dict | None:
    """Проверка работы преподавателем: выставление оценки ('graded') или возврат на доработку ('returned')."""
    query = """
        UPDATE submissions
        SET status = %s, score = %s, feedback = %s, grader_id = %s, graded_at = now()
        WHERE id = %s
        RETURNING *;
    """
    values = (data.status, data.score, data.feedback, data.grader_id, submission_id)
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


# ==============================================================================
# 10. ФАЙЛЫ И РЕСУРСЫ (Таблица files)
# ==============================================================================


async def create_file(conn: psycopg.AsyncConnection, data: FileCreateRequest) -> dict:
    """Зарегистрировать файл или ссылку."""
    meta_json = json.dumps(data.meta) if data.meta else None
    query = """
        INSERT INTO files (uploader_id, lesson_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING *;
    """
    values = (
        data.uploader_id,
        data.lesson_id,
        data.submission_id,
        data.file_type,
        data.url,
        data.file_name,
        data.size_bytes,
        data.mime_type,
        meta_json,
    )
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, values)
        return await cur.fetchone()


async def get_file_by_id(conn: psycopg.AsyncConnection, file_id: UUID) -> dict | None:
    """Получить файл по ID."""
    query = "SELECT * FROM files WHERE id = %s;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (file_id,))
        return await cur.fetchone()


async def get_files_by_lesson(
    conn: psycopg.AsyncConnection, lesson_id: UUID
) -> list[dict]:
    """Список материалов и ссылок к уроку."""
    query = "SELECT * FROM files WHERE lesson_id = %s ORDER BY created_at ASC;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (lesson_id,))
        return await cur.fetchall()


async def get_files_by_submission(
    conn: psycopg.AsyncConnection, submission_id: UUID
) -> list[dict]:
    """Список файлов, прикрепленных студентом к сдаче задания."""
    query = "SELECT * FROM files WHERE submission_id = %s ORDER BY created_at ASC;"
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (submission_id,))
        return await cur.fetchall()


async def delete_file(conn: psycopg.AsyncConnection, file_id: UUID) -> bool:
    """Удалить файл."""
    query = "DELETE FROM files WHERE id = %s;"
    async with conn.cursor() as cur:
        await cur.execute(query, (file_id,))
        return cur.rowcount > 0


async def complete_file_upload(conn, file_id: UUID) -> dict | None:
    """Only the server confirms that a reserved S3 object has been uploaded."""
    query = """UPDATE files SET meta = jsonb_set(meta, '{upload_status}', '\"ready\"'::jsonb)
               WHERE id = %s AND meta->>'storage' = 's3' RETURNING *"""
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(query, (file_id,))
        return await cur.fetchone()


async def lock_submission_files(conn, file_ids, user_id, submission_id=None):
    """Lock before validating ownership so two submissions cannot claim one file."""
    if not file_ids:
        return True
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "SELECT * FROM files WHERE id = ANY(%s) ORDER BY id FOR UPDATE", (file_ids,)
        )
        rows = await cur.fetchall()
    return len(rows) == len(file_ids) and all(
        r["uploader_id"] == user_id
        and r["lesson_id"] is None
        and (r["submission_id"] is None or r["submission_id"] == submission_id)
        and (
            (r.get("meta") or {}).get("storage") != "s3"
            or (r.get("meta") or {}).get("upload_status") == "ready"
        )
        for r in rows
    )


async def attach_submission_files(conn, file_ids, submission_id):
    if file_ids:
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE files SET submission_id = %s WHERE id = ANY(%s)",
                (submission_id, file_ids),
            )


async def can_view_profile_avatar(conn, file_id, viewer_id):
    async with conn.cursor(row_factory=dict_row) as cur:
        await cur.execute(
            "SELECT id FROM users WHERE avatar_id=%s AND is_active", (file_id,)
        )
        owners = await cur.fetchall()
    if not owners:
        return False
    viewer_courses = {
        c["id"] for c in await get_user_disciplines(conn, viewer_id, active_only=True)
    }
    for owner in owners:
        if viewer_courses.intersection(
            c["id"]
            for c in await get_user_disciplines(conn, owner["id"], active_only=True)
        ):
            return True
    return False


async def is_assignment_student(conn, assignment_id, discipline_id, student_id):
    cur = await conn.execute(
        """
        SELECT 1 FROM discipline_members dm
        JOIN users u ON u.id = dm.user_id AND u.is_active
        JOIN assignments a ON a.id = %s
        WHERE dm.discipline_id = %s AND dm.user_id = %s
          AND dm.role = 'student' AND dm.status = 'active'
          AND (a.target_type = 'all' OR EXISTS (
              SELECT 1 FROM assignment_targets t
              WHERE t.assignment_id = a.id AND t.member_id = dm.id
          ))
        """,
        (assignment_id, discipline_id, student_id),
    )
    return await cur.fetchone() is not None


async def get_assignment_comments(conn, assignment_id, student_id, before):
    cur = await conn.execute(
        """
        SELECT c.id, c.author_id, u.first_name, u.last_name, c.body, c.created_at
        FROM assignment_comments c JOIN users u ON u.id = c.author_id
        WHERE c.assignment_id = %s AND c.student_id = %s
          AND (%s::bigint IS NULL OR c.id < %s)
        ORDER BY c.id DESC LIMIT 50
        """,
        (assignment_id, student_id, before, before),
    )
    return list(reversed(await cur.fetchall()))


async def add_assignment_comment(conn, assignment_id, student_id, author_id, data):
    # A retry after a lost response must not send a second message.
    params = (assignment_id, student_id, author_id, data.request_id)
    await conn.execute(
        """
        INSERT INTO assignment_comments
            (assignment_id, student_id, author_id, request_id, body)
        VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING
        """,
        (*params, data.body),
    )
    cur = await conn.execute(
        """
        SELECT c.id, c.author_id, u.first_name, u.last_name, c.body, c.created_at
        FROM assignment_comments c JOIN users u ON u.id = c.author_id
        WHERE c.assignment_id = %s AND c.student_id = %s
          AND c.author_id = %s AND c.request_id = %s
        """,
        params,
    )
    return await cur.fetchone()
