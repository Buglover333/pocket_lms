"""Проверки разделения HTTP-слоя и работы с базой данных."""

import ast
import re
import unittest
from pathlib import Path

from fastapi import APIRouter
from fastapi.routing import APIRoute

from backend.api.main import app
from backend.api.routers import (
    assignments,
    auth,
    courses,
    files,
    frontend,
    health,
    lessons,
    modules,
    submissions,
    teams,
    users,
)


class APIArchitectureTests(unittest.TestCase):
    def test_api_does_not_execute_sql_or_open_database_connections(self):
        api_dir = Path(__file__).resolve().parents[1] / "src" / "backend" / "api"
        for path in api_dir.rglob("*.py"):
            with self.subTest(file=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                forbidden = [
                    node.func.attr
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"cursor", "execute", "executemany", "connect"}
                ]
                self.assertEqual(forbidden, [], f"Обращение к БД в HTTP-слое: {path}")

    def test_endpoints_are_defined_in_separate_routers(self):
        paths = set()
        count = 0
        routers = (
            auth,
            users,
            courses,
            modules,
            lessons,
            assignments,
            submissions,
            teams,
            files,
            health,
            frontend,
        )
        for module in routers:
            self.assertIsInstance(module.router, APIRouter)
            prefix = "" if module is frontend else "/api"
            for route in module.router.routes:
                if isinstance(route, APIRoute):
                    self.assertEqual(route.endpoint.__module__, module.__name__)
                    openapi_path = re.sub(r":[^/}]+\}", "}", prefix + route.path)
                    for method in route.methods:
                        paths.add((method.lower(), openapi_path))
                        count += 1
        self.assertEqual(count, len(paths))
        self.assertEqual(paths, {
            (method, path) for path, methods in app.openapi()["paths"].items()
            for method in methods
        })
