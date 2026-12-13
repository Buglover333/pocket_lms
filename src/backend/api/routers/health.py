"""Служебный эндпоинт проверки готовности HTTP-сервиса."""

from fastapi import APIRouter

from backend.schemas.api import HealthResponse

router = APIRouter(tags=["Система"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Проверка состояния сервиса",
    description="Возвращает статус ok при работе HTTP-процесса без обращения к базе данных.",
)
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok")
