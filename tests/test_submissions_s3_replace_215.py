"""Tests for Task #215: free S3 file replacement before grading with atomic PostgreSQL
transactions, orphan cleanup, post-COMMIT old-key deletion, and race protection.
"""

from __future__ import annotations

import asyncio
import io
import os
import socket
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4
import zipfile

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import boto3
from botocore.exceptions import ClientError
import psycopg

import test_api as fixtures
from backend.api.main import MAX_MULTIPART_BODY_BYTES, MultipartSizeLimitMiddleware, app
from backend.s3 import storage


def _make_valid_docx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document>Second version docx payload</w:document>")
    return buf.getvalue()


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class SubmissionsS3Replace215Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.APIContractTests.setUpClass.__func__(cls)
        from moto.server import ThreadedMotoServer

        cls.port = _find_free_port()
        cls.endpoint_url = f"http://127.0.0.1:{cls.port}"
        cls.bucket = "pocket-lms-test-215"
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

        self.teacher = self.other
        self.student = self.user
        self.teacher_headers = {"Authorization": "Bearer " + self.token(self.teacher["id"])}
        self.student_headers = self.headers

    def cleanup_rows(self):
        for uid in self.user_ids:
            self.db.execute("DELETE FROM files WHERE uploader_id = %s", (uid,))
        fixtures.APIContractTests.cleanup_rows(self)

    def _setup_assignment(self, *, course_status="published", is_published=True, target_type="all", due_date=None):
        course = self.db.execute(
            """INSERT INTO disciplines (author_id, title, status, invite_code)
               VALUES (%s, 'Курс S3', %s, %s) RETURNING *""",
            (self.teacher["id"], course_status, uuid4().hex[:16]),
        ).fetchone()
        self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status)
               VALUES (%s, %s, 'owner', 'active') ON CONFLICT DO NOTHING""",
            (course["id"], self.teacher["id"]),
        )
        member = self.db.execute(
            """INSERT INTO discipline_members (discipline_id, user_id, role, status)
               VALUES (%s, %s, 'student', 'active') RETURNING id""",
            (course["id"], self.student["id"]),
        ).fetchone()["id"]
        assignment = self.db.execute(
            """INSERT INTO assignments (
                   discipline_id, lesson_id, title, description_markdown,
                   target_type, due_date, is_published
               )
               VALUES (%s, NULL, 'Лабораторная S3', 'Загрузите файл', %s, %s, %s)
               RETURNING *""",
            (course["id"], target_type, due_date, is_published),
        ).fetchone()
        return course, member, assignment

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

    def _list_bucket_keys(self, prefix: str) -> list[str]:
        resp = self.s3_client.list_objects_v2(Bucket=self.bucket, Prefix=prefix)
        return [item["Key"] for item in resp.get("Contents", [])]

    def test_initial_upload_and_multiple_replacements_cleanup_old_s3_keys(self):
        due_future = datetime.now(timezone.utc) + timedelta(days=2)
        _, _, assignment = self._setup_assignment(due_date=due_future)
        aid = assignment["id"]

        # 1. First upload (.pdf) -> 201 Created
        pdf_bytes = b"%PDF-1.7\nFirst version of solution"
        r1 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("Lab 1.pdf", pdf_bytes, "application/pdf")},
            data={"answer_text": "Первая попытка"},
            headers=self.student_headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        body1 = r1.json()
        sub_id = body1["submission"]["id"]
        self.assertEqual(body1["submission"]["status"], "submitted")
        self.assertFalse(body1["submission"]["is_late"])
        self.assertEqual(len(body1["files"]), 1)
        key1 = body1["files"][0]["meta"]["s3_key"]
        self.assertTrue(key1.startswith(f"submissions/{sub_id}/"))
        self.assertTrue(self._s3_exists(key1))
        self.assertEqual(self._s3_get(key1), pdf_bytes)

        # 2. Second upload while submitted (.docx) -> 200 OK, old key deleted
        docx_bytes = _make_valid_docx()
        r2 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={
                "file": (
                    "solution_v2.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            headers=self.student_headers,
        )
        self.assertEqual(r2.status_code, 200, r2.text)
        body2 = r2.json()
        self.assertEqual(body2["submission"]["id"], sub_id)
        key2 = body2["files"][0]["meta"]["s3_key"]
        self.assertNotEqual(key1, key2)
        self.assertFalse(self._s3_exists(key1))
        self.assertTrue(self._s3_exists(key2))
        self.assertEqual(self._s3_get(key2), docx_bytes)

        # 3. Third upload while submitted (.py) -> 200 OK, still strictly 1 DB file row
        py_bytes = b"def solve():\n    return 42\n"
        r3 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("main.py", py_bytes, "text/plain")},
            headers=self.student_headers,
        )
        self.assertEqual(r3.status_code, 200, r3.text)
        body3 = r3.json()
        key3 = body3["files"][0]["meta"]["s3_key"]
        self.assertFalse(self._s3_exists(key2))
        self.assertTrue(self._s3_exists(key3))
        self.assertEqual(self._s3_get(key3), py_bytes)

        # Verify DB has strictly 1 file row and 1 submission row
        db_files = self.db.execute(
            "SELECT * FROM files WHERE submission_id = %s", (sub_id,)
        ).fetchall()
        self.assertEqual(len(db_files), 1)
        self.assertEqual(db_files[0]["meta"]["s3_key"], key3)
        self.assertEqual(
            self._list_bucket_keys(f"submissions/{sub_id}/"), [key3]
        )

    def test_db_failure_cleans_up_new_orphan_and_preserves_old_file(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        pdf_v1 = b"%PDF-1.4\nStable version 1"
        r1 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("v1.pdf", pdf_v1, "application/pdf")},
            headers=self.student_headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        sub_id = r1.json()["submission"]["id"]
        old_key = r1.json()["files"][0]["meta"]["s3_key"]
        old_file_id = r1.json()["files"][0]["id"]

        # Simulate DB failure during atomic replacement
        with patch(
            "backend.db.methods.replace_submission_file_atomic",
            side_effect=RuntimeError("Simulated PostgreSQL crash"),
        ):
            r_fail = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("v2.pdf", b"%PDF-1.4\nVersion 2 fails DB", "application/pdf")},
                headers=self.student_headers,
            )
        self.assertEqual(r_fail.status_code, 500)

        # Orphan new object MUST be deleted, old object and old DB row MUST remain intact
        self.assertEqual(self._list_bucket_keys(f"submissions/{sub_id}/"), [old_key])
        self.assertEqual(self._s3_get(old_key), pdf_v1)
        db_files = self.db.execute(
            "SELECT id, meta FROM files WHERE submission_id = %s", (sub_id,)
        ).fetchall()
        self.assertEqual(len(db_files), 1)
        self.assertEqual(str(db_files[0]["id"]), old_file_id)

    def test_post_commit_old_s3_delete_failure_still_succeeds_and_logs_warning(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        r1 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("v1.pdf", b"%PDF-1.4\nOld content", "application/pdf")},
            headers=self.student_headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        sub_id = r1.json()["submission"]["id"]
        old_key = r1.json()["files"][0]["meta"]["s3_key"]

        with patch(
            "backend.s3.storage.delete_file_from_s3",
            side_effect=RuntimeError("S3 delete transient outage"),
        ), self.assertLogs("backend.s3.storage", level="WARNING") as logs:
            r2 = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("v2.pdf", b"%PDF-1.4\nNew committed content", "application/pdf")},
                headers=self.student_headers,
            )

        self.assertEqual(r2.status_code, 200, r2.text)
        new_key = r2.json()["files"][0]["meta"]["s3_key"]
        self.assertNotEqual(new_key, old_key)
        self.assertTrue(self._s3_exists(new_key))
        # DB has committed the new file
        db_files = self.db.execute(
            "SELECT meta FROM files WHERE submission_id = %s", (sub_id,)
        ).fetchall()
        self.assertEqual(len(db_files), 1)
        self.assertEqual(db_files[0]["meta"]["s3_key"], new_key)
        # Warning log contains the old S3 key for later garbage collection
        self.assertTrue(any(old_key in msg for msg in logs.output))

    def test_replace_blocked_after_grading_and_during_grading_race(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        r1 = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("v1.pdf", b"%PDF-1.4\nOriginal", "application/pdf")},
            headers=self.student_headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        sub_id = r1.json()["submission"]["id"]
        old_key = r1.json()["files"][0]["meta"]["s3_key"]

        # Case A: Race condition — teacher grades DURING S3 upload before DB lock
        real_upload = storage.upload_fileobj

        def upload_then_grade(key, file_obj, content_type):
            bucket = real_upload(key, file_obj, content_type)
            self.db.execute(
                "UPDATE submissions SET status='graded', score=85, graded_at=now() WHERE id=%s",
                (sub_id,),
            )
            return bucket

        with patch("backend.api.routers.submissions.storage.upload_fileobj", side_effect=upload_then_grade):
            r_race = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("race.pdf", b"%PDF-1.4\nRace upload", "application/pdf")},
                headers=self.student_headers,
            )
        self.assert_error(r_race, 409)
        # Orphan race upload MUST be deleted from S3; old object untouched
        self.assertEqual(self._list_bucket_keys(f"submissions/{sub_id}/"), [old_key])

        # Case B: Already graded -> blocked immediately in pre-check WITHOUT touching S3
        with patch("backend.api.routers.submissions.storage.upload_fileobj") as mock_upload:
            r_graded = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("after.pdf", b"%PDF-1.4\nAfter grade", "application/pdf")},
                headers=self.student_headers,
            )
        self.assert_error(r_graded, 409)
        mock_upload.assert_not_called()

        # Case C: Non-graded status but score IS NOT NULL -> also blocked 409
        self.db.execute(
            "UPDATE submissions SET status='submitted', score=70 WHERE id=%s", (sub_id,)
        )
        with patch("backend.api.routers.submissions.storage.upload_fileobj") as mock_upload:
            r_score = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("score.pdf", b"%PDF-1.4\nScore present", "application/pdf")},
                headers=self.student_headers,
            )
        self.assert_error(r_score, 409)
        mock_upload.assert_not_called()
        self.assertEqual(self._list_bucket_keys(f"submissions/{sub_id}/"), [old_key])

    def test_upload_validation_and_access_checks_on_submit_endpoint(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        # 0 bytes -> 400
        self.assert_error(
            self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("empty.pdf", b"", "application/pdf")},
                headers=self.student_headers,
            ),
            400,
        )
        # Disallowed extension (.exe, .svg) and spoofed .pdf -> 415
        for fname, content, mime in [
            ("evil.exe", b"MZ\x90\x00", "application/octet-stream"),
            ("xss.svg", b"<svg/>", "image/svg+xml"),
            ("fake.pdf", b"MZ\x90\x00not-pdf", "application/pdf"),
        ]:
            with self.subTest(fname=fname):
                self.assert_error(
                    self.client.post(
                        f"/api/assignments/{aid}/submit",
                        files={"file": (fname, content, mime)},
                        headers=self.student_headers,
                    ),
                    415,
                )

        # Teacher cannot submit work -> 403
        self.assert_error(
            self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("ok.pdf", b"%PDF-1.4\nok", "application/pdf")},
                headers=self.teacher_headers,
            ),
            403,
        )

        # Valid .zip after deadline marks is_late = True
        past_due = datetime.now(timezone.utc) - timedelta(hours=2)
        self.db.execute("UPDATE assignments SET due_date=%s WHERE id=%s", (past_due, aid))
        r_late = self.client.post(
            f"/api/assignments/{aid}/submit",
            files={"file": ("work.zip", b"PK\x03\x04zipdata", "application/zip")},
            headers=self.student_headers,
        )
        self.assertEqual(r_late.status_code, 201, r_late.text)
        self.assertTrue(r_late.json()["submission"]["is_late"])

        # Excluded student (status='left') -> 403
        self.db.execute(
            "UPDATE discipline_members SET status='left' WHERE user_id=%s",
            (self.student["id"],),
        )
        self.assert_error(
            self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("left.pdf", b"%PDF-1.4\nleft", "application/pdf")},
                headers=self.student_headers,
            ),
            403,
        )

    def test_no_db_transaction_open_during_s3_upload_and_resubmit_replaces_s3_file(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        # Verify FastAPI holds ZERO open PostgreSQL connections (not even idle) during S3 upload
        real_upload = storage.upload_fileobj
        observed_other_conns = []

        def check_no_open_conn_then_upload(key, file_obj, content_type):
            row = self.db.execute(
                """SELECT count(*) AS n
                   FROM pg_stat_activity
                   WHERE datname = current_database()
                     AND pid <> pg_backend_pid()"""
            ).fetchone()
            observed_other_conns.append(row["n"])
            return real_upload(key, file_obj, content_type)

        with patch(
            "backend.api.routers.submissions.storage.upload_fileobj",
            side_effect=check_no_open_conn_then_upload,
        ):
            r1 = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("first.pdf", b"%PDF-1.4\nfirst", "application/pdf")},
                headers=self.student_headers,
            )
        self.assertEqual(r1.status_code, 201, r1.text)
        self.assertEqual(observed_other_conns, [0])
        sub_id = r1.json()["submission"]["id"]
        old_key = r1.json()["files"][0]["meta"]["s3_key"]

        # Replace via /api/resubmit_work with a new ready S3 file_id -> old S3 key deleted after commit
        new_key = f"uploads/{self.student['id']}/{uuid4().hex}_second.pdf"
        self.s3_client.put_object(
            Bucket=self.bucket,
            Key=new_key,
            Body=b"%PDF-1.4\nsecond",
            ContentType="application/pdf",
        )
        new_file_id = self.db.execute(
            """INSERT INTO files (uploader_id, file_type, url, file_name, size_bytes, mime_type, meta)
               VALUES (%s, 'document', %s, 'second.pdf', 15, 'application/pdf', %s::jsonb)
               RETURNING id""",
            (
                self.student["id"],
                f"s3://{self.bucket}/{new_key}",
                f'{{"storage":"s3","bucket":"{self.bucket}","key":"{new_key}","upload_status":"ready"}}',
            ),
        ).fetchone()["id"]

        resub = self.client.post(
            "/api/resubmit_work",
            params={"submission_id": sub_id},
            json={"answer_text": "Заменённый файл", "file_ids": [str(new_file_id)]},
            headers=self.student_headers,
        )
        self.assertEqual(resub.status_code, 200, resub.text)
        self.assertFalse(self._s3_exists(old_key))
        self.assertTrue(self._s3_exists(new_key))
        db_files = self.db.execute(
            "SELECT id FROM files WHERE submission_id = %s", (sub_id,)
        ).fetchall()
        self.assertEqual([f["id"] for f in db_files], [new_file_id])

    def test_unique_violation_returns_409_and_cleans_up_orphan_s3_object(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        uploaded_keys = []
        real_upload = storage.upload_fileobj

        def record_upload(key, file_obj, content_type):
            uploaded_keys.append(key)
            return real_upload(key, file_obj, content_type)

        with patch(
            "backend.api.routers.submissions.storage.upload_fileobj",
            side_effect=record_upload,
        ), patch(
            "backend.db.methods.replace_submission_file_atomic",
            side_effect=psycopg.errors.UniqueViolation("duplicate key uq_submissions_user_attempt"),
        ):
            r = self.client.post(
                f"/api/assignments/{aid}/submit",
                files={"file": ("race_first.pdf", b"%PDF-1.4\nfirst", "application/pdf")},
                headers=self.student_headers,
            )

        self.assert_error(r, 409)
        self.assertEqual(len(uploaded_keys), 1)
        self.assertFalse(self._s3_exists(uploaded_keys[0]))

    def test_cancelled_error_cleans_up_orphan_s3_object(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        uploaded_keys = []
        real_upload = storage.upload_fileobj

        def record_upload(key, file_obj, content_type):
            uploaded_keys.append(key)
            return real_upload(key, file_obj, content_type)

        with patch(
            "backend.api.routers.submissions.storage.upload_fileobj",
            side_effect=record_upload,
        ), patch(
            "backend.db.methods.replace_submission_file_atomic",
            side_effect=asyncio.CancelledError(),
        ):
            # Starlette BaseHTTPMiddleware translates inner task cancellation to RuntimeError("No response returned.").
            with self.assertRaises((asyncio.CancelledError, RuntimeError)):
                self.client.post(
                    f"/api/assignments/{aid}/submit",
                    files={"file": ("cancel.pdf", b"%PDF-1.4\ncancel", "application/pdf")},
                    headers=self.student_headers,
                )

        self.assertEqual(len(uploaded_keys), 1)
        self.assertFalse(self._s3_exists(uploaded_keys[0]))

    def test_asgi_middleware_rejects_oversized_multipart_before_form_parsing(self):
        aid = uuid4()

        # 1. With Content-Length exceeding 26 MB -> immediate 413 before handler/form parsing
        with patch(
            "backend.api.routers.submissions.upload_submission_file"
        ) as mock_handler:
            r = self.client.post(
                f"/api/assignments/{aid}/submit",
                content=b"small-body-but-huge-header",
                headers={
                    **self.student_headers,
                    "Content-Type": "multipart/form-data; boundary=abc",
                    "Content-Length": str(MAX_MULTIPART_BODY_BYTES + 1),
                },
            )
        self.assert_error(r, 413)
        mock_handler.assert_not_called()

        # 2. Without Content-Length (chunked stream) -> ASGI receive wrapper aborts with 413 before parsing completes
        downstream_completed = False

        async def fake_downstream(scope, receive, send):
            nonlocal downstream_completed
            while True:
                msg = await receive()
                if not msg.get("more_body", False):
                    break
            downstream_completed = True

        mw = MultipartSizeLimitMiddleware(fake_downstream, max_body_bytes=1024)
        sent_messages = []
        chunks = [
            {"type": "http.request", "body": b"A" * 600, "more_body": True},
            {"type": "http.request", "body": b"B" * 600, "more_body": True},
            {"type": "http.request", "body": b"C" * 600, "more_body": False},
        ]
        chunk_iter = iter(chunks)

        async def fake_receive():
            return next(chunk_iter)

        async def fake_send(msg):
            sent_messages.append(msg)

        scope = {
            "type": "http",
            "method": "POST",
            "path": f"/api/assignments/{aid}/submit",
            "headers": [(b"content-type", b"multipart/form-data; boundary=xyz")],
        }
        asyncio.run(mw(scope, fake_receive, fake_send))
        self.assertFalse(downstream_completed)
        self.assertEqual(sent_messages[0]["status"], 413)
        self.assertIn(b"25", sent_messages[1]["body"])

        # 3. Real FastAPI app stack with chunked stream (no Content-Length) > 26 MB -> 413 (not 400!)
        def chunked_gen():
            yield (
                b"--bound\r\n"
                b'Content-Disposition: form-data; name="file"; filename="big.pdf"\r\n'
                b"Content-Type: application/pdf\r\n\r\n%PDF-1.4\n"
            )
            for _ in range(27):
                yield b"A" * (1024 * 1024)
            yield b"\r\n--bound--\r\n"

        r_chunked = self.client.post(
            f"/api/assignments/{aid}/submit",
            content=chunked_gen(),
            headers={
                **self.student_headers,
                "Content-Type": "multipart/form-data; boundary=bound",
            },
        )
        self.assert_error(r_chunked, 413)

    def test_submit_work_blocks_graded_and_duplicate_active_attempts(self):
        _, _, assignment = self._setup_assignment()
        aid = assignment["id"]

        # First submit_work succeeds
        r1 = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": str(aid),
                "submitted_by": str(self.student["id"]),
                "answer_text": "Первая сдача",
            },
            headers=self.student_headers,
        )
        self.assertEqual(r1.status_code, 201, r1.text)
        sub_id = r1.json()["id"]

        # Second submit_work while active ungraded submission exists -> 409 (no attempt_number=2)
        r_dup = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": str(aid),
                "submitted_by": str(self.student["id"]),
                "answer_text": "Попытка дубля",
            },
            headers=self.student_headers,
        )
        self.assert_error(r_dup, 409)
        count = self.db.execute(
            "SELECT count(*) AS n FROM submissions WHERE assignment_id = %s", (aid,)
        ).fetchone()["n"]
        self.assertEqual(count, 1)

        # Grade submission -> submit_work strictly returns 409 (cannot bypass via attempt_number+1)
        self.db.execute(
            "UPDATE submissions SET status='graded', score=95, graded_at=now() WHERE id=%s",
            (sub_id,),
        )
        r_graded = self.client.post(
            "/api/submit_work",
            json={
                "assignment_id": str(aid),
                "submitted_by": str(self.student["id"]),
                "answer_text": "Обход оценки",
            },
            headers=self.student_headers,
        )
        self.assert_error(r_graded, 409)

        # Verify partial unique index uq_submissions_team_attempt exists in DB
        idx = self.db.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename='submissions' AND indexname='uq_submissions_team_attempt'"
        ).fetchone()
        self.assertIsNotNone(idx)


if __name__ == "__main__":
    unittest.main()
