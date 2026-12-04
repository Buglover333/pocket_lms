"""Раздача SPA-сборки frontend от корня / с изоляцией маршрутов /api/*."""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from backend.schemas.api import ErrorResponse

PROJECT_ROOT = Path(__file__).resolve().parents[4]
FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", str(PROJECT_ROOT / "frontend" / "dist")))
router = APIRouter(tags=["Приложение"])

RESERVED_EXACT_PATHS = {"docs", "redoc", "openapi.json"}


def _serve_spa(full_path: str = "") -> FileResponse:
    normalized = full_path.lstrip("/")
    if normalized == "api" or normalized.startswith("api/"):
        raise HTTPException(status_code=404, detail="Маршрут API не найден")
    if (
        normalized == "assets"
        or normalized.startswith("assets/")
        or normalized in RESERVED_EXACT_PATHS
    ):
        raise HTTPException(status_code=404, detail="Ресурс не найден")

    frontend_root = FRONTEND_DIR.resolve()
    if normalized:
        candidate = (frontend_root / normalized).resolve()
        if not candidate.is_relative_to(frontend_root):
            raise HTTPException(status_code=404, detail="Ресурс не найден")
        if candidate.is_file():
            return FileResponse(candidate)

    index = frontend_root / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=503, detail="Frontend приложения ещё не собран")
    return FileResponse(index, media_type="text/html")


@router.get(
    "/",
    response_class=FileResponse,
    responses={
        200: {"content": {"text/html": {}}, "description": "Собранный frontend"},
        503: {"model": ErrorResponse, "description": "Frontend ещё не собран"},
    },
)
async def spa_root() -> FileResponse:
    return _serve_spa("")


@router.get(
    "/{full_path:path}",
    response_class=FileResponse,
    responses={
        200: {
            "content": {"text/html": {}},
            "description": "Собранный frontend или статический файл",
        },
        404: {"model": ErrorResponse, "description": "Маршрут API или ресурс не найден"},
        503: {"model": ErrorResponse, "description": "Frontend ещё не собран"},
    },
)
async def spa_fallback(full_path: str) -> FileResponse:
    return _serve_spa(full_path)
