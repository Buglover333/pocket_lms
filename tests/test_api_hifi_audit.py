"""Regression and contract tests for Hi-fi screen audit backend tasks (Tasks 1-6)."""

from __future__ import annotations

import asyncio
import io
import json
import os
import socket
import sys
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import boto3
from botocore.exceptions import ClientError
import psycopg

import test_api as fixtures
from backend.api.main import MAX_MULTIPART_BODY_BYTES, app
from backend.db import methods
from backend.s3 import storage


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _make_valid_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document>Material docx</w:document>")
    return buf.getvalue()


def _make_corrupt_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("readme.txt", "not a real docx")
    return buf.getvalue()


class _CountingCursorWrapper:
    def __init__(self, inner, executed_queries: list[str]):
        self._inner = inner
        self._executed_queries = executed_queries
        self._ctx = None

    async def __aenter__(self):
        self._ctx = await self._inner.__aenter__()
        return self

    async def __aexit__(self, *exc):
        return await self._inner.__aexit__(*exc)

    async def execute(self, query, params=None):
        self._executed_queries.append(str(query))
        return await self._ctx.execute(query, params)

    async def fetchall(self):
        return await self._ctx.fetchall()


class _QueryCounterConn:
    def __init__(self, inner):
        self._inner = inner
        self.executed_queries: list[str] = []

    def cursor(self, *args, **kwargs):
        return _CountingCursorWrapper(
            self._inner.cursor(*args, **kwargs), self.executed_queries
        )


class HiFiAuditBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.APIContractTests.setUpClass.__func__(cls)
        from moto.server import ThreadedMotoServer

        cls.port = _find_free_port()
        cls.endpoint_url = f"http://127.0.0.1:{cls.port}"
        cls.bucket = "pocket-lms-hifi-audit-test"
        cls.server = ThreadedMotoServer(ip_address="127.0.0.1", port=cls.port)
        cls.server.start()
        cls.addClassCleanup(cls.server.stop)

        cls.s3_client = boto3.client(
            "s3",
            endpoint_url=cls.endpoint_url,
            region_name="us-east-1",
            aws_access_key_id="testkey",
            aws_secret_access_key="testsecret",
        )
        cls.s3_client.create_bucket(Bucket=cls.bucket)

    create_user = fixtures.APIContractTests.create_user
    token = fixtures.APIContractTests.token
    assert_error = fixtures.APIContractTests.assert_error

    def setUp(self):
        fixtures.APIContractTests.setUp(self)
        storage._cached_s3_client.cache_clear()
        self.s3_env = patch.dict(
            os.environ,
            {
                "S3_BUCKET": self.bucket,
                "S3_ENDPOINT_URL": self.endpoint_url,
                "AWS_ACCESS_KEY_ID": "testkey",
                "AWS_SECRET_ACCESS_KEY": "testsecret",
                "AWS_DEFAULT_REGION": "us-east-1",
            },
        )
        self.s3_env.start()
        self.addCleanup(self.s3_env.stop)

        self.owner = self.other
        self.student = self.user
        self.owner_headers = {"Authorization": "Bearer " + self.token(self.owner["id"])}
        self.student_headers = self.headers

    def cleanup_rows(self):
        for uid in self.user_ids:
            self.db.execute("DELETE FROM files WHERE uploader_id = %s", (uid,))
        fixtures.APIContractTests.cleanup_rows(self)

    def _create_course(self, owner=None, title="Курс аудита", status="published"):
        owner = owner or self.owner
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

    def _add_member(self, course_id, user_id, role="student", status="active", team_id=None):
        return self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status, team_id)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (course_id, user_id, role, status, team_id),
        ).fetchone()["id"]

    def _create_lesson(self, course_id, title="Урок 1", *, is_published=True, order_index=0):
        return self.db.execute(
            """INSERT INTO lessons (discipline_id, title, order_index, is_published, created_by)
               VALUES (%s, %s, %s, %s, %s) RETURNING *""",
            (course_id, title, order_index, is_published, self.owner["id"]),
        ).fetchone()

    def _create_assignment(
        self,
        course_id,
        title="Задание 1",
        *,
        lesson_id=None,
        target_type="all",
        is_team_work=False,
        is_published=True,
        max_score=100,
    ):
        return self.db.execute(
            """INSERT INTO assignments (
                   discipline_id, lesson_id, title, description_markdown,
                   target_type, is_team_work, is_published, max_score, created_by
               )
               VALUES (%s, %s, %s, 'ТЗ', %s, %s, %s, %s, %s) RETURNING *""",
            (
                course_id,
                lesson_id,
                title,
                target_type,
                is_team_work,
                is_published,
                max_score,
                self.owner["id"],
            ),
        ).fetchone()

    def _s3_exists(self, key: str) -> bool:
        try:
            self.s3_client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def _s3_get(self, key: str) -> bytes:
        return self.s3_client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    # ------------------------------------------------------------------
    # Task 1: POST /api/materials/{material_id}/upload
    # ------------------------------------------------------------------

    def test_material_upload_success_short_db_conns_and_access_control(self):
        course = self._create_course(status="draft")
        lesson = self._create_lesson(course["id"], "Черновик урока", is_published=False)
        lid = lesson["id"]

        teacher = self.create_user()
        teacher_h = {"Authorization": "Bearer " + self.token(teacher["id"])}
        self._add_member(course["id"], teacher["id"], role="teacher", status="active")

        self._add_member(course["id"], self.student["id"], role="student", status="active")

        outsider = self.create_user()
        outsider_h = {"Authorization": "Bearer " + self.token(outsider["id"])}

        left_teacher = self.create_user()
        left_teacher_h = {"Authorization": "Bearer " + self.token(left_teacher["id"])}
        self._add_member(course["id"], left_teacher["id"], role="teacher", status="left")

        admin = self.create_user()
        self.db.execute("UPDATE users SET is_admin = TRUE WHERE id = %s", (admin["id"],))
        admin_h = {"Authorization": "Bearer " + self.token(admin["id"])}

        # Nonexistent material -> 404
        self.assert_error(
            self.client.post(
                f"/api/materials/{uuid4()}/upload",
                files={"file": ("notes.pdf", b"%PDF-1.7\nhi", "application/pdf")},
                headers=self.owner_headers,
            ),
            404,
        )

        # Student, outsider, and left teacher -> 403 (even on published course & lesson)
        for hdrs in (self.student_headers, outsider_h, left_teacher_h):
            self.assert_error(
                self.client.post(
                    f"/api/materials/{lid}/upload",
                    files={"file": ("notes.pdf", b"%PDF-1.7\nhi", "application/pdf")},
                    headers=hdrs,
                ),
                403,
            )

        self.db.execute("UPDATE disciplines SET status = 'published' WHERE id = %s", (course["id"],))
        self.db.execute("UPDATE lessons SET is_published = TRUE WHERE id = %s", (lid,))
        for hdrs in (self.student_headers, outsider_h, left_teacher_h):
            self.assert_error(
                self.client.post(
                    f"/api/materials/{lid}/upload",
                    files={"file": ("notes.pdf", b"%PDF-1.7\nhi", "application/pdf")},
                    headers=hdrs,
                ),
                403,
            )

        # Verify ZERO open PostgreSQL connections during S3 upload
        real_upload = storage.upload_fileobj
        observed_conns: list[int] = []

        def check_zero_db_conns_then_upload(key, file_obj, content_type):
            row = self.db.execute(
                """SELECT count(*) AS n
                   FROM pg_stat_activity
                   WHERE datname = current_database()
                     AND pid <> pg_backend_pid()"""
            ).fetchone()
            observed_conns.append(row["n"])
            return real_upload(key, file_obj, content_type)

        pdf_bytes = b"%PDF-1.7\nLecture notes content"
        with patch(
            "backend.api.routers.files.storage.upload_fileobj",
            side_effect=check_zero_db_conns_then_upload,
        ):
            r_teacher = self.client.post(
                f"/api/materials/{lid}/upload",
                files={"file": ("Лекция 1.pdf", pdf_bytes, "application/pdf")},
                headers=teacher_h,
            )
        self.assertEqual(r_teacher.status_code, 201, r_teacher.text)
        self.assertEqual(observed_conns, [0])

        body = r_teacher.json()
        self.assertEqual(body["lesson_id"], str(lid))
        self.assertIsNone(body["submission_id"])
        self.assertEqual(body["uploader_id"], str(teacher["id"]))
        self.assertEqual(body["file_type"], "document")
        self.assertEqual(body["file_name"], "Лекция 1.pdf")
        self.assertEqual(body["size_bytes"], len(pdf_bytes))
        self.assertEqual(body["mime_type"], "application/pdf")
        meta = body["meta"]
        self.assertEqual(meta["storage"], "s3")
        self.assertEqual(meta["bucket"], self.bucket)
        self.assertEqual(meta["upload_status"], "ready")
        self.assertEqual(meta["key"], meta["s3_key"])
        self.assertTrue(meta["s3_key"].startswith(f"lessons/{lid}/"))
        self.assertTrue(self._s3_exists(meta["s3_key"]))
        self.assertEqual(self._s3_get(meta["s3_key"]), pdf_bytes)

        # Download via backend endpoint works immediately for course student
        dl = self.client.get(f"/api/files/{body['id']}/download", headers=self.student_headers)
        self.assertEqual(dl.status_code, 200, dl.text)
        self.assertEqual(dl.content, pdf_bytes)

        # Owner and admin can also upload additional files (multi-file material support)
        docx_bytes = _make_valid_docx()
        r_owner = self.client.post(
            f"/api/materials/{lid}/upload",
            files={
                "file": (
                    "slides.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            headers=self.owner_headers,
        )
        self.assertEqual(r_owner.status_code, 201, r_owner.text)

        r_admin = self.client.post(
            f"/api/materials/{lid}/upload",
            files={"file": ("shot.png", b"\x89PNG\r\n\x1a\npayload", "image/png")},
            headers=admin_h,
        )
        self.assertEqual(r_admin.status_code, 201, r_admin.text)

        db_files = self.db.execute(
            "SELECT id FROM files WHERE lesson_id = %s", (lid,)
        ).fetchall()
        self.assertEqual(len(db_files), 3)

    def test_material_upload_validation_middleware_413_and_orphan_cleanup(self):
        course = self._create_course()
        lesson = self._create_lesson(course["id"], "Урок валидации")
        lid = lesson["id"]

        # Empty file -> 400
        self.assert_error(
            self.client.post(
                f"/api/materials/{lid}/upload",
                files={"file": ("empty.pdf", b"", "application/pdf")},
                headers=self.owner_headers,
            ),
            400,
        )

        # Forbidden extensions / spoofed magic bytes / corrupt OOXML -> 415
        for fname, content, mime in [
            ("evil.exe", b"MZ\x90\x00", "application/octet-stream"),
            ("xss.svg", b"<svg/>", "image/svg+xml"),
            ("fake.pdf", b"MZ\x90\x00not-pdf", "application/pdf"),
            (
                "broken.docx",
                _make_corrupt_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        ]:
            with self.subTest(fname=fname):
                self.assert_error(
                    self.client.post(
                        f"/api/materials/{lid}/upload",
                        files={"file": (fname, content, mime)},
                        headers=self.owner_headers,
                    ),
                    415,
                )

        # Oversized > 25 MB + 1 MB -> 413 from MultipartSizeLimitMiddleware BEFORE handler runs
        with patch("backend.api.routers.files.upload_material_file") as mock_handler:
            r_hdr = self.client.post(
                f"/api/materials/{lid}/upload",
                content=b"small",
                headers={
                    **self.owner_headers,
                    "Content-Type": "multipart/form-data; boundary=abc",
                    "Content-Length": str(MAX_MULTIPART_BODY_BYTES + 1),
                },
            )
        self.assert_error(r_hdr, 413)
        mock_handler.assert_not_called()

        def chunked_big():
            yield (
                b"--bound\r\n"
                b'Content-Disposition: form-data; name="file"; filename="big.pdf"\r\n'
                b"Content-Type: application/pdf\r\n\r\n%PDF-1.4\n"
            )
            for _ in range(27):
                yield b"A" * (1024 * 1024)
            yield b"\r\n--bound--\r\n"

        r_chunked = self.client.post(
            f"/api/materials/{lid}/upload",
            content=chunked_big(),
            headers={
                **self.owner_headers,
                "Content-Type": "multipart/form-data; boundary=bound",
            },
        )
        self.assert_error(r_chunked, 413)

        # > 25 MB but <= 26 MB middleware cap -> 413 from validate_and_spool_upload
        over_25mb = b"%PDF-1.4\n" + b"B" * (25 * 1024 * 1024)
        r_over_25 = self.client.post(
            f"/api/materials/{lid}/upload",
            files={"file": ("over25.pdf", over_25mb, "application/pdf")},
            headers=self.owner_headers,
        )
        self.assert_error(r_over_25, 413)

        # DB error after S3 upload -> orphan S3 object deleted, 500 returned
        uploaded_keys: list[str] = []
        real_upload = storage.upload_fileobj

        def record_upload(key, file_obj, content_type):
            uploaded_keys.append(key)
            return real_upload(key, file_obj, content_type)

        with patch(
            "backend.api.routers.files.storage.upload_fileobj",
            side_effect=record_upload,
        ), patch(
            "backend.db.methods.create_file",
            side_effect=RuntimeError("Simulated DB failure"),
        ):
            r_db_err = self.client.post(
                f"/api/materials/{lid}/upload",
                files={"file": ("orphan.pdf", b"%PDF-1.4\norp", "application/pdf")},
                headers=self.owner_headers,
            )
        self.assert_error(r_db_err, 500)
        self.assertEqual(len(uploaded_keys), 1)
        self.assertFalse(self._s3_exists(uploaded_keys[0]))
        self.assertEqual(
            self.db.execute("SELECT count(*) AS n FROM files WHERE lesson_id = %s", (lid,)).fetchone()["n"],
            0,
        )

        # CancelledError after S3 upload -> orphan S3 object deleted
        with patch(
            "backend.api.routers.files.storage.upload_fileobj",
            side_effect=record_upload,
        ), patch(
            "backend.db.methods.create_file",
            side_effect=asyncio.CancelledError(),
        ):
            with self.assertRaises((asyncio.CancelledError, RuntimeError)):
                self.client.post(
                    f"/api/materials/{lid}/upload",
                    files={"file": ("cancel.pdf", b"%PDF-1.4\ncancel", "application/pdf")},
                    headers=self.owner_headers,
                )
        self.assertEqual(len(uploaded_keys), 2)
        self.assertFalse(self._s3_exists(uploaded_keys[1]))

    # ------------------------------------------------------------------
    # Task 2: Preserve feedback in POST /api/grade_submission
    # ------------------------------------------------------------------

    def test_grade_submission_preserves_feedback_when_omitted_and_updates_when_explicit(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"], role="student", status="active")
        assignment = self._create_assignment(course["id"], "Эссе")
        sub_id = self.db.execute(
            """INSERT INTO submissions (assignment_id, submitted_by, status, answer_text)
               VALUES (%s, %s, 'submitted', 'Ответ') RETURNING id""",
            (assignment["id"], self.student["id"]),
        ).fetchone()["id"]

        # 1. Grade with initial feedback
        r1 = self.client.post(
            "/api/grade_submission",
            params={"submission_id": str(sub_id)},
            json={"score": 70, "feedback": "Хорошее начало"},
            headers=self.owner_headers,
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["score"], 70)
        self.assertEqual(r1.json()["feedback"], "Хорошее начало")

        # 2. Re-grade updating only score (no "feedback" key) -> feedback preserved
        r2 = self.client.post(
            "/api/grade_submission",
            params={"submission_id": str(sub_id)},
            json={"score": 85},
            headers=self.owner_headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertEqual(r2.json()["score"], 85)
        self.assertEqual(r2.json()["feedback"], "Хорошее начало")
        row = self.db.execute("SELECT score, feedback FROM submissions WHERE id = %s", (sub_id,)).fetchone()
        self.assertEqual(float(row["score"]), 85)
        self.assertEqual(row["feedback"], "Хорошее начало")

        # 3. Re-grade via assignment_id + student_id without "feedback" -> still preserved
        r3 = self.client.post(
            "/api/grade_submission",
            params={"assignment_id": str(assignment["id"]), "student_id": str(self.student["id"])},
            json={"score": 90},
            headers=self.owner_headers,
        )
        self.assertEqual(r3.status_code, 200, r3.text)
        self.assertEqual(r3.json()["score"], 90)
        self.assertEqual(r3.json()["feedback"], "Хорошее начало")

        # 4. Explicit new feedback updates it
        r4 = self.client.post(
            "/api/grade_submission",
            params={"submission_id": str(sub_id)},
            json={"score": 95, "feedback": "Новый"},
            headers=self.owner_headers,
        )
        self.assertEqual(r4.status_code, 200, r4.text)
        self.assertEqual(r4.json()["feedback"], "Новый")

        # 5. Explicit "feedback": null clears it to None / NULL
        r5 = self.client.post(
            "/api/grade_submission",
            params={"submission_id": str(sub_id)},
            json={"score": 96, "feedback": None},
            headers=self.owner_headers,
        )
        self.assertEqual(r5.status_code, 200, r5.text)
        self.assertIsNone(r5.json()["feedback"])
        self.assertIsNone(
            self.db.execute("SELECT feedback FROM submissions WHERE id = %s", (sub_id,)).fetchone()["feedback"]
        )

        # 6. return_submission remains unchanged
        r6 = self.client.post(
            "/api/return_submission",
            params={"submission_id": str(sub_id), "feedback": "Доработать"},
            headers=self.owner_headers,
        )
        self.assertEqual(r6.status_code, 200, r6.text)
        self.assertEqual(r6.json()["status"], "returned")
        self.assertIsNone(r6.json()["score"])
        self.assertEqual(r6.json()["feedback"], "Доработать")

    # ------------------------------------------------------------------
    # Task 3: GET /api/get_assignment_data returns discipline_title & role
    # ------------------------------------------------------------------

    def test_get_assignment_data_returns_discipline_title_and_role(self):
        course = self._create_course(title="Архитектура ЭВМ")
        teacher = self.create_user()
        teacher_h = {"Authorization": "Bearer " + self.token(teacher["id"])}
        self._add_member(course["id"], teacher["id"], role="teacher", status="active")
        self._add_member(course["id"], self.student["id"], role="student", status="active")

        admin = self.create_user()
        self.db.execute("UPDATE users SET is_admin = TRUE WHERE id = %s", (admin["id"],))
        admin_h = {"Authorization": "Bearer " + self.token(admin["id"])}

        lesson = self._create_lesson(course["id"], "Урок 1")
        a_with_lesson = self._create_assignment(course["id"], "ЛР 1", lesson_id=lesson["id"])
        a_standalone = self._create_assignment(course["id"], "ЛР 2", lesson_id=None)

        for aid in (a_with_lesson["id"], a_standalone["id"]):
            for hdrs, expected_role in (
                (self.owner_headers, "owner"),
                (teacher_h, "teacher"),
                (self.student_headers, "student"),
                (admin_h, None),
            ):
                r = self.client.get(
                    "/api/get_assignment_data",
                    params={"assignment_id": str(aid)},
                    headers=hdrs,
                )
                self.assertEqual(r.status_code, 200, r.text)
                data = r.json()
                self.assertEqual(data["discipline_title"], "Архитектура ЭВМ")
                self.assertEqual(data["role"], expected_role)

    # ------------------------------------------------------------------
    # Task 4: X-Total-Count header in GET /api/submissions/recent
    # ------------------------------------------------------------------

    def test_recent_submissions_x_total_count_header(self):
        # Empty for student and teacher -> X-Total-Count: "0"
        r_empty_student = self.client.get("/api/submissions/recent", headers=self.student_headers)
        self.assertEqual(r_empty_student.status_code, 200)
        self.assertEqual(r_empty_student.json(), [])
        self.assertEqual(r_empty_student.headers.get("x-total-count"), "0")

        r_empty_teacher = self.client.get("/api/submissions/recent", headers=self.owner_headers)
        self.assertEqual(r_empty_teacher.status_code, 200)
        self.assertEqual(r_empty_teacher.json(), [])
        self.assertEqual(r_empty_teacher.headers.get("x-total-count"), "0")

        course = self._create_course(title="Математика")
        s1 = self.student
        s2 = self.create_user()
        s3 = self.create_user()
        for stu in (s1, s2, s3):
            self._add_member(course["id"], stu["id"], role="student", status="active")

        a = self._create_assignment(course["id"], "Домашняя работа")
        now = datetime.now(timezone.utc)
        for idx, stu in enumerate((s1, s2, s3)):
            self.db.execute(
                """INSERT INTO submissions (assignment_id, submitted_by, status, submitted_at)
                   VALUES (%s, %s, 'submitted', %s)""",
                (a["id"], stu["id"], now - timedelta(minutes=idx)),
            )

        # Request with limit=2 when total=3
        r_limited = self.client.get(
            "/api/submissions/recent",
            params={"limit": 2},
            headers=self.owner_headers,
        )
        self.assertEqual(r_limited.status_code, 200, r_limited.text)
        self.assertEqual(r_limited.headers.get("x-total-count"), "3")
        items = r_limited.json()
        self.assertIsInstance(items, list)
        self.assertEqual(len(items), 2)
        for item in items:
            self.assertNotIn("total_count", item)

    # ------------------------------------------------------------------
    # Task 5A: Attachments summary in GET /api/get_materials (1 SQL query)
    # ------------------------------------------------------------------

    def test_get_materials_returns_files_without_pending_s3_and_single_sql_query(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"], role="student", status="active")
        l1 = self._create_lesson(course["id"], "Урок с файлами", order_index=1)
        l2 = self._create_lesson(course["id"], "Урок пустой", order_index=2)

        link_id = self.db.execute(
            """INSERT INTO files (uploader_id, lesson_id, file_type, url, file_name)
               VALUES (%s, %s, 'link', 'https://example.com/video', 'Видеолекция') RETURNING id""",
            (self.owner["id"], l1["id"]),
        ).fetchone()["id"]
        ready_id = self.db.execute(
            """INSERT INTO files (uploader_id, lesson_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, %s, 'document', 's3://b/k1', 'slides.pdf', 2048, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"k1","upload_status":"ready"}'::jsonb)
               RETURNING id""",
            (self.owner["id"], l1["id"]),
        ).fetchone()["id"]
        # Pending S3 upload must be excluded
        self.db.execute(
            """INSERT INTO files (uploader_id, lesson_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, %s, 'document', 's3://b/k2', 'pending.pdf', 512, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"k2","upload_status":"pending"}'::jsonb)""",
            (self.owner["id"], l1["id"]),
        )

        r = self.client.get(
            "/api/get_materials",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["items"]
        self.assertEqual([x["id"] for x in items], [str(l1["id"]), str(l2["id"])])
        self.assertEqual(
            [f["id"] for f in items[0]["files"]],
            [str(link_id), str(ready_id)],
        )
        self.assertEqual(items[0]["files"][0]["file_type"], "link")
        self.assertEqual(items[0]["files"][0]["file_name"], "Видеолекция")
        self.assertIsNone(items[0]["files"][0]["size_bytes"])
        self.assertEqual(items[0]["files"][1]["size_bytes"], 2048)
        self.assertEqual(items[0]["files"][1]["mime_type"], "application/pdf")
        self.assertEqual(items[1]["files"], [])

        # Verify strictly 1 SQL query in methods.get_lessons_by_discipline
        url = os.environ["TEST_DATABASE_URL"]

        async def _count_queries():
            async with await psycopg.AsyncConnection.connect(url) as conn:
                cc = _QueryCounterConn(conn)
                rows = await methods.get_lessons_by_discipline(cc, course["id"])
                return cc.executed_queries, rows

        queries, rows = asyncio.run(_count_queries())
        self.assertEqual(len(queries), 1)
        self.assertEqual(len(rows), 2)

    # ------------------------------------------------------------------
    # Task 5B: Submission counts in GET /api/get_assignments (1 SQL query)
    # ------------------------------------------------------------------

    def test_get_assignments_staff_counts_selective_attempts_and_student_none(self):
        course = self._create_course()
        s_submitted = self.student
        s_in_review = self.create_user()
        s_graded = self.create_user()
        s_draft = self.create_user()
        s_not_sub = self.create_user()
        s_left = self.create_user()
        s_inactive = self.create_user()
        co_teacher = self.create_user()

        m_sub = self._add_member(course["id"], s_submitted["id"], role="student", status="active")
        m_rev = self._add_member(course["id"], s_in_review["id"], role="student", status="active")
        self._add_member(course["id"], s_graded["id"], role="student", status="active")
        self._add_member(course["id"], s_draft["id"], role="student", status="active")
        m_not = self._add_member(course["id"], s_not_sub["id"], role="student", status="active")
        self._add_member(course["id"], s_left["id"], role="student", status="left")
        self._add_member(course["id"], s_inactive["id"], role="student", status="active")
        self._add_member(course["id"], co_teacher["id"], role="teacher", status="active")
        self.db.execute("UPDATE users SET is_active = FALSE WHERE id = %s", (s_inactive["id"],))

        a_all = self._create_assignment(course["id"], "Всем")
        a_sel = self._create_assignment(course["id"], "Выборочно", target_type="selective")
        a_empty = self._create_assignment(course["id"], "Без сдач")

        # Targets for a_sel: only s_submitted, s_in_review, s_not_sub
        self.db.execute(
            "INSERT INTO assignment_targets (assignment_id, member_id) VALUES (%s, %s), (%s, %s), (%s, %s)",
            (a_sel["id"], m_sub, a_sel["id"], m_rev, a_sel["id"], m_not),
        )

        # For a_all:
        # s_submitted: attempt 1 graded -> attempt 2 submitted (NULL score) => latest is submitted (counts in BOTH)
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, score) VALUES (%s, %s, 'graded', 1, 80)",
            (a_all["id"], s_submitted["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 2)",
            (a_all["id"], s_submitted["id"]),
        )
        # s_in_review: in_review (NULL score) => counts in BOTH
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'in_review', 1)",
            (a_all["id"], s_in_review["id"]),
        )
        # s_graded: attempt 1 submitted -> attempt 2 graded => counts ONLY in submitted_count
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
            (a_all["id"], s_graded["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, score) VALUES (%s, %s, 'graded', 2, 95)",
            (a_all["id"], s_graded["id"]),
        )
        # s_draft: attempt 1 submitted -> attempt 2 draft => counts in NEITHER
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
            (a_all["id"], s_draft["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'draft', 2)",
            (a_all["id"], s_draft["id"]),
        )
        # Excluded members/teachers with submissions => must NOT be counted
        for excluded_u in (s_left, s_inactive, co_teacher):
            self.db.execute(
                "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
                (a_all["id"], excluded_u["id"]),
            )

        # For a_sel:
        # s_submitted -> submitted; s_in_review -> graded; s_graded (NOT targeted) -> submitted (excluded by selective!)
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
            (a_sel["id"], s_submitted["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, score) VALUES (%s, %s, 'graded', 1, 100)",
            (a_sel["id"], s_in_review["id"]),
        )
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 1)",
            (a_sel["id"], s_graded["id"]),
        )

        # Staff (owner & co_teacher) get accurate counts
        co_teacher_h = {"Authorization": "Bearer " + self.token(co_teacher["id"])}
        for hdrs in (self.owner_headers, co_teacher_h):
            r_staff = self.client.get(
                "/api/get_assignments",
                params={"course_id": str(course["id"])},
                headers=hdrs,
            )
            self.assertEqual(r_staff.status_code, 200, r_staff.text)
            by_id = {x["id"]: x for x in r_staff.json()}
            self.assertEqual(by_id[str(a_all["id"])]["submitted_count"], 3)
            self.assertEqual(by_id[str(a_all["id"])]["ungraded_count"], 2)
            self.assertEqual(by_id[str(a_sel["id"])]["submitted_count"], 2)
            self.assertEqual(by_id[str(a_sel["id"])]["ungraded_count"], 1)
            self.assertEqual(by_id[str(a_empty["id"])]["submitted_count"], 0)
            self.assertEqual(by_id[str(a_empty["id"])]["ungraded_count"], 0)

        # Student gets None for both counts
        r_student = self.client.get(
            "/api/get_assignments",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(r_student.status_code, 200, r_student.text)
        for item in r_student.json():
            self.assertIsNone(item["submitted_count"])
            self.assertIsNone(item["ungraded_count"])

        # Verify strictly 1 SQL query
        url = os.environ["TEST_DATABASE_URL"]

        async def _count_queries():
            async with await psycopg.AsyncConnection.connect(url) as conn:
                cc = _QueryCounterConn(conn)
                rows = await methods.get_assignments_by_discipline(
                    cc, course["id"], user_id=self.owner["id"], staff=True
                )
                return cc.executed_queries, rows

        queries, _ = asyncio.run(_count_queries())
        self.assertEqual(len(queries), 1)

    # ------------------------------------------------------------------
    # Task 6: Files in GET /api/get_submissions (1 SQL query)
    # ------------------------------------------------------------------

    def test_get_submissions_includes_ready_and_link_files_excludes_pending(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"], role="student", status="active")
        a = self._create_assignment(course["id"], "Лабораторная")

        sub1 = self.db.execute(
            """INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, answer_text)
               VALUES (%s, %s, 'returned', 1, 'Попытка 1') RETURNING id""",
            (a["id"], self.student["id"]),
        ).fetchone()["id"]
        sub2 = self.db.execute(
            """INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, answer_text)
               VALUES (%s, %s, 'submitted', 2, 'Попытка 2') RETURNING id""",
            (a["id"], self.student["id"]),
        ).fetchone()["id"]

        link_id = self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name)
               VALUES (%s, %s, 'link', 'https://github.com/example/pr', 'PR #1') RETURNING id""",
            (self.student["id"], sub1),
        ).fetchone()["id"]

        ready_id = self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, %s, 'document', 's3://b/sub2', 'solution.pdf', 4096, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"sub2","upload_status":"ready"}'::jsonb)
               RETURNING id""",
            (self.student["id"], sub2),
        ).fetchone()["id"]
        self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, %s, 'document', 's3://b/pending', 'pending.pdf', 999, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"pending","upload_status":"pending"}'::jsonb)""",
            (self.student["id"], sub2),
        )

        # Student sees own submissions with files
        r = self.client.get(
            "/api/get_submissions",
            params={"assignment_id": str(a["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["items"]
        self.assertEqual([x["id"] for x in items], [str(sub2), str(sub1)])
        self.assertEqual(len(items[0]["files"]), 1)
        f0 = items[0]["files"][0]
        self.assertEqual(f0["id"], str(ready_id))
        self.assertEqual(f0["file_name"], "solution.pdf")
        self.assertEqual(f0["size_bytes"], 4096)
        self.assertEqual(f0["mime_type"], "application/pdf")
        self.assertEqual(f0["meta"]["upload_status"], "ready")
        self.assertEqual(len(items[1]["files"]), 1)
        self.assertEqual(items[1]["files"][0]["id"], str(link_id))
        self.assertEqual(items[1]["files"][0]["file_type"], "link")

        # Teacher requesting student's submissions also gets files
        r_t = self.client.get(
            "/api/get_submissions",
            params={"assignment_id": str(a["id"]), "student_id": str(self.student["id"])},
            headers=self.owner_headers,
        )
        self.assertEqual(r_t.status_code, 200, r_t.text)
        self.assertEqual(r_t.json()["items"][0]["files"][0]["id"], str(ready_id))

        # get_submission_data continues working unchanged
        r_detail = self.client.get(
            "/api/get_submission_data",
            params={"submission_id": str(sub2)},
            headers=self.student_headers,
        )
        self.assertEqual(r_detail.status_code, 200, r_detail.text)
        self.assertEqual(r_detail.json()["submission"]["id"], str(sub2))

        # Verify strictly 1 SQL query
        url = os.environ["TEST_DATABASE_URL"]

        async def _count_queries():
            async with await psycopg.AsyncConnection.connect(url) as conn:
                cc = _QueryCounterConn(conn)
                rows = await methods.get_user_submissions(cc, self.student["id"], a["id"])
                return cc.executed_queries, rows

        queries, _ = asyncio.run(_count_queries())
        self.assertEqual(len(queries), 1)


if __name__ == "__main__":
    unittest.main()
