"""Tests for Task #216: course-bound assignments, not_submitted statuses,
strict integer grading, and unified file validation (25 MB + allowlist + magic bytes).
"""

from __future__ import annotations

import asyncio
import io
import os
import socket
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4
import zipfile

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import boto3
from botocore.exceptions import ClientError
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

import test_api as fixtures
from backend.s3 import storage
from backend.services.file_validation import (
    MAX_FILE_SIZE_BYTES,
    build_content_disposition,
    clean_display_filename,
    sanitize_filename,
    validate_and_spool_upload,
    validate_file_metadata,
    validate_magic_bytes,
)


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_valid_docx() -> bytes:
    return _make_zip_bytes(
        {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<w:document/>"}
    )


def _make_valid_xlsx() -> bytes:
    return _make_zip_bytes(
        {"[Content_Types].xml": b"<Types/>", "xl/workbook.xml": b"<workbook/>"}
    )


def _make_valid_pptx() -> bytes:
    return _make_zip_bytes(
        {"[Content_Types].xml": b"<Types/>", "ppt/presentation.xml": b"<p:presentation/>"}
    )


def _make_valid_odt() -> bytes:
    return _make_zip_bytes({"mimetype": b"application/vnd.oasis.opendocument.text"})


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _ChunkedDummyUpload:
    """Fake UploadFile yielding chunks on demand to verify early abort on >25 MB."""

    def __init__(self, filename: str, content_type: str, chunk_size: int, num_chunks: int):
        self.filename = filename
        self.content_type = content_type
        self._chunk = b"%PDF-1.4\n" + b"A" * (chunk_size - 9)
        self._chunk_size = chunk_size
        self._remaining = num_chunks
        self.chunks_read = 0

    async def read(self, size: int = -1) -> bytes:
        if self._remaining <= 0:
            return b""
        self._remaining -= 1
        self.chunks_read += 1
        return self._chunk if self.chunks_read == 1 else b"A" * self._chunk_size


class FileValidationUnitTests(unittest.TestCase):
    def _make_upload(self, filename: str, data: bytes, content_type: str) -> UploadFile:
        return UploadFile(
            file=io.BytesIO(data),
            filename=filename,
            headers=Headers({"content-type": content_type}),
        )

    def test_empty_file_returns_400(self):
        upload = self._make_upload("empty.pdf", b"", "application/pdf")
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(validate_and_spool_upload(upload))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_oversized_file_aborts_early_with_413(self):
        # 30 chunks of 1 MB = 30 MB total; validator must abort on chunk 26, never reading all 30.
        upload = _ChunkedDummyUpload("huge.pdf", "application/pdf", 1024 * 1024, 30)
        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(validate_and_spool_upload(upload))
        self.assertEqual(ctx.exception.status_code, 413)
        self.assertEqual(upload.chunks_read, 26)

    def test_forbidden_extensions_return_415(self):
        for bad_name, mime in [
            ("malware.exe", "application/octet-stream"),
            ("script.bat", "text/plain"),
            ("run.sh", "text/plain"),
            ("installer.msi", "application/octet-stream"),
            ("lib.dll", "application/octet-stream"),
            ("evil.ps1", "text/plain"),
            ("shell.php", "text/plain"),
            ("xss.svg", "image/svg+xml"),
            ("noext", "application/octet-stream"),
        ]:
            with self.subTest(bad_name=bad_name):
                upload = self._make_upload(bad_name, b"hello", mime)
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(validate_and_spool_upload(upload))
                self.assertEqual(ctx.exception.status_code, 415)

    def test_spoofed_magic_bytes_return_415(self):
        empty_zip = _make_zip_bytes({})
        plain_zip = _make_zip_bytes({"readme.txt": b"hello"})
        cases = [
            ("fake.pdf", b"MZ\x90\x00\x03\x00fake-exe", "application/pdf"),
            ("fake.png", b"NOT-A-PNG-HEADER", "image/png"),
            ("fake.jpg", b"GIF89a-not-jpeg", "image/jpeg"),
            ("fake.webp", b"RIFF1234AVI ", "image/webp"),
            ("fake.zip", b"not-a-zip-archive", "application/zip"),
            ("fake.rtf", b"not-an-rtf-file", "application/rtf"),
            ("fake.doc", b"not-ole2-document", "application/msword"),
            ("fake.xls", b"not-ole2-sheet", "application/vnd.ms-excel"),
            ("fake.ppt", b"not-ole2-slides", "application/vnd.ms-powerpoint"),
            (
                "fake.docx",
                b"MZ\x90\x00not-a-docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            (
                "empty_zip.docx",
                empty_zip,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            (
                "plain_zip.docx",
                plain_zip,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            (
                "wrong_ooxml.xlsx",
                _make_valid_docx(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            (
                "wrong_odt.odt",
                plain_zip,
                "application/vnd.oasis.opendocument.text",
            ),
            # Executables and NUL bytes disguised as text/code extensions
            ("pe.txt", b"MZ\x90\x00\x03\x00binary", "text/plain"),
            ("elf.py", b"\x7fELF\x02\x01\x01\x00binary", "text/plain"),
            ("macho.sql", b"\xcf\xfa\xed\xfebinary", "text/plain"),
            ("nul.py", b"print('hi')\x00binary", "text/plain"),
            ("nul.txt", b"hello\x00world", "text/plain"),
        ]
        for filename, payload, mime in cases:
            with self.subTest(filename=filename):
                upload = self._make_upload(filename, payload, mime)
                with self.assertRaises(HTTPException) as ctx:
                    asyncio.run(validate_and_spool_upload(upload))
                self.assertEqual(ctx.exception.status_code, 415)

    def test_valid_files_pass_validation(self):
        cases = [
            ("report.pdf", b"%PDF-1.7\ncontent", "application/pdf", "document"),
            (
                "lab.docx",
                _make_valid_docx(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "document",
            ),
            (
                "table.xlsx",
                _make_valid_xlsx(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "document",
            ),
            (
                "slides.pptx",
                _make_valid_pptx(),
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                "document",
            ),
            (
                "doc.odt",
                _make_valid_odt(),
                "application/vnd.oasis.opendocument.text",
                "document",
            ),
            ("legacy.doc", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1ole2", "application/msword", "document"),
            ("notes.rtf", b"{\\rtf1\\ansi Hello}", "application/rtf", "document"),
            ("solution.py", b"print('ok')\n", "text/plain", "document"),
            ("schema.sql", b"SELECT 1;\n", "application/octet-stream", "document"),
            ("diagram.dbml", b"Table users { id uuid }", "text/plain", "document"),
            ("archive.zip", _make_zip_bytes({"a.txt": b"1"}), "application/zip", "archive"),
            ("shot.png", b"\x89PNG\r\n\x1a\nrest", "image/png", "image"),
            ("photo.jpg", b"\xff\xd8\xff\xe0jpeg", "image/jpeg", "image"),
            ("pic.webp", b"RIFF\x10\x00\x00\x00WEBP", "image/webp", "image"),
        ]
        for filename, payload, mime, expected_type in cases:
            with self.subTest(filename=filename):
                upload = self._make_upload(filename, payload, mime)
                validated = asyncio.run(validate_and_spool_upload(upload))
                try:
                    self.assertEqual(validated.size_bytes, len(payload))
                    self.assertEqual(validated.file_type, expected_type)
                    self.assertIs(validated.spool_file, upload.file)
                    self.assertEqual(validated.spool_file.read(), payload)
                finally:
                    validated.close()

    def test_filename_sanitization_and_content_disposition(self):
        self.assertEqual(sanitize_filename("../../etc/passwd.pdf"), "passwd.pdf")
        self.assertNotIn("/", sanitize_filename("a/b\\c\x00\r\n.pdf"))
        self.assertNotIn("..", sanitize_filename("..hidden..file.py"))
        self.assertLessEqual(len(sanitize_filename("a" * 300 + ".docx")), 100)
        # Long suffix >= 255 must still be capped to <= 255
        long_suffix_name = "a." + ("x" * 300)
        self.assertLessEqual(len(clean_display_filename(long_suffix_name)), 255)
        disp = build_content_disposition("Отчёт лаб 1.pdf")
        self.assertTrue(disp.startswith("attachment;"))
        self.assertIn("UTF-8''", disp)
        self.assertEqual(MAX_FILE_SIZE_BYTES, 25 * 1024 * 1024)
        self.assertEqual(storage.MAX_SIZE, 25 * 1024 * 1024)

    def test_s3_client_supabase_compat_headers_and_caching(self):
        port = _find_free_port()
        endpoint = f"http://127.0.0.1:{port}"
        env = {
            "S3_BUCKET": "compat-bucket",
            "S3_ENDPOINT_URL": endpoint,
            "AWS_ACCESS_KEY_ID": "key1",
            "AWS_SECRET_ACCESS_KEY": "secret1",
            "AWS_DEFAULT_REGION": "eu-central-1",
            "S3_ADDRESSING_STYLE": "path",
        }
        storage._cached_s3_client.cache_clear()
        with patch.dict(os.environ, env):
            client1, bucket1 = storage.configuration()
            client2, bucket2 = storage.configuration()
            self.assertEqual(bucket1, "compat-bucket")
            self.assertEqual(bucket2, "compat-bucket")
            self.assertIs(client1, client2)
            self.assertEqual(client1._client_config.request_checksum_calculation, "when_required")
            self.assertEqual(client1._client_config.response_checksum_validation, "when_required")
            self.assertEqual(client1._client_config.s3, {"addressing_style": "path"})

            # Inspect exact signed wire headers passed to http_session.send for PutObject
            captured_headers = {}

            def fake_send(prepared_request):
                for k, v in prepared_request.headers.items():
                    key = k.decode("utf-8") if isinstance(k, bytes) else str(k)
                    val = v.decode("utf-8") if isinstance(v, bytes) else str(v)
                    captured_headers[key.lower()] = val
                resp = MagicMock()
                resp.status_code = 200
                resp.headers = {}
                resp.content = b""
                return resp

            with patch.object(client1._endpoint.http_session, "send", side_effect=fake_send):
                client1.put_object(
                    Bucket="compat-bucket",
                    Key="submissions/test/file.pdf",
                    Body=b"%PDF-1.4\nhello",
                    ContentType="application/pdf",
                )

            self.assertIn("authorization", captured_headers)
            self.assertNotIn("aws-chunked", captured_headers.get("content-encoding", "").lower())
            self.assertNotEqual(
                captured_headers.get("x-amz-content-sha256", ""),
                "STREAMING-UNSIGNED-PAYLOAD-TRAILER",
            )

        # Changing env vars produces a distinct cached client
        with patch.dict(os.environ, {**env, "AWS_ACCESS_KEY_ID": "key2"}):
            client3, _ = storage.configuration()
            self.assertIsNot(client1, client3)


class AssignmentsCourse216Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.APIContractTests.setUpClass.__func__(cls)

    create_user = fixtures.APIContractTests.create_user
    token = fixtures.APIContractTests.token
    assert_error = fixtures.APIContractTests.assert_error

    def setUp(self):
        fixtures.APIContractTests.setUp(self)
        self.teacher = self.other
        self.teacher_headers = {"Authorization": "Bearer " + self.token(self.teacher["id"])}
        self.student = self.user
        self.student_headers = self.headers

    def cleanup_rows(self):
        for uid in self.user_ids:
            self.db.execute("DELETE FROM files WHERE uploader_id = %s", (uid,))
        fixtures.APIContractTests.cleanup_rows(self)

    def _create_course(self, owner=None, status="published", title="Базы данных"):
        owner = owner or self.teacher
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

    def _create_lesson(self, course_id, title="Урок 1", is_published=True):
        return self.db.execute(
            """INSERT INTO lessons (discipline_id, title, is_published, created_by)
               VALUES (%s, %s, %s, %s) RETURNING *""",
            (course_id, title, is_published, self.teacher["id"]),
        ).fetchone()

    def test_standalone_assignment_without_lesson_and_course_listing(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"])

        # Blank title -> 422
        self.assert_error(
            self.client.post(
                "/api/create_assignment",
                json={
                    "discipline_id": str(course["id"]),
                    "title": "   ",
                    "description_markdown": "ТЗ",
                },
                headers=self.teacher_headers,
            ),
            422,
        )

        # Student cannot create -> 403
        self.assert_error(
            self.client.post(
                "/api/create_assignment",
                json={
                    "discipline_id": str(course["id"]),
                    "title": "Самостоятельная работа",
                    "description_markdown": "Критерии",
                },
                headers=self.student_headers,
            ),
            403,
        )

        due = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
        created = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "  Лабораторная без урока  ",
                "description_markdown": "ТЗ и критерии оценивания",
                "due_date": due,
                "max_score": 100,
                "is_published": True,
            },
            headers=self.teacher_headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertEqual(body["discipline_id"], str(course["id"]))
        self.assertIsNone(body["lesson_id"])
        self.assertEqual(body["title"], "Лабораторная без урока")
        self.assertEqual(body["max_score"], 100)

        # Draft assignment should be visible to teacher, hidden from student
        draft = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "Черновик задания",
                "description_markdown": "Скрыто",
                "is_published": False,
            },
            headers=self.teacher_headers,
        )
        self.assertEqual(draft.status_code, 201, draft.text)

        # Teacher sees all course assignments including lesson_id=None
        t_list = self.client.get(
            "/api/get_assignments",
            params={"course_id": str(course["id"])},
            headers=self.teacher_headers,
        )
        self.assertEqual(t_list.status_code, 200, t_list.text)
        self.assertEqual({x["id"] for x in t_list.json()}, {body["id"], draft.json()["id"]})

        # Student sees only published assignment with submission_status='not_submitted', score=None
        s_list = self.client.get(
            "/api/get_assignments",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(s_list.status_code, 200, s_list.text)
        self.assertEqual(len(s_list.json()), 1)
        item = s_list.json()[0]
        self.assertEqual(item["id"], body["id"])
        self.assertIsNone(item["lesson_id"])
        self.assertEqual(item["submission_status"], "not_submitted")
        self.assertIsNone(item["score"])

        # Calendar and grades also include standalone assignment
        cal = self.client.get(
            "/api/get_calendar",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(cal.status_code, 200, cal.text)
        self.assertEqual([x["id"] for x in cal.json()["items"]], [body["id"]])

        grades = self.client.get(
            "/api/get_grades",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(grades.status_code, 200, grades.text)
        self.assertEqual([x["assignment_id"] for x in grades.json()], [body["id"]])

    def test_create_and_update_assignment_rejects_lesson_from_other_course(self):
        course_a = self._create_course(title="Курс A")
        course_b = self._create_course(title="Курс B")
        lesson_b = self._create_lesson(course_b["id"], title="Урок из B")

        r = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course_a["id"]),
                "lesson_id": str(lesson_b["id"]),
                "title": "Несогласованное задание",
                "description_markdown": "ТЗ",
            },
            headers=self.teacher_headers,
        )
        self.assert_error(r, 422)

        # Valid assignment in course A cannot be updated to point to lesson in course B
        ok = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course_a["id"]),
                "title": "Задание A",
                "description_markdown": "ТЗ",
            },
            headers=self.teacher_headers,
        )
        self.assertEqual(ok.status_code, 201, ok.text)
        bad_patch = self.client.patch(
            "/api/update_assignment",
            params={"assignment_id": ok.json()["id"]},
            json={"lesson_id": str(lesson_b["id"])},
            headers=self.teacher_headers,
        )
        self.assert_error(bad_patch, 422)

    def test_deleting_lesson_keeps_assignment_with_null_lesson_id_and_access_works(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"])
        lesson = self._create_lesson(course["id"], title="Временный урок")

        created = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "lesson_id": str(lesson["id"]),
                "title": "Задание при уроке",
                "description_markdown": "ТЗ",
            },
            headers=self.teacher_headers,
        )
        self.assertEqual(created.status_code, 201, created.text)
        aid = created.json()["id"]

        # Delete the lesson
        del_resp = self.client.delete(
            "/api/delete_material",
            params={"material_id": str(lesson["id"])},
            headers=self.teacher_headers,
        )
        self.assertEqual(del_resp.status_code, 200, del_resp.text)

        # Assignment still exists with lesson_id = NULL
        row = self.db.execute(
            "SELECT discipline_id, lesson_id FROM assignments WHERE id = %s", (aid,)
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["discipline_id"], course["id"])
        self.assertIsNone(row["lesson_id"])

        # assignment_access works when lesson_id IS NULL (get_assignment_data + submit_work)
        data_resp = self.client.get(
            "/api/get_assignment_data",
            params={"assignment_id": aid},
            headers=self.student_headers,
        )
        self.assertEqual(data_resp.status_code, 200, data_resp.text)
        self.assertIsNone(data_resp.json()["assignment"]["lesson_id"])

        sub_resp = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": aid,
                "submitted_by": str(self.student["id"]),
                "answer_text": "Решение после удаления урока",
            },
            headers=self.student_headers,
        )
        self.assertEqual(sub_resp.status_code, 201, sub_resp.text)

        # Outsider is still denied 403
        outsider = self.create_user()
        outsider_h = {"Authorization": "Bearer " + self.token(outsider["id"])}
        self.assert_error(
            self.client.get(
                "/api/get_assignment_data",
                params={"assignment_id": aid},
                headers=outsider_h,
            ),
            403,
        )

    def test_teacher_submissions_list_includes_not_submitted_no_duplicates_and_selective(self):
        course = self._create_course()
        s_submitted = self.create_user()
        s_graded = self.create_user()
        s_not_sub_a = self.create_user()
        s_not_sub_b = self.create_user()
        s_left = self.create_user()
        s_invited = self.create_user()
        co_teacher = self.create_user()

        for u, ln, fn in [
            (s_submitted, "Петров", "Иван"),
            (s_graded, "Сидоров", "Олег"),
            (s_not_sub_a, "Алексеев", "Борис"),
            (s_not_sub_b, "Яковлев", "Антон"),
            (s_left, "Вышедший", "Студент"),
            (s_invited, "Приглашённый", "Студент"),
        ]:
            self.db.execute(
                "UPDATE users SET last_name=%s, first_name=%s WHERE id=%s",
                (ln, fn, u["id"]),
            )

        m_sub = self._add_member(course["id"], s_submitted["id"], "student", "active")
        self._add_member(course["id"], s_graded["id"], "student", "active")
        m_not_a = self._add_member(course["id"], s_not_sub_a["id"], "student", "active")
        self._add_member(course["id"], s_not_sub_b["id"], "student", "active")
        self._add_member(course["id"], s_left["id"], "student", "left")
        self._add_member(course["id"], s_invited["id"], "student", "invited")
        self._add_member(course["id"], co_teacher["id"], "teacher", "active")

        aid = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "Лабораторная 1",
                "description_markdown": "Сдать PDF",
            },
            headers=self.teacher_headers,
        ).json()["id"]

        # s_submitted has 2 attempts -> only latest attempt must appear (no duplicate rows)
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'returned', 1)",
            (aid, s_submitted["id"]),
        )
        latest_sub = self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number) VALUES (%s, %s, 'submitted', 2) RETURNING id",
            (aid, s_submitted["id"]),
        ).fetchone()["id"]
        attached = self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type)
               VALUES (%s, %s, 'document', 's3://b/k', 'lab1.pdf', 1234, 'application/pdf') RETURNING id""",
            (s_submitted["id"], latest_sub),
        ).fetchone()["id"]

        # s_graded has 1 graded submission
        self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status, attempt_number, score, feedback, graded_at) VALUES (%s, %s, 'graded', 1, 90, 'Хорошо', now())",
            (aid, s_graded["id"]),
        )

        # Student and outsider get 403
        sub_h = {"Authorization": "Bearer " + self.token(s_submitted["id"])}
        self.assert_error(
            self.client.get(f"/api/assignments/{aid}/submissions", headers=sub_h), 403
        )
        left_h = {"Authorization": "Bearer " + self.token(s_left["id"])}
        self.assert_error(
            self.client.get(f"/api/assignments/{aid}/submissions", headers=left_h), 403
        )

        # Teacher gets all 4 active students (excludes left, invited, teachers)
        co_h = {"Authorization": "Bearer " + self.token(co_teacher["id"])}
        resp = self.client.get(f"/api/assignments/{aid}/submissions", headers=co_h)
        self.assertEqual(resp.status_code, 200, resp.text)
        rows = resp.json()
        self.assertEqual(len(rows), 4)

        # Deterministic ordering: submitted -> graded -> not_submitted (last_name ASC)
        self.assertEqual(
            [(r["user_id"], r["status"]) for r in rows],
            [
                (str(s_submitted["id"]), "submitted"),
                (str(s_graded["id"]), "graded"),
                (str(s_not_sub_a["id"]), "not_submitted"),
                (str(s_not_sub_b["id"]), "not_submitted"),
            ],
        )
        self.assertEqual(rows[0]["submission_id"], str(latest_sub))
        self.assertEqual(rows[0]["file"]["file_id"], str(attached))
        self.assertEqual(rows[0]["file"]["file_name"], "lab1.pdf")
        self.assertEqual(rows[0]["file"]["download_url"], f"/api/files/{attached}/download")
        self.assertEqual(rows[1]["score"], 90)
        self.assertIsNone(rows[2]["submission_id"])
        self.assertIsNone(rows[2]["file"])

        # Verify NO fake rows were created in submissions table
        total_subs = self.db.execute(
            "SELECT count(*) AS n FROM submissions WHERE assignment_id = %s", (aid,)
        ).fetchone()["n"]
        self.assertEqual(total_subs, 3)

        # Selective assignment returns only targeted students
        self.db.execute("UPDATE assignments SET target_type='selective' WHERE id=%s", (aid,))
        self.db.execute(
            "INSERT INTO assignment_targets (assignment_id, member_id) VALUES (%s, %s), (%s, %s)",
            (aid, m_sub, aid, m_not_a),
        )
        sel_resp = self.client.get(
            f"/api/assignments/{aid}/submissions", headers=self.teacher_headers
        )
        self.assertEqual(sel_resp.status_code, 200, sel_resp.text)
        self.assertEqual(
            [(r["user_id"], r["status"]) for r in sel_resp.json()],
            [
                (str(s_submitted["id"]), "submitted"),
                (str(s_not_sub_a["id"]), "not_submitted"),
            ],
        )

    def test_grading_rules_integer_score_and_not_submitted_conflict(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"])
        aid = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "Проверка оценок",
                "description_markdown": "ТЗ",
                "max_score": 100,
            },
            headers=self.teacher_headers,
        ).json()["id"]

        # Grading a not_submitted student via assignment_id + student_id -> 409 Conflict
        r_conflict = self.client.post(
            "/api/grade_submission",
            params={"assignment_id": aid, "student_id": str(self.student["id"])},
            json={"score": 80, "feedback": "Нельзя"},
            headers=self.teacher_headers,
        )
        self.assert_error(r_conflict, 409)

        # Grading nonexistent submission_id -> 404
        self.assert_error(
            self.client.post(
                "/api/grade_submission",
                params={"submission_id": str(uuid4())},
                json={"score": 80},
                headers=self.teacher_headers,
            ),
            404,
        )

        # Submit work
        sid = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": aid,
                "submitted_by": str(self.student["id"]),
                "answer_text": "Готово",
            },
            headers=self.student_headers,
        ).json()["id"]

        # Fractional / negative / >max_score / bool -> 422
        for bad_score in (87.5, 90.0, -1, 101, True, "50"):
            with self.subTest(bad_score=bad_score):
                self.assert_error(
                    self.client.post(
                        "/api/grade_submission",
                        params={"submission_id": sid},
                        json={"score": bad_score},
                        headers=self.teacher_headers,
                    ),
                    422,
                )

        # Valid integer score -> 200 and reflected in GET /api/get_assignments?course_id=...
        ok = self.client.post(
            "/api/grade_submission",
            params={"submission_id": sid},
            json={"score": 95, "feedback": "Отлично"},
            headers=self.teacher_headers,
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["score"], 95)

        student_list = self.client.get(
            "/api/get_assignments",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        ).json()
        self.assertEqual(student_list[0]["submission_status"], "graded")
        self.assertEqual(student_list[0]["score"], 95)

    def test_create_file_upload_allowlist_and_backend_download_headers(self):
        # Disallowed extensions (.exe, .svg) rejected with 415 on /create_file_upload
        for name, mime in [("run.exe", "application/octet-stream"), ("img.svg", "image/svg+xml")]:
            r = self.client.post(
                "/api/create_file_upload",
                json={
                    "file_name": name,
                    "file_type": "document",
                    "mime_type": mime,
                    "size_bytes": 100,
                },
                headers=self.student_headers,
            )
            self.assert_error(r, 415)

        # >25 MB rejected with 422
        r_big = self.client.post(
            "/api/create_file_upload",
            json={
                "file_name": "big.pdf",
                "file_type": "document",
                "mime_type": "application/pdf",
                "size_bytes": 25 * 1024 * 1024 + 1,
            },
            headers=self.student_headers,
        )
        self.assert_error(r_big, 422)

        # Backend download returns Content-Disposition: attachment + X-Content-Type-Options: nosniff
        fid = self.db.execute(
            """INSERT INTO files (uploader_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, 'document', 's3://bucket/key', 'Отчёт.pdf', 10, 'application/pdf',
                       '{"storage":"s3","bucket":"bucket","key":"key","upload_status":"ready"}'::jsonb)
               RETURNING id""",
            (self.student["id"],),
        ).fetchone()["id"]

        fake_body = MagicMock()
        fake_body.iter_chunks.return_value = iter([b"%PDF-1.4\n!"])
        with patch(
            "backend.api.routers.files.storage.get_object_stream",
            return_value=(fake_body, "application/pdf", 10),
        ):
            dl = self.client.get(
                f"/api/files/{fid}/download", headers=self.student_headers
            )
        self.assertEqual(dl.status_code, 200, dl.text)
        self.assertEqual(dl.content, b"%PDF-1.4\n!")
        self.assertTrue(dl.headers["content-disposition"].startswith("attachment;"))
        self.assertEqual(dl.headers["x-content-type-options"], "nosniff")
        fake_body.close.assert_called_once()

    def test_max_score_strict_int_bounds_and_single_file_policy(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"])

        # max_score=1000 (>999) and max_score=true (bool) -> 422
        for bad_max in (0, -5, 1000, True, "100"):
            with self.subTest(bad_max=bad_max):
                r = self.client.post(
                    "/api/create_assignment",
                    json={
                        "discipline_id": str(course["id"]),
                        "title": "Задание",
                        "description_markdown": "ТЗ",
                        "max_score": bad_max,
                    },
                    headers=self.teacher_headers,
                )
                self.assert_error(r, 422)

        aid = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "Задание 1 файл",
                "description_markdown": "ТЗ",
                "max_score": 100,
            },
            headers=self.teacher_headers,
        ).json()["id"]

        # Update with max_score=1000 or True -> 422
        for bad_max in (1000, True):
            self.assert_error(
                self.client.patch(
                    "/api/update_assignment",
                    params={"assignment_id": aid},
                    json={"max_score": bad_max},
                    headers=self.teacher_headers,
                ),
                422,
            )

        # >1 file_ids on submit_work -> 422
        self.assert_error(
            self.client.post(
                "/api/submit_work",
                json={
                    "assignment_id": aid,
                    "submitted_by": str(self.student["id"]),
                    "file_ids": [str(uuid4()), str(uuid4())],
                },
                headers=self.student_headers,
            ),
            422,
        )

        # Pending S3 file must not shadow ready file in teacher's submissions list
        sub_id = self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status) VALUES (%s, %s, 'returned') RETURNING id",
            (aid, self.student["id"]),
        ).fetchone()["id"]
        ready_fid = self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta, created_at)
               VALUES (%s, %s, 'document', 's3://b/ready', 'ready.pdf', 100, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"ready","upload_status":"ready"}'::jsonb, now() - interval '1 minute')
               RETURNING id""",
            (self.student["id"], sub_id),
        ).fetchone()["id"]
        self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta, created_at)
               VALUES (%s, %s, 'document', 's3://b/pending', 'pending.pdf', 100, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"pending","upload_status":"pending"}'::jsonb, now())""",
            (self.student["id"], sub_id),
        )
        t_rows = self.client.get(
            f"/api/assignments/{aid}/submissions", headers=self.teacher_headers
        ).json()
        self.assertEqual(t_rows[0]["file"]["file_id"], str(ready_fid))

        # Direct create_file_upload / upload_file with submission_id when submission already has a file -> 409
        self.assert_error(
            self.client.post(
                "/api/create_file_upload",
                json={
                    "file_name": "extra.pdf",
                    "file_type": "document",
                    "mime_type": "application/pdf",
                    "size_bytes": 100,
                    "submission_id": str(sub_id),
                },
                headers=self.student_headers,
            ),
            409,
        )
        self.assert_error(
            self.client.post(
                "/api/upload_file",
                json={
                    "file_name": "extra.pdf",
                    "file_type": "document",
                    "url": "https://example.com/extra.pdf",
                    "submission_id": str(sub_id),
                },
                headers=self.student_headers,
            ),
            409,
        )

    def test_legacy_max_score_above_999_reads_and_grading_bounds(self):
        course = self._create_course()
        self._add_member(course["id"], self.student["id"])

        # Ordinary assignment (max_score=100) via API
        normal_resp = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "Обычное задание",
                "description_markdown": "ТЗ",
                "max_score": 100,
            },
            headers=self.teacher_headers,
        )
        self.assertEqual(normal_resp.status_code, 201, normal_resp.text)

        # Legacy assignment inserted directly into DB with max_score=1000
        legacy = self.db.execute(
            """INSERT INTO assignments (discipline_id, title, description_markdown, max_score, is_published, created_by)
               VALUES (%s, 'Старое задание 1000', 'ТЗ старое', 1000, TRUE, %s)
               RETURNING *""",
            (course["id"], self.teacher["id"]),
        ).fetchone()
        legacy_id = str(legacy["id"])

        # Creating a new assignment with max_score=1000 still fails with 422
        self.assert_error(
            self.client.post(
                "/api/create_assignment",
                json={
                    "discipline_id": str(course["id"]),
                    "title": "Новое задание 1000",
                    "description_markdown": "ТЗ",
                    "max_score": 1000,
                },
                headers=self.teacher_headers,
            ),
            422,
        )

        # GET /api/get_assignments returns 200 OK with max_score == 1000 for both teacher and student
        for hdrs in (self.teacher_headers, self.student_headers):
            r_list = self.client.get(
                "/api/get_assignments",
                params={"course_id": str(course["id"])},
                headers=hdrs,
            )
            self.assertEqual(r_list.status_code, 200, r_list.text)
            by_id = {x["id"]: x for x in r_list.json()}
            self.assertEqual(by_id[normal_resp.json()["id"]]["max_score"], 100)
            self.assertEqual(by_id[legacy_id]["max_score"], 1000)

        # GET /api/get_assignment_data returns 200 OK with max_score == 1000
        r_data = self.client.get(
            "/api/get_assignment_data",
            params={"assignment_id": legacy_id},
            headers=self.student_headers,
        )
        self.assertEqual(r_data.status_code, 200, r_data.text)
        self.assertEqual(r_data.json()["assignment"]["max_score"], 1000)

        # PATCH /api/update_assignment (without changing max_score) also succeeds on legacy assignment
        r_patch = self.client.patch(
            "/api/update_assignment",
            params={"assignment_id": legacy_id},
            json={"title": "Старое задание 1000 (обн.)"},
            headers=self.teacher_headers,
        )
        self.assertEqual(r_patch.status_code, 200, r_patch.text)
        self.assertEqual(r_patch.json()["max_score"], 1000)

        # Student submits; grading with >999 returns 422 (no numeric(5,2) 500 overflow), <=999 returns 200
        sid = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": legacy_id,
                "submitted_by": str(self.student["id"]),
                "answer_text": "Решение старого задания",
            },
            headers=self.student_headers,
        ).json()["id"]

        for bad_score in (1000, 1001):
            self.assert_error(
                self.client.post(
                    "/api/grade_submission",
                    params={"submission_id": sid},
                    json={"score": bad_score},
                    headers=self.teacher_headers,
                ),
                422,
            )

        r_grade = self.client.post(
            "/api/grade_submission",
            params={"submission_id": sid},
            json={"score": 999, "feedback": "Максимум numeric(5,2)"},
            headers=self.teacher_headers,
        )
        self.assertEqual(r_grade.status_code, 200, r_grade.text)
        self.assertEqual(r_grade.json()["score"], 999)

        r_grades = self.client.get(
            "/api/get_grades",
            params={"course_id": str(course["id"])},
            headers=self.student_headers,
        )
        self.assertEqual(r_grades.status_code, 200, r_grades.text)
        by_aid = {x["assignment_id"]: x for x in r_grades.json()}
        self.assertEqual(by_aid[legacy_id]["max_score"], 1000)
        self.assertEqual(by_aid[legacy_id]["score"], 999)

    def test_download_file_idor_and_access_matrix(self):
        course = self._create_course()
        foreign_course = self._create_course(title="Чужой курс")
        other_student = self.create_user()
        left_student = self.create_user()
        foreign_teacher = self.create_user()

        self._add_member(course["id"], self.student["id"], "student", "active")
        self._add_member(course["id"], other_student["id"], "student", "active")
        self._add_member(course["id"], left_student["id"], "student", "left")
        self._add_member(foreign_course["id"], foreign_teacher["id"], "teacher", "active")

        aid = self.client.post(
            "/api/create_assignment",
            json={
                "discipline_id": str(course["id"]),
                "title": "IDOR тест",
                "description_markdown": "ТЗ",
            },
            headers=self.teacher_headers,
        ).json()["id"]
        sub_id = self.db.execute(
            "INSERT INTO submissions (assignment_id, submitted_by, status) VALUES (%s, %s, 'submitted') RETURNING id",
            (aid, self.student["id"]),
        ).fetchone()["id"]
        ready_fid = self.db.execute(
            """INSERT INTO files (uploader_id, submission_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, %s, 'document', 's3://b/k', 'secret.pdf', 10, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"k","upload_status":"ready"}'::jsonb)
               RETURNING id""",
            (self.student["id"], sub_id),
        ).fetchone()["id"]
        pending_fid = self.db.execute(
            """INSERT INTO files (uploader_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, 'document', 's3://b/p', 'p.pdf', 10, 'application/pdf',
                       '{"storage":"s3","bucket":"b","key":"p","upload_status":"pending"}'::jsonb)
               RETURNING id""",
            (self.student["id"],),
        ).fetchone()["id"]

        # 401 unauthenticated
        self.assert_error(self.client.get(f"/api/files/{ready_fid}/download"), 401)
        # 404 nonexistent
        self.assert_error(
            self.client.get(f"/api/files/{uuid4()}/download", headers=self.student_headers),
            404,
        )
        # 409 pending
        self.assert_error(
            self.client.get(f"/api/files/{pending_fid}/download", headers=self.student_headers),
            409,
        )
        # 403 other student same course, foreign teacher, left student
        for u in (other_student, foreign_teacher, left_student):
            h = {"Authorization": "Bearer " + self.token(u["id"])}
            self.assert_error(
                self.client.get(f"/api/files/{ready_fid}/download", headers=h), 403
            )

        # Course teacher CAN download student's submission file
        fake_body = MagicMock()
        fake_body.iter_chunks.return_value = iter([b"%PDF-1.4\nok"])
        with patch(
            "backend.api.routers.files.storage.get_object_stream",
            return_value=(fake_body, "application/pdf", 11),
        ):
            ok = self.client.get(
                f"/api/files/{ready_fid}/download", headers=self.teacher_headers
            )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.headers["x-content-type-options"], "nosniff")

    def test_complete_file_upload_rejects_spoofed_pdf_and_deletes_s3_object(self):
        from moto.server import ThreadedMotoServer

        port = _find_free_port()
        endpoint = f"http://127.0.0.1:{port}"
        bucket = "pocket-lms-magic-216"
        server = ThreadedMotoServer(ip_address="127.0.0.1", port=port)
        server.start()
        self.addCleanup(server.stop)

        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="us-east-1",
            aws_access_key_id="k",
            aws_secret_access_key="s",
        )
        s3.create_bucket(Bucket=bucket)

        env = {
            "S3_BUCKET": bucket,
            "S3_ENDPOINT_URL": endpoint,
            "AWS_ACCESS_KEY_ID": "k",
            "AWS_SECRET_ACCESS_KEY": "s",
            "AWS_DEFAULT_REGION": "us-east-1",
        }
        storage._cached_s3_client.cache_clear()
        with patch.dict(os.environ, env):
            spoofed_payload = b"MZ\x90\x00fake-exe-as-pdf"
            key = f"uploads/{self.student['id']}/{uuid4().hex}_evil.pdf"
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=spoofed_payload,
                ContentType="application/pdf",
            )
            fid = self.db.execute(
                """INSERT INTO files (uploader_id, file_type, url, file_name, size_bytes, mime_type, meta)
                   VALUES (%s, 'document', %s, 'evil.pdf', %s, 'application/pdf', %s::jsonb)
                   RETURNING id""",
                (
                    self.student["id"],
                    f"s3://{bucket}/{key}",
                    len(spoofed_payload),
                    f'{{"storage":"s3","bucket":"{bucket}","key":"{key}","upload_status":"pending"}}',
                ),
            ).fetchone()["id"]

            r = self.client.post(
                "/api/complete_file_upload",
                params={"file_id": str(fid)},
                headers=self.student_headers,
            )
            self.assert_error(r, 415)

            # Spoofed object must be deleted from S3 and DB row remains pending
            with self.assertRaises(ClientError) as ctx:
                s3.head_object(Bucket=bucket, Key=key)
            self.assertEqual(str(ctx.exception.response.get("Error", {}).get("Code")), "404")
            row = self.db.execute("SELECT meta FROM files WHERE id = %s", (fid,)).fetchone()
            self.assertEqual(row["meta"]["upload_status"], "pending")

    def test_delete_file_does_not_delete_s3_object_on_db_rollback(self):
        fid = self.db.execute(
            """INSERT INTO files (uploader_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, 'document', 's3://bucket/keep-me', 'keep.pdf', 10, 'application/pdf',
                       '{"storage":"s3","bucket":"bucket","key":"keep-me","upload_status":"ready"}'::jsonb)
               RETURNING id""",
            (self.student["id"],),
        ).fetchone()["id"]

        with patch(
            "backend.db.methods.commit_transaction",
            side_effect=RuntimeError("Simulated DB commit failure"),
        ), patch("backend.s3.storage.delete_object_best_effort") as mock_s3_del:
            with self.assertRaises(RuntimeError):
                self.client.delete(
                    "/api/delete_file",
                    params={"file_id": str(fid)},
                    headers=self.student_headers,
                )
            mock_s3_del.assert_not_called()

        # DB row still exists because commit failed and rolled back
        still_there = self.db.execute("SELECT id FROM files WHERE id = %s", (fid,)).fetchone()
        self.assertIsNotNone(still_there)


if __name__ == "__main__":
    unittest.main()
