"""Tests for GET /api/submissions/recent (teacher recent submissions feed)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import psycopg

import test_api as fixtures
from backend.api.main import app
from backend.db import methods


class RecentSubmissionsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.APIContractTests.setUpClass.__func__(cls)

    create_user = fixtures.APIContractTests.create_user
    token = fixtures.APIContractTests.token
    assert_error = fixtures.APIContractTests.assert_error

    def setUp(self):
        fixtures.APIContractTests.setUp(self)
        self.teacher = self.other
        self.student = self.user
        self.db.execute(
            "UPDATE users SET first_name = 'Мария', last_name = 'Лебедева' WHERE id = %s",
            (self.student["id"],),
        )
        self.student_headers = self.headers
        self.teacher_headers = {
            "Authorization": "Bearer " + self.token(self.teacher["id"])
        }

    def cleanup_rows(self):
        for uid in self.user_ids:
            self.db.execute("DELETE FROM files WHERE uploader_id = %s", (uid,))
        fixtures.APIContractTests.cleanup_rows(self)

    def _create_named_user(self, first_name: str, last_name: str):
        u = self.create_user()
        return self.db.execute(
            "UPDATE users SET first_name = %s, last_name = %s WHERE id = %s RETURNING *",
            (first_name, last_name, u["id"]),
        ).fetchone()

    def _create_course(self, owner, title: str, status: str = "published"):
        course = self.db.execute(
            """INSERT INTO disciplines (author_id, title, status, invite_code)
               VALUES (%s, %s, %s, %s) RETURNING *""",
            (owner["id"], title, status, uuid4().hex[:16]),
        ).fetchone()
        self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status)
               VALUES (%s, %s, 'owner', 'active') ON CONFLICT DO NOTHING""",
            (course["id"], owner["id"]),
        )
        return course

    def _add_member(
        self,
        course_id,
        user_id,
        role: str = "student",
        status: str = "active",
        team_id=None,
    ):
        return self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status, team_id)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (course_id, user_id, role, status, team_id),
        ).fetchone()["id"]

    def _create_assignment(
        self,
        course_id,
        title: str,
        *,
        lesson_id=None,
        is_team_work: bool = False,
        is_published: bool = True,
    ):
        return self.db.execute(
            """INSERT INTO assignments (
                   discipline_id, lesson_id, title, description_markdown,
                   is_team_work, is_published
               )
               VALUES (%s, %s, %s, 'ТЗ', %s, %s) RETURNING *""",
            (course_id, lesson_id, title, is_team_work, is_published),
        ).fetchone()

    def _create_submission(
        self,
        assignment_id,
        submitted_by,
        *,
        status: str = "submitted",
        attempt_number: int = 1,
        submitted_at: datetime | None = None,
        is_late: bool = False,
        score=None,
        team_id=None,
        answer_text: str | None = "Ответ студента",
    ):
        ts = submitted_at or datetime.now(timezone.utc)
        return self.db.execute(
            """INSERT INTO submissions (
                   assignment_id, team_id, submitted_by, status, attempt_number,
                   answer_text, submitted_at, is_late, score
               )
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
            (
                assignment_id,
                team_id,
                submitted_by,
                status,
                attempt_number,
                answer_text,
                ts,
                is_late,
                score,
            ),
        ).fetchone()

    def _attach_file(self, submission_id, uploader_id, *, meta: dict | None):
        return self.db.execute(
            """INSERT INTO files (
                   uploader_id, submission_id, file_type, url, file_name,
                   size_bytes, mime_type, meta
               )
               VALUES (%s, %s, 'document', 's3://bucket/key', 'work.pdf',
                       128, 'application/pdf', %s::jsonb)
               RETURNING id""",
            (
                uploader_id,
                submission_id,
                json.dumps(meta) if meta is not None else None,
            ),
        ).fetchone()["id"]

    def test_requires_auth_and_empty_200_for_student_and_teacher_without_submissions(self):
        self.assert_error(self.client.get("/api/submissions/recent"), 401)
        self.assert_error(
            self.client.get(
                "/api/submissions/recent",
                headers={"Authorization": "Bearer invalid-token"},
            ),
            401,
        )

        # Pure student gets 200 OK []
        course = self._create_course(self.teacher, "Алгоритмы")
        self._add_member(course["id"], self.student["id"], "student", "active")
        r_student = self.client.get(
            "/api/submissions/recent", headers=self.student_headers
        )
        self.assertEqual(r_student.status_code, 200, r_student.text)
        self.assertEqual(r_student.json(), [])

        # Teacher with published course but no submissions gets 200 OK []
        r_teacher = self.client.get(
            "/api/submissions/recent", headers=self.teacher_headers
        )
        self.assertEqual(r_teacher.status_code, 200, r_teacher.text)
        self.assertEqual(r_teacher.json(), [])

    def test_multi_course_teacher_owner_standalone_sorting_limit_and_contract(self):
        now = datetime.now(timezone.utc)
        co_owner = self._create_named_user("Олег", "Петров")
        student_b = self._create_named_user("Алексей", "Смирнов")

        # Course 1: current user is owner; standalone assignment (lesson_id IS NULL)
        c_algo = self._create_course(self.teacher, "Основы алгоритмов", status="published")
        self._add_member(c_algo["id"], self.student["id"], "student", "active")

        # Course 2: current user is invited teacher (role='teacher', status='active'); assignment with lesson
        c_db = self._create_course(co_owner, "Базы данных", status="published")
        self._add_member(c_db["id"], self.teacher["id"], "teacher", "active")
        self._add_member(c_db["id"], student_b["id"], "student", "active")
        lesson_db = self.db.execute(
            "INSERT INTO lessons (discipline_id, title, is_published) VALUES (%s, 'Урок 1', TRUE) RETURNING id",
            (c_db["id"],),
        ).fetchone()["id"]

        a_standalone = self._create_assignment(
            c_algo["id"], "Практика № 2", lesson_id=None
        )
        a_with_lesson = self._create_assignment(
            c_db["id"], "ЛР 1", lesson_id=lesson_db
        )
        a_oldest = self._create_assignment(
            c_algo["id"], "Практика № 1", lesson_id=None
        )

        s_old = self._create_submission(
            a_oldest["id"],
            self.student["id"],
            submitted_at=now - timedelta(hours=3),
            is_late=False,
        )
        s_mid = self._create_submission(
            a_with_lesson["id"],
            student_b["id"],
            submitted_at=now - timedelta(hours=1),
            is_late=True,
        )
        s_newest = self._create_submission(
            a_standalone["id"],
            self.student["id"],
            submitted_at=now - timedelta(minutes=5),
            is_late=False,
        )

        resp = self.client.get("/api/submissions/recent", headers=self.teacher_headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        items = resp.json()
        self.assertEqual(
            [x["submission_id"] for x in items],
            [str(s_newest["id"]), str(s_mid["id"]), str(s_old["id"])],
        )

        # Verify exact response fields and values on standalone assignment
        first = items[0]
        self.assertEqual(
            set(first.keys()),
            {
                "submission_id",
                "assignment_id",
                "assignment_title",
                "discipline_id",
                "discipline_title",
                "student_id",
                "student_first_name",
                "student_last_name",
                "submitted_at",
                "is_late",
                "status",
            },
        )
        self.assertEqual(first["assignment_id"], str(a_standalone["id"]))
        self.assertEqual(first["assignment_title"], "Практика № 2")
        self.assertEqual(first["discipline_id"], str(c_algo["id"]))
        self.assertEqual(first["discipline_title"], "Основы алгоритмов")
        self.assertEqual(first["student_id"], str(self.student["id"]))
        self.assertEqual(first["student_first_name"], "Мария")
        self.assertEqual(first["student_last_name"], "Лебедева")
        self.assertFalse(first["is_late"])
        self.assertEqual(first["status"], "submitted")

        # Verify second item (from role='teacher' course with is_late=True)
        second = items[1]
        self.assertEqual(second["discipline_title"], "Базы данных")
        self.assertEqual(second["student_first_name"], "Алексей")
        self.assertEqual(second["student_last_name"], "Смирнов")
        self.assertTrue(second["is_late"])

        # Limit parameter works
        r_lim = self.client.get(
            "/api/submissions/recent",
            params={"limit": 2},
            headers=self.teacher_headers,
        )
        self.assertEqual(r_lim.status_code, 200, r_lim.text)
        self.assertEqual(
            [x["submission_id"] for x in r_lim.json()],
            [str(s_newest["id"]), str(s_mid["id"])],
        )

        # Limit bounds validation
        self.assert_error(
            self.client.get(
                "/api/submissions/recent",
                params={"limit": 0},
                headers=self.teacher_headers,
            ),
            422,
        )
        self.assert_error(
            self.client.get(
                "/api/submissions/recent",
                params={"limit": 51},
                headers=self.teacher_headers,
            ),
            422,
        )

    def test_status_filtering_only_ungraded_and_multi_attempt_deduplication(self):
        now = datetime.now(timezone.utc)
        course = self._create_course(self.teacher, "Алгоритмы")
        self._add_member(course["id"], self.student["id"], "student", "active")
        teammate = self._create_named_user("Дмитрий", "Орлов")
        team = self.db.execute(
            "INSERT INTO teams (discipline_id, name) VALUES (%s, 'Команда А') RETURNING id",
            (course["id"],),
        ).fetchone()["id"]
        self.db.execute(
            "UPDATE discipline_members SET team_id = %s WHERE discipline_id = %s AND user_id = %s",
            (team, course["id"], self.student["id"]),
        )
        self._add_member(
            course["id"], teammate["id"], "student", "active", team_id=team
        )

        # 1. Pure ungraded submitted -> included in both modes
        a_ungraded = self._create_assignment(course["id"], "Непроверенная")
        s_ungraded = self._create_submission(
            a_ungraded["id"],
            self.student["id"],
            status="submitted",
            submitted_at=now - timedelta(minutes=10),
        )

        # 2. Graded -> excluded when only_ungraded=true, included when only_ungraded=false
        a_graded = self._create_assignment(course["id"], "Оценённая")
        s_graded = self._create_submission(
            a_graded["id"],
            self.student["id"],
            status="graded",
            score=95,
            submitted_at=now - timedelta(minutes=20),
        )

        # 3. Draft -> excluded in BOTH modes
        a_draft = self._create_assignment(course["id"], "Черновик")
        self._create_submission(
            a_draft["id"],
            self.student["id"],
            status="draft",
            submitted_at=now - timedelta(minutes=1),
        )

        # 4. Returned / in_review / submitted-with-score -> excluded from only_ungraded=true
        a_returned = self._create_assignment(course["id"], "Возвращённая")
        self._create_submission(
            a_returned["id"],
            self.student["id"],
            status="returned",
            submitted_at=now - timedelta(minutes=2),
        )
        a_in_review = self._create_assignment(course["id"], "На проверке")
        self._create_submission(
            a_in_review["id"],
            self.student["id"],
            status="in_review",
            submitted_at=now - timedelta(minutes=3),
        )
        a_scored_submitted = self._create_assignment(course["id"], "С баллом но submitted")
        s_scored_submitted = self._create_submission(
            a_scored_submitted["id"],
            self.student["id"],
            status="submitted",
            score=80,
            submitted_at=now - timedelta(minutes=4),
        )

        # 5. Multi-attempt: attempt 1 submitted, attempt 2 graded -> old attempt 1 MUST NOT resurface
        a_att_graded = self._create_assignment(course["id"], "Попытка 1->2 (graded)")
        self._create_submission(
            a_att_graded["id"],
            self.student["id"],
            status="submitted",
            attempt_number=1,
            submitted_at=now - timedelta(minutes=40),
        )
        s_att2_graded = self._create_submission(
            a_att_graded["id"],
            self.student["id"],
            status="graded",
            score=88,
            attempt_number=2,
            submitted_at=now - timedelta(minutes=15),
        )

        # 6. Multi-attempt: attempt 1 returned, attempt 2 submitted -> attempt 2 included once
        a_att_resub = self._create_assignment(course["id"], "Попытка 1->2 (submitted)")
        self._create_submission(
            a_att_resub["id"],
            self.student["id"],
            status="returned",
            attempt_number=1,
            submitted_at=now - timedelta(minutes=50),
        )
        s_att2_sub = self._create_submission(
            a_att_resub["id"],
            self.student["id"],
            status="submitted",
            attempt_number=2,
            submitted_at=now - timedelta(minutes=5),
        )

        # 7. Multi-attempt: attempt 1 submitted, attempt 2 draft -> attempt 1 MUST NOT resurface
        a_att_draft = self._create_assignment(course["id"], "Попытка 1->2 (draft)")
        self._create_submission(
            a_att_draft["id"],
            self.student["id"],
            status="submitted",
            attempt_number=1,
            submitted_at=now - timedelta(minutes=60),
        )
        self._create_submission(
            a_att_draft["id"],
            self.student["id"],
            status="draft",
            attempt_number=2,
            submitted_at=now - timedelta(minutes=6),
        )

        # 8. Team multi-attempt across teammates: attempt 1 submitted (student), attempt 2 graded (teammate)
        a_team = self._create_assignment(
            course["id"], "Командная 1->2", is_team_work=True
        )
        self._create_submission(
            a_team["id"],
            self.student["id"],
            status="submitted",
            attempt_number=1,
            team_id=team,
            submitted_at=now - timedelta(minutes=70),
        )
        s_team_att2 = self._create_submission(
            a_team["id"],
            teammate["id"],
            status="graded",
            score=100,
            attempt_number=2,
            team_id=team,
            submitted_at=now - timedelta(minutes=12),
        )

        # Default only_ungraded=true -> strictly s_att2_sub and s_ungraded
        r_ungraded = self.client.get(
            "/api/submissions/recent", headers=self.teacher_headers
        )
        self.assertEqual(r_ungraded.status_code, 200, r_ungraded.text)
        self.assertEqual(
            [x["submission_id"] for x in r_ungraded.json()],
            [str(s_att2_sub["id"]), str(s_ungraded["id"])],
        )

        # only_ungraded=false -> submitted + graded latest attempts only (no draft/returned/in_review, no old attempts)
        r_all = self.client.get(
            "/api/submissions/recent",
            params={"only_ungraded": False},
            headers=self.teacher_headers,
        )
        self.assertEqual(r_all.status_code, 200, r_all.text)
        self.assertEqual(
            [(x["submission_id"], x["status"]) for x in r_all.json()],
            [
                (str(s_scored_submitted["id"]), "submitted"),
                (str(s_att2_sub["id"]), "submitted"),
                (str(s_ungraded["id"]), "submitted"),
                (str(s_team_att2["id"]), "graded"),
                (str(s_att2_graded["id"]), "graded"),
                (str(s_graded["id"]), "graded"),
            ],
        )

    def test_excludes_foreign_student_role_unpublished_courses_and_inactive_students(self):
        now = datetime.now(timezone.utc)
        other_teacher = self._create_named_user("Сергей", "Волков")
        left_student = self._create_named_user("Игорь", "Бывший")
        invited_student = self._create_named_user("Елена", "Приглашённая")
        deactivated_student = self._create_named_user("Антон", "Удалённый")
        co_teacher = self._create_named_user("Ольга", "Коллега")

        # Valid published course where self.teacher is owner
        c_ok = self._create_course(self.teacher, "Рабочий курс", status="published")
        self._add_member(c_ok["id"], self.student["id"], "student", "active")
        self._add_member(c_ok["id"], left_student["id"], "student", "left")
        self._add_member(c_ok["id"], invited_student["id"], "student", "invited")
        self._add_member(c_ok["id"], deactivated_student["id"], "student", "active")
        self._add_member(c_ok["id"], co_teacher["id"], "teacher", "active")
        self.db.execute(
            "UPDATE users SET is_active = FALSE WHERE id = %s",
            (deactivated_student["id"],),
        )

        a_ok = self._create_assignment(c_ok["id"], "Нормальная работа")
        s_valid = self._create_submission(
            a_ok["id"], self.student["id"], submitted_at=now - timedelta(minutes=30)
        )
        # Excluded student/member states inside valid course
        self._create_submission(
            a_ok["id"], left_student["id"], submitted_at=now - timedelta(minutes=1)
        )
        self._create_submission(
            a_ok["id"], invited_student["id"], submitted_at=now - timedelta(minutes=2)
        )
        self._create_submission(
            a_ok["id"], deactivated_student["id"], submitted_at=now - timedelta(minutes=3)
        )
        self._create_submission(
            a_ok["id"], co_teacher["id"], submitted_at=now - timedelta(minutes=4)
        )

        # Excluded courses:
        # 1) Foreign course
        c_foreign = self._create_course(other_teacher, "Чужой курс", status="published")
        self._add_member(c_foreign["id"], self.student["id"], "student", "active")
        self._create_submission(
            self._create_assignment(c_foreign["id"], "Чужое задание")["id"],
            self.student["id"],
        )

        # 2) Course where self.teacher is a student
        c_as_student = self._create_course(other_teacher, "Я студент", status="published")
        self._add_member(c_as_student["id"], self.teacher["id"], "student", "active")
        self._add_member(c_as_student["id"], self.student["id"], "student", "active")
        self._create_submission(
            self._create_assignment(c_as_student["id"], "Задание одногруппника")["id"],
            self.student["id"],
        )

        # 3) Course where self.teacher has status='left'
        c_left_teacher = self._create_course(other_teacher, "Покинул преподавание", status="published")
        self._add_member(c_left_teacher["id"], self.teacher["id"], "teacher", "left")
        self._add_member(c_left_teacher["id"], self.student["id"], "student", "active")
        self._create_submission(
            self._create_assignment(c_left_teacher["id"], "Бывший курс")["id"],
            self.student["id"],
        )

        # 4) Draft course
        c_draft = self._create_course(self.teacher, "Черновик курса", status="draft")
        self._add_member(c_draft["id"], self.student["id"], "student", "active")
        self._create_submission(
            self._create_assignment(c_draft["id"], "В черновике")["id"],
            self.student["id"],
        )

        # 5) Archived course
        c_archived = self._create_course(self.teacher, "Архив курса", status="archived")
        self._add_member(c_archived["id"], self.student["id"], "student", "active")
        self._create_submission(
            self._create_assignment(c_archived["id"], "В архиве")["id"],
            self.student["id"],
        )

        resp = self.client.get("/api/submissions/recent", headers=self.teacher_headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(
            [x["submission_id"] for x in resp.json()],
            [str(s_valid["id"])],
        )

    def test_s3_upload_status_consistency_with_assignment_submissions(self):
        now = datetime.now(timezone.utc)
        course = self._create_course(self.teacher, "S3 курс", status="published")
        self._add_member(course["id"], self.student["id"], "student", "active")

        a_text = self._create_assignment(course["id"], "Только текст")
        a_link = self._create_assignment(course["id"], "Внешняя ссылка")
        a_ready = self._create_assignment(course["id"], "S3 готов")
        a_pending = self._create_assignment(course["id"], "S3 в процессе")

        s_text = self._create_submission(
            a_text["id"], self.student["id"], submitted_at=now - timedelta(minutes=40)
        )
        s_link = self._create_submission(
            a_link["id"], self.student["id"], submitted_at=now - timedelta(minutes=30)
        )
        self._attach_file(s_link["id"], self.student["id"], meta=None)

        s_ready = self._create_submission(
            a_ready["id"], self.student["id"], submitted_at=now - timedelta(minutes=20)
        )
        self._attach_file(
            s_ready["id"],
            self.student["id"],
            meta={"storage": "s3", "bucket": "b", "key": "k1", "upload_status": "ready"},
        )

        s_pending = self._create_submission(
            a_pending["id"], self.student["id"], submitted_at=now - timedelta(minutes=10)
        )
        pending_file_id = self._attach_file(
            s_pending["id"],
            self.student["id"],
            meta={"storage": "s3", "bucket": "b", "key": "k2", "upload_status": "pending"},
        )

        # Pending S3 upload is excluded until confirmed ready
        r_before = self.client.get(
            "/api/submissions/recent", headers=self.teacher_headers
        )
        self.assertEqual(r_before.status_code, 200, r_before.text)
        self.assertEqual(
            [x["submission_id"] for x in r_before.json()],
            [str(s_ready["id"]), str(s_link["id"]), str(s_text["id"])],
        )

        # Once upload_status becomes 'ready', it immediately appears at the top
        self.db.execute(
            """UPDATE files
               SET meta = jsonb_set(meta, '{upload_status}', '"ready"'::jsonb)
               WHERE id = %s""",
            (pending_file_id,),
        )
        r_after = self.client.get(
            "/api/submissions/recent", headers=self.teacher_headers
        )
        self.assertEqual(r_after.status_code, 200, r_after.text)
        self.assertEqual(
            [x["submission_id"] for x in r_after.json()],
            [
                str(s_pending["id"]),
                str(s_ready["id"]),
                str(s_link["id"]),
                str(s_text["id"]),
            ],
        )

    def test_tie_breaker_and_single_sql_query(self):
        same_ts = datetime.now(timezone.utc) - timedelta(minutes=5)
        course = self._create_course(self.teacher, "Алгоритмы tie-break")
        student_b = self._create_named_user("Павел", "Морозов")
        self._add_member(course["id"], self.student["id"], "student", "active")
        self._add_member(course["id"], student_b["id"], "student", "active")

        a = self._create_assignment(course["id"], "Одинаковое время")
        s1 = self._create_submission(
            a["id"], self.student["id"], submitted_at=same_ts
        )
        s2 = self._create_submission(
            a["id"], student_b["id"], submitted_at=same_ts
        )
        expected_ids = sorted([str(s1["id"]), str(s2["id"])], reverse=True)

        resp = self.client.get("/api/submissions/recent", headers=self.teacher_headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual([x["submission_id"] for x in resp.json()], expected_ids)

        # Verify strictly 1 SQL statement is executed (no N+1)
        url = os.environ["TEST_DATABASE_URL"]
        executed_queries: list[str] = []

        class _CountingCursor:
            def __init__(self, inner):
                self._inner = inner

            async def __aenter__(self):
                self._ctx = await self._inner.__aenter__()
                return self

            async def __aexit__(self, *exc):
                return await self._inner.__aexit__(*exc)

            async def execute(self, query, params=None):
                executed_queries.append(str(query))
                return await self._ctx.execute(query, params)

            async def fetchall(self):
                return await self._ctx.fetchall()

        class _CountingConn:
            def __init__(self, inner):
                self._inner = inner

            def cursor(self, *args, **kwargs):
                return _CountingCursor(self._inner.cursor(*args, **kwargs))

        async def _run_single_query_check():
            async with await psycopg.AsyncConnection.connect(url) as conn:
                rows = await methods.get_teacher_recent_submissions(
                    _CountingConn(conn), self.teacher["id"], limit=10, only_ungraded=True
                )
                return rows

        rows = asyncio.run(_run_single_query_check())
        self.assertEqual(len(executed_queries), 1)
        self.assertNotIn("INNER JOIN lessons", executed_queries[0].upper())
        self.assertEqual([str(r["submission_id"]) for r in rows], expected_ids)

    def test_openapi_registers_recent_submissions_contract(self):
        spec = app.openapi()
        self.assertIn("/api/submissions/recent", spec["paths"])
        op = spec["paths"]["/api/submissions/recent"]["get"]
        param_names = {p["name"] for p in op["parameters"]}
        self.assertEqual(param_names, {"limit", "only_ungraded"})
        resp_schema = op["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(resp_schema["type"], "array")
        self.assertTrue(resp_schema["items"]["$ref"].endswith("/RecentSubmissionItem"))


if __name__ == "__main__":
    unittest.main()
