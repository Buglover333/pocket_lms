"""Private per-student conversations, independent of file and grade."""
import unittest
from uuid import uuid4

import test_api as fixtures


class AssignmentCommentsTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.APIContractTests.setUpClass.__func__)
    setUp = fixtures.APIContractTests.setUp
    token = fixtures.APIContractTests.token
    cleanup_rows = fixtures.APIContractTests.cleanup_rows
    create_user = fixtures.APIContractTests.create_user

    def test_private_messages_before_submission_and_after_grade(self):
        uid = self.other["id"]
        second = self.create_user()["id"]
        course = self.db.execute(
            """INSERT INTO disciplines(author_id,title,invite_code,status)
               VALUES (%s,'SQL',%s,'published') RETURNING id""",
            (self.user["id"], uuid4().hex),
        ).fetchone()["id"]
        for student in (uid, second):
            self.db.execute(
                "INSERT INTO discipline_members(discipline_id,user_id) VALUES (%s,%s)",
                (course, student),
            )
        task = self.db.execute(
            """INSERT INTO assignments(discipline_id,title,description_markdown)
               VALUES (%s,'SQL','JOIN') RETURNING id""", (course,)
        ).fetchone()["id"]
        url = f"/api/assignments/{task}/students/{uid}/comments"
        student = {"Authorization": "Bearer " + self.token(uid)}
        peer = {"Authorization": "Bearer " + self.token(second)}
        question = {"body": " Вопрос ", "request_id": str(uuid4())}
        for method in ("get", "post"):
            res = self.client.request(method, url, headers=peer, json=question)
            self.assertEqual(res.status_code, 403, res.text)
        for body in ("  ", "x" * 4001):
            res = self.client.post(url, headers=student, json={**question, "body": body})
            self.assertEqual(res.status_code, 422)
        for _ in range(2):
            res = self.client.post(url, headers=student, json=question)
            self.assertEqual(res.status_code, 201, res.text)
        messages = self.client.get(url, headers=self.headers).json()
        self.assertEqual([m["body"] for m in messages], ["Вопрос"])
        self.assertEqual(messages[0]["author_id"], str(uid))
        self.assertEqual(self.db.execute(
            "SELECT count(*) AS n FROM submissions WHERE assignment_id=%s", (task,)
        ).fetchone()["n"], 0)
        self.db.execute(
            """INSERT INTO submissions(assignment_id, submitted_by, status, score, grader_id, graded_at)
               VALUES (%s,%s,'graded',90,%s,now())""", (task, uid, self.user["id"])
        )
        reply = {"body": "Ответ", "request_id": str(uuid4())}
        res = self.client.post(url, headers=self.headers, json=reply)
        self.assertEqual(res.status_code, 201, res.text)
        history = self.client.get(url, headers=student).json()
        self.assertEqual([m["body"] for m in history], ["Вопрос", "Ответ"])
        self.assertEqual(self.client.get(
            url, params={"before": history[-1]["id"]}, headers=student
        ).json(), messages)
        self.assertEqual(self.client.get(url.replace(str(uid), str(second)), headers=peer).json(), [])
        self.db.execute("UPDATE assignments SET target_type='selective' WHERE id=%s", (task,))
        self.assertEqual(self.client.get(url, headers=student).status_code, 403)
        self.assertEqual(self.client.get(url, headers=self.headers).status_code, 403)
