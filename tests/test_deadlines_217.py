"""Tests for Task #217: GET /api/deadlines across all active published courses."""

from __future__ import annotations

import asyncio
import sys
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import test_api as fixtures


class Deadlines217Tests(unittest.TestCase):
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
        self.student_headers = self.headers
        self.teacher_headers = {"Authorization": "Bearer " + self.token(self.teacher["id"])}

    def cleanup_rows(self):
        for uid in self.user_ids:
            self.db.execute("DELETE FROM files WHERE uploader_id = %s", (uid,))
        fixtures.APIContractTests.cleanup_rows(self)

    def _create_course(self, owner, title, status="published"):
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

    def _add_member(self, course_id, user_id, role="student", status="active"):
        return self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (course_id, user_id, role, status),
        ).fetchone()["id"]

    def _create_assignment(
        self,
        course_id,
        title,
        due_date,
        *,
        lesson_id=None,
        is_published=True,
        target_type="all",
    ):
        return self.db.execute(
            """INSERT INTO assignments (
                   discipline_id, lesson_id, title, description_markdown,
                   due_date, is_published, target_type
               )
               VALUES (%s, %s, %s, 'ТЗ', %s, %s, %s) RETURNING *""",
            (course_id, lesson_id, title, due_date, is_published, target_type),
        ).fetchone()

    def test_requires_auth_and_returns_empty_list_200(self):
        self.assert_error(self.client.get("/api/deadlines"), 401)
        resp = self.client.get("/api/deadlines", headers=self.student_headers)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json(), [])

    def test_deadlines_across_multiple_courses_filters_and_sorting(self):
        now = datetime.now(timezone.utc)

        # Published courses where self.student is active student / teacher
        c_db = self._create_course(self.teacher, "Базы данных", status="published")
        c_os = self._create_course(self.teacher, "Операционные системы", status="published")
        c_teach = self._create_course(self.student, "Мой курс (owner)", status="published")

        # Excluded courses / memberships
        c_draft = self._create_course(self.teacher, "Черновик", status="draft")
        c_archived = self._create_course(self.teacher, "Архив", status="archived")
        c_left = self._create_course(self.teacher, "Покинутый", status="published")
        c_invited = self._create_course(self.teacher, "Приглашён", status="published")

        m_db = self._add_member(c_db["id"], self.student["id"], "student", "active")
        self._add_member(c_os["id"], self.student["id"], "student", "active")
        self._add_member(c_draft["id"], self.student["id"], "student", "active")
        self._add_member(c_archived["id"], self.student["id"], "student", "active")
        self._add_member(c_left["id"], self.student["id"], "student", "left")
        self._add_member(c_invited["id"], self.student["id"], "student", "invited")

        lesson_db = self.db.execute(
            "INSERT INTO lessons (discipline_id, title, is_published) VALUES (%s, 'Урок 1', TRUE) RETURNING id",
            (c_db["id"],),
        ).fetchone()["id"]

        # Included upcoming deadlines
        a_standalone_soon = self._create_assignment(
            c_os["id"], "ЛР 1 (без урока)", now + timedelta(days=1), lesson_id=None
        )
        a_lesson_mid = self._create_assignment(
            c_db["id"], "ЛР 2 (с уроком)", now + timedelta(days=3), lesson_id=lesson_db
        )
        a_submitted = self._create_assignment(
            c_db["id"], "ЛР 3 (уже сдана)", now + timedelta(days=2)
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status) VALUES (%s, %s, 'submitted')",
            (a_submitted["id"], self.student["id"]),
        )
        a_returned = self._create_assignment(
            c_os["id"], "ЛР 4 (возвращена)", now + timedelta(days=4)
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status) VALUES (%s, %s, 'returned')",
            (a_returned["id"], self.student["id"]),
        )
        a_owner_far = self._create_assignment(
            c_teach["id"], "Проверка курса", now + timedelta(days=10)
        )

        # Selective: one targeted, one not targeted
        a_sel_yes = self._create_assignment(
            c_db["id"], "Выборочно (моё)", now + timedelta(days=5), target_type="selective"
        )
        self.db.execute(
            "INSERT INTO assignment_targets (assignment_id, member_id) VALUES (%s, %s)",
            (a_sel_yes["id"], m_db),
        )
        self._create_assignment(
            c_db["id"], "Выборочно (чужое)", now + timedelta(days=1), target_type="selective"
        )

        # Excluded items: past due, no due_date, unpublished, draft/archived/left/invited courses
        self._create_assignment(c_db["id"], "Просрочено", now - timedelta(hours=1))
        self._create_assignment(c_db["id"], "Без дедлайна", None)
        self._create_assignment(
            c_db["id"], "Неопубликовано", now + timedelta(days=1), is_published=False
        )
        self._create_assignment(c_draft["id"], "В черновике", now + timedelta(days=1))
        self._create_assignment(c_archived["id"], "В архиве", now + timedelta(days=1))
        self._create_assignment(c_left["id"], "Покинутый курс", now + timedelta(days=1))
        self._create_assignment(c_invited["id"], "Приглашённый курс", now + timedelta(days=1))

        # 1. Default (only_unsubmitted=true, role=all)
        r = self.client.get("/api/deadlines", headers=self.student_headers)
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()
        self.assertEqual(
            [x["assignment_id"] for x in items],
            [
                str(a_standalone_soon["id"]),
                str(a_lesson_mid["id"]),
                str(a_returned["id"]),
                str(a_sel_yes["id"]),
                str(a_owner_far["id"]),
            ],
        )
        # Verify exact response fields
        first = items[0]
        self.assertEqual(
            set(first.keys()),
            {
                "assignment_id",
                "title",
                "due_date",
                "discipline_id",
                "discipline_title",
                "course_role",
                "submission_status",
            },
        )
        self.assertEqual(first["discipline_title"], "Операционные системы")
        self.assertEqual(first["course_role"], "student")
        self.assertEqual(first["submission_status"], "not_submitted")

        # Returned assignment is included with submission_status='returned'
        self.assertEqual(items[2]["submission_status"], "returned")

        # Owner assignment has course_role='owner' and submission_status=None
        self.assertEqual(items[4]["course_role"], "owner")
        self.assertIsNone(items[4]["submission_status"])

        # 2. only_unsubmitted=false includes the already submitted assignment in due_date order
        r_all = self.client.get(
            "/api/deadlines",
            params={"only_unsubmitted": False},
            headers=self.student_headers,
        )
        self.assertEqual(r_all.status_code, 200, r_all.text)
        all_items = r_all.json()
        self.assertEqual(all_items[1]["assignment_id"], str(a_submitted["id"]))
        self.assertEqual(all_items[1]["submission_status"], "submitted")

        # 3. days horizon + limit
        r_days = self.client.get(
            "/api/deadlines",
            params={"days": 3, "limit": 2},
            headers=self.student_headers,
        )
        self.assertEqual(r_days.status_code, 200, r_days.text)
        self.assertEqual(
            [x["assignment_id"] for x in r_days.json()],
            [str(a_standalone_soon["id"]), str(a_lesson_mid["id"])],
        )

        # 4. role filter (student vs teacher)
        r_student = self.client.get(
            "/api/deadlines",
            params={"role": "student"},
            headers=self.student_headers,
        )
        self.assertTrue(all(x["course_role"] == "student" for x in r_student.json()))
        self.assertNotIn(str(a_owner_far["id"]), [x["assignment_id"] for x in r_student.json()])

        r_teacher = self.client.get(
            "/api/deadlines",
            params={"role": "teacher"},
            headers=self.student_headers,
        )
        self.assertEqual([x["assignment_id"] for x in r_teacher.json()], [str(a_owner_far["id"])])

        # 5. Query validation bounds
        self.assert_error(
            self.client.get("/api/deadlines", params={"limit": 0}, headers=self.student_headers),
            422,
        )
        self.assert_error(
            self.client.get("/api/deadlines", params={"limit": 51}, headers=self.student_headers),
            422,
        )
        self.assert_error(
            self.client.get("/api/deadlines", params={"days": 0}, headers=self.student_headers),
            422,
        )

    def test_multiple_attempts_no_duplicates_and_unpublished_lesson_visibility(self):
        now = datetime.now(timezone.utc)
        course = self._create_course(self.teacher, "Алгоритмы", status="published")
        self._add_member(course["id"], self.student["id"], "student", "active")

        draft_lesson = self.db.execute(
            "INSERT INTO lessons (discipline_id, title, is_published) VALUES (%s, 'Черновой урок', FALSE) RETURNING id",
            (course["id"],),
        ).fetchone()["id"]

        # Assignment 1: attempt 1 returned, attempt 2 submitted -> latest is 'submitted' (no duplicate)
        a_latest_submitted = self._create_assignment(
            course["id"], "ЛР попытки 1->2 (submitted)", now + timedelta(days=2)
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'returned', 1)",
            (a_latest_submitted["id"], self.student["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 2)",
            (a_latest_submitted["id"], self.student["id"]),
        )

        # Assignment 2: attempt 1 submitted, attempt 2 returned -> latest is 'returned' (no duplicate)
        a_latest_returned = self._create_assignment(
            course["id"], "ЛР попытки 1->2 (returned)", now + timedelta(days=3)
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
            (a_latest_returned["id"], self.student["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'returned', 2)",
            (a_latest_returned["id"], self.student["id"]),
        )

        # Assignment 3: attached to unpublished lesson -> hidden for student, visible for owner/teacher
        a_draft_lesson = self._create_assignment(
            course["id"],
            "ЛР в неопубликованном уроке",
            now + timedelta(days=1),
            lesson_id=draft_lesson,
            is_published=True,
        )

        # Student with only_unsubmitted=true sees ONLY a_latest_returned (single row, no duplicates, no draft lesson)
        r_unsub = self.client.get("/api/deadlines", headers=self.student_headers)
        self.assertEqual(r_unsub.status_code, 200, r_unsub.text)
        self.assertEqual(
            [(x["assignment_id"], x["submission_status"]) for x in r_unsub.json()],
            [(str(a_latest_returned["id"]), "returned")],
        )

        # Student with only_unsubmitted=false sees both assignments once each, with latest attempt statuses, still no draft lesson
        r_all = self.client.get(
            "/api/deadlines",
            params={"only_unsubmitted": False},
            headers=self.student_headers,
        )
        self.assertEqual(r_all.status_code, 200, r_all.text)
        self.assertEqual(
            [(x["assignment_id"], x["submission_status"]) for x in r_all.json()],
            [
                (str(a_latest_submitted["id"]), "submitted"),
                (str(a_latest_returned["id"]), "returned"),
            ],
        )

        # Teacher/owner sees all 3 including assignment attached to unpublished lesson
        r_teacher = self.client.get("/api/deadlines", headers=self.teacher_headers)
        self.assertEqual(r_teacher.status_code, 200, r_teacher.text)
        self.assertEqual(
            [x["assignment_id"] for x in r_teacher.json()],
            [
                str(a_draft_lesson["id"]),
                str(a_latest_submitted["id"]),
                str(a_latest_returned["id"]),
            ],
        )


if __name__ == "__main__":
    unittest.main()
