"""Unit tests for the database-free GET /api/health endpoint."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.main import app


class HealthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_health_returns_ok_without_database_or_auth(self):
        with patch.dict(os.environ, DATABASE_URL=""):
            res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.headers["content-type"].startswith("application/json"))
        self.assertEqual(res.headers.get("cache-control"), "no-store")
        self.assertEqual(res.json(), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
