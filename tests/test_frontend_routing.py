"""Unit tests for SPA root routing, /api/* 404 isolation, docs availability, and traversal safety."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api.main import app


class FrontendRoutingTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_spa_routes_and_api_404_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            html = "<!doctype html><html><body>Pocket LMS SPA</body></html>"
            (root / "index.html").write_text(html, encoding="utf-8")
            (root / "robots.txt").write_text("User-agent: *\n", encoding="utf-8")
            outside = root.parent / "secret.txt"
            outside.write_text("do-not-leak", encoding="utf-8")
            try:
                with patch("backend.api.routers.frontend.FRONTEND_DIR", root):
                    for spa_path in ("/", "/login", "/register", "/reset-password", "/courses/123"):
                        res = self.client.get(spa_path)
                        self.assertEqual(res.status_code, 200, spa_path)
                        self.assertTrue(res.headers["content-type"].startswith("text/html"))
                        self.assertEqual(res.headers.get("cache-control"), "no-store")
                        self.assertEqual(res.text, html)

                    robots = self.client.get("/robots.txt")
                    self.assertEqual(robots.status_code, 200)
                    self.assertIn("User-agent", robots.text)

                    for api_missing in ("/api", "/api/nonexistent", "/api/auth/unknown"):
                        res = self.client.get(api_missing)
                        self.assertEqual(res.status_code, 404, api_missing)
                        self.assertEqual(res.json(), {"detail": "Маршрут API не найден"})

                    traversal = self.client.get("/%2e%2e/secret.txt")
                    self.assertEqual(traversal.status_code, 404)
                    self.assertNotIn("do-not-leak", traversal.text)
            finally:
                outside.unlink(missing_ok=True)

    def test_docs_and_openapi_not_intercepted_by_spa_fallback(self):
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)
        self.assertEqual(self.client.get("/docs").status_code, 200)
        self.assertEqual(self.client.get("/redoc").status_code, 200)

    def test_missing_index_returns_503(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("backend.api.routers.frontend.FRONTEND_DIR", Path(folder)):
                res = self.client.get("/login")
                self.assertEqual(res.status_code, 503)
                self.assertEqual(self.client.get("/api/nonexistent").status_code, 404)


if __name__ == "__main__":
    unittest.main()
