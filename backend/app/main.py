"""Точка входа FastAPI-приложения RSS-агрегатора."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.v1.router import api_router
from app.core.config import settings

logger: logging.Logger = logging.getLogger(__name__)

# Значения по умолчанию на случай отсутствия необязательных полей в settings
DEFAULT_PROJECT_NAME: str = "RSS Aggregator API"
DEFAULT_CORS_ORIGINS: list[str] = [
    "http://localhost",
    "http://localhost:5173",
    "http://127.0.0.1",
]
ERR_INVALID_DATA: int = 1002


class HealthResponse(BaseModel):
    """Pydantic-схема ответа эндпоинта проверки работоспособности сервиса."""

    status: str
    service: str


def _resolve_api_v1_prefix(raw_api_prefix: str) -> str:
    """Нормализует префикс роутера v1 из настройки settings.API_PREFIX.

    Поддерживает оба значения настройки: '/api/v1' (из блока 1) и '/api'
    (из базовой конфигурации), чтобы итоговые пути всегда имели вид `/api/v1/...`.

    Args:
        raw_api_prefix: исходное значение settings.API_PREFIX.

    Returns:
        str: нормализованный префикс версии v1.
    """
    cleaned_prefix: str = "/" + raw_api_prefix.strip("/")
    # Если префикс уже заканчивается на '/v1', не дублируем сегмент версии
    if cleaned_prefix == "/":
        return "/api/v1"
    if cleaned_prefix.endswith("/v1"):
        return cleaned_prefix
    return f"{cleaned_prefix}/v1"


def _resolve_docs_base_prefix(raw_api_prefix: str) -> str:
    """Вычисляет базовый префикс `/api` для Swagger UI, ReDoc и healthcheck.

    Гарантирует доступность документации по пути `/api/docs` и проверки
    состояния по `/api/health` вне зависимости от наличия суффикса `/v1`.

    Args:
        raw_api_prefix: исходное значение settings.API_PREFIX.

    Returns:
        str: базовый префикс API (обычно '/api').
    """
    cleaned_prefix: str = "/" + raw_api_prefix.strip("/")
    if cleaned_prefix == "/":
        return "/api"
    # Убираем суффикс '/v1', чтобы Swagger оставался на /api/docs согласно README и ТЗ
    if cleaned_prefix.endswith("/v1") and len(cleaned_prefix) > 3:
        return cleaned_prefix[:-3]
    return cleaned_prefix


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Управляет жизненным циклом FastAPI-приложения (старт и корректная остановка).

    Args:
        application: экземпляр FastAPI.

    Yields:
        None: управление передаётся работающему приложению.
    """
    project_name: str = application.title
    logger.info("[INFO] Запуск приложения %s", project_name)
    try:
        yield
    except Exception as exc:
        logger.error(
            "[ERROR] [%d] Ошибка во время работы приложения %s: %s",
            ERR_INVALID_DATA,
            project_name,
            exc,
            exc_info=True,
        )
        raise
    finally:
        logger.info("[INFO] Остановка приложения %s завершена", project_name)


def create_app(v1_router: APIRouter = api_router) -> FastAPI:
    """Создаёт и конфигурирует экземпляр FastAPI с CORS, Swagger и роутером v1.

    Args:
        v1_router: собранный роутер API версии v1.

    Returns:
        FastAPI: готовое к запуску ASGI-приложение.
    """
    project_name: str = str(getattr(settings, "PROJECT_NAME", DEFAULT_PROJECT_NAME))
    cors_origins: list[str] = list(getattr(settings, "CORS_ORIGINS", DEFAULT_CORS_ORIGINS))
    api_v1_prefix: str = _resolve_api_v1_prefix(settings.API_PREFIX)
    docs_base_prefix: str = _resolve_docs_base_prefix(settings.API_PREFIX)

    application: FastAPI = FastAPI(
        title=project_name,
        lifespan=lifespan,
        docs_url=f"{docs_base_prefix}/docs",
        redoc_url=f"{docs_base_prefix}/redoc",
        openapi_url=f"{docs_base_prefix}/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get(
        f"{docs_base_prefix}/health",
        response_model=HealthResponse,
        tags=["Health"],
    )
    def healthcheck() -> HealthResponse:
        """Проверяет доступность backend-сервиса."""
        response: HealthResponse = HealthResponse(status="ok", service="backend")
        logger.info("[INFO] Выполнен запрос healthcheck: status=%s", response.status)
        return response

    # Подключаем объединённый роутер v1 по префиксу /api/v1
    try:
        application.include_router(v1_router, prefix=api_v1_prefix)
        logger.info(
            "[INFO] Подключён api_router v1 с префиксом '%s' (Swagger: '%s/docs')",
            api_v1_prefix,
            docs_base_prefix,
        )
    except Exception as exc:
        logger.error(
            "[ERROR] [%d] Не удалось подключить api_router v1: %s",
            ERR_INVALID_DATA,
            exc,
            exc_info=True,
        )
        raise
    finally:
        logger.debug("Завершена инициализация маршрутов FastAPI-приложения")

    return application


app: FastAPI = create_app()
