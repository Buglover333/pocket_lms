"""Tests for course role, author info, invite_code visibility, and accept_invitation edge cases."""

import re
import unittest
from unittest.mock import patch

import test_api as fixtures
from backend.api.main import app
from backend.schemas.data import INVITE_CODE_ALPHABET, INVITE_CODE_LENGTH

INVITE_PATTERN = re.compile(rf"^[{re.escape(INVITE_CODE_ALPHABET)}]{{{INVITE_CODE_LENGTH}}}$")


class CourseRoleAndInviteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.APIContractTests.setUpClass.__func__(cls)

    create_user = fixtures.APIContractTests.create_user
    token = fixtures.APIContractTests.token
    assert_error = fixtures.APIContractTests.assert_error
    cleanup_rows = fixtures.APIContractTests.cleanup_rows

    def setUp(self):
        fixtures.APIContractTests.setUp(self)
        self.db.execute("DELETE FROM auth_rate_limits")
        self.db.execute(
            "UPDATE users SET first_name='Пётр', last_name='Преподаватель' WHERE id=%s",
            (self.other["id"],),
        )
        self.other["first_name"] = "Пётр"
        self.other["last_name"] = "Преподаватель"
        self.other_headers = {"Authorization": "Bearer " + self.token(self.other["id"])}

    def _create_course(self, owner=None, headers=None, status="published", title="Тест курс"):
        owner = owner or self.other
        headers = headers or self.other_headers
        r = self.client.post(
            "/api/create_course",
            json={"title": title, "author_id": str(owner["id"]), "status": status},
            headers=headers,
        )
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_create_course_generates_uniform_code_and_retries_on_collision(self):
        first = self._create_course(title="Первый")
        self.assertRegex(first["invite_code"], INVITE_PATTERN)
        for ambiguous in ("0", "O", "1", "I", "L"):
            self.assertNotIn(ambiguous, first["invite_code"])

        fresh_code = "ABCD2345"
        with patch(
            "backend.api.routers.courses.generate_invite_code",
            side_effect=[first["invite_code"], fresh_code],
        ):
            second = self._create_course(title="Второй")
        self.assertEqual(second["invite_code"], fresh_code)

    def test_get_courses_returns_role_author_name_and_excludes_left(self):
        c_owner = self._create_course(owner=self.user, headers=self.headers, title="Мой курс")
        c_teacher = self._create_course(owner=self.other, headers=self.other_headers, title="Преподаю")
        c_student = self._create_course(owner=self.other, headers=self.other_headers, title="Учусь")
        c_left = self._create_course(owner=self.other, headers=self.other_headers, title="Покинул")

        self.db.execute(
            "INSERT INTO discipline_members(discipline_id, user_id, role, status) VALUES (%s, %s, 'teacher', 'active')",
            (c_teacher["id"], self.user["id"]),
        )
        self.db.execute(
            "INSERT INTO discipline_members(discipline_id, user_id, role, status) VALUES (%s, %s, 'student', 'active')",
            (c_student["id"], self.user["id"]),
        )
        self.db.execute(
            "INSERT INTO discipline_members(discipline_id, user_id, role, status) VALUES (%s, %s, 'student', 'left')",
            (c_left["id"], self.user["id"]),
        )

        r = self.client.get(
            "/api/get_courses", params={"user_id": self.user["id"]}, headers=self.headers
        )
        self.assertEqual(r.status_code, 200, r.text)
        by_id = {item["id"]: item for item in r.json()}

        self.assertNotIn(c_left["id"], by_id)
        self.assertEqual(by_id[c_owner["id"]]["role"], "owner")
        self.assertEqual(by_id[c_owner["id"]]["author_first_name"], "Иван")
        self.assertEqual(by_id[c_owner["id"]]["author_last_name"], "Иванов")

        self.assertEqual(by_id[c_teacher["id"]]["role"], "teacher")
        self.assertEqual(by_id[c_teacher["id"]]["author_first_name"], "Пётр")
        self.assertEqual(by_id[c_teacher["id"]]["author_last_name"], "Преподаватель")

        self.assertEqual(by_id[c_student["id"]]["role"], "student")
        self.assertEqual(by_id[c_student["id"]]["author_first_name"], "Пётр")
        self.assertEqual(by_id[c_student["id"]]["author_last_name"], "Преподаватель")

    def test_get_course_data_exposes_invite_code_only_to_owner_and_teacher(self):
        course = self._create_course(owner=self.other, headers=self.other_headers)
        teacher = self.create_user()
        teacher_h = {"Authorization": "Bearer " + self.token(teacher["id"])}
        student = self.create_user()
        student_h = {"Authorization": "Bearer " + self.token(student["id"])}

        self.db.execute(
            "INSERT INTO discipline_members(discipline_id, user_id, role, status) VALUES (%s, %s, 'teacher', 'active')",
            (course["id"], teacher["id"]),
        )
        self.db.execute(
            "INSERT INTO discipline_members(discipline_id, user_id, role, status) VALUES (%s, %s, 'student', 'active')",
            (course["id"], student["id"]),
        )

        owner_resp = self.client.get(
            "/api/get_course_data", params={"course_id": course["id"]}, headers=self.other_headers
        )
        self.assertEqual(owner_resp.status_code, 200, owner_resp.text)
        self.assertEqual(owner_resp.json()["role"], "owner")
        self.assertEqual(owner_resp.json()["invite_code"], course["invite_code"])
        self.assertEqual(owner_resp.json()["author_first_name"], "Пётр")
        self.assertEqual(owner_resp.json()["author_last_name"], "Преподаватель")

        teacher_resp = self.client.get(
            "/api/get_course_data", params={"course_id": course["id"]}, headers=teacher_h
        )
        self.assertEqual(teacher_resp.status_code, 200, teacher_resp.text)
        self.assertEqual(teacher_resp.json()["role"], "teacher")
        self.assertEqual(teacher_resp.json()["invite_code"], course["invite_code"])

        student_resp = self.client.get(
            "/api/get_course_data", params={"course_id": course["id"]}, headers=student_h
        )
        self.assertEqual(student_resp.status_code, 200, student_resp.text)
        self.assertEqual(student_resp.json()["role"], "student")
        self.assertIn("invite_code", student_resp.json())
        self.assertIsNone(student_resp.json()["invite_code"])

    def test_accept_invitation_course_code_flows_and_edge_cases(self):
        published = self._create_course(owner=self.other, headers=self.other_headers, status="published")
        draft = self._create_course(owner=self.other, headers=self.other_headers, status="draft")
        archived = self._create_course(owner=self.other, headers=self.other_headers, status="published")
        self.db.execute("UPDATE disciplines SET status='archived' WHERE id=%s", (archived["id"],))

        # 1. Invalid / whitespace-only code -> 404
        for bad_code in ("UNKNOWN9", "   "):
            r = self.client.post(
                "/api/accept_invitation",
                params={"invite_code": bad_code},
                headers=self.headers,
            )
            self.assert_error(r, 404)

        # 2. Draft and archived courses -> 403 (both course invite_code and scoped invitation)
        for closed_course in (draft, archived):
            r = self.client.post(
                "/api/accept_invitation",
                params={"invite_code": closed_course["invite_code"]},
                headers=self.headers,
            )
            self.assert_error(r, 403)
            inv_r = self.client.post(
                "/api/create_invitation",
                json={"course_id": closed_course["id"], "role": "student"},
                headers=self.other_headers,
            )
            self.assertEqual(inv_r.status_code, 201, inv_r.text)
            self.assert_error(
                self.client.post(
                    "/api/accept_invitation",
                    params={"invite_code": inv_r.json()["invite_code"]},
                    headers=self.headers,
                ),
                403,
            )

        # 3. Successful join with whitespace + lowercase normalization
        raw_input = f"  {published['invite_code'].lower()}  "
        join_resp = self.client.post(
            "/api/accept_invitation",
            params={"invite_code": raw_input},
            headers=self.headers,
        )
        self.assertEqual(join_resp.status_code, 200, join_resp.text)
        body = join_resp.json()
        self.assertEqual(body["discipline_id"], published["id"])
        self.assertEqual(body["course_ids"], [published["id"]])
        self.assertEqual(body["role"], "student")
        self.assertFalse(body["already_accepted"])

        # 4. Already active member -> 409 Conflict with discipline_id
        conflict_resp = self.client.post(
            "/api/accept_invitation",
            params={"invite_code": published["invite_code"]},
            headers=self.headers,
        )
        self.assertEqual(conflict_resp.status_code, 409, conflict_resp.text)
        self.assertEqual(conflict_resp.json()["discipline_id"], published["id"])
        self.assertIsInstance(conflict_resp.json()["detail"], str)

        # Owner also gets 409 with discipline_id if using own course code
        owner_conflict = self.client.post(
            "/api/accept_invitation",
            params={"invite_code": published["invite_code"]},
            headers=self.other_headers,
        )
        self.assertEqual(owner_conflict.status_code, 409, owner_conflict.text)
        self.assertEqual(owner_conflict.json()["discipline_id"], published["id"])

        # 5. Excluded member (status='left') cannot self-rejoin via static course invite_code -> 403,
        #    but can rejoin via a new personal invitation from create_invitation -> 200
        remove_resp = self.client.delete(
            "/api/remove_course_member",
            params={"course_id": published["id"], "member_user_id": self.user["id"]},
            headers=self.other_headers,
        )
        self.assertEqual(remove_resp.status_code, 200, remove_resp.text)

        rejoin_by_code = self.client.post(
            "/api/accept_invitation",
            params={"invite_code": published["invite_code"].lower()},
            headers=self.headers,
        )
        self.assert_error(rejoin_by_code, 403)

        courses_after_exclude = self.client.get(
            "/api/get_courses", params={"user_id": self.user["id"]}, headers=self.headers
        ).json()
        self.assertNotIn(published["id"], [c["id"] for c in courses_after_exclude])

        inv_resp = self.client.post(
            "/api/create_invitation",
            json={"course_id": published["id"], "role": "student"},
            headers=self.other_headers,
        )
        self.assertEqual(inv_resp.status_code, 201, inv_resp.text)
        rejoin_by_invite = self.client.post(
            "/api/accept_invitation",
            params={"invite_code": inv_resp.json()["invite_code"]},
            headers=self.headers,
        )
        self.assertEqual(rejoin_by_invite.status_code, 200, rejoin_by_invite.text)
        self.assertEqual(rejoin_by_invite.json()["discipline_id"], published["id"])
        self.assertEqual(rejoin_by_invite.json()["role"], "student")

        courses_after_rejoin = self.client.get(
            "/api/get_courses", params={"user_id": self.user["id"]}, headers=self.headers
        ).json()
        self.assertIn(published["id"], [c["id"] for c in courses_after_rejoin])

    def test_openapi_schema_types_for_courses_and_accept_invitation(self):
        spec = app.openapi()
        schemas = spec["components"]["schemas"]

        course_item = schemas["CourseItem"]["properties"]
        self.assertIn("role", course_item)
        self.assertIn("author_first_name", course_item)
        self.assertIn("author_last_name", course_item)

        course_data = schemas["CourseDataResponse"]["properties"]
        self.assertIn("role", course_data)
        self.assertIn("author_first_name", course_data)
        self.assertIn("author_last_name", course_data)
        invite_anyof = course_data["invite_code"]["anyOf"]
        self.assertEqual({item["type"] for item in invite_anyof}, {"string", "null"})

        accept_409 = spec["paths"]["/api/accept_invitation"]["post"]["responses"]["409"][
            "content"
        ]["application/json"]["schema"]["$ref"]
        self.assertTrue(accept_409.endswith("/AlreadyMemberErrorResponse"))
        self.assertIn("discipline_id", schemas["AlreadyMemberErrorResponse"]["properties"])


if __name__ == "__main__":
    unittest.main()
