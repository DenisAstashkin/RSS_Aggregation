"""Единый роутер API v1: объединяет маршруты auth, users, sources, news и posts."""
from __future__ import annotations

import importlib
import logging
from types import ModuleType
from typing import Any

from fastapi import APIRouter

logger: logging.Logger = logging.getLogger(__name__)

# Код ошибки некорректных/отсутствующих данных по протоколу разработки
ERR_INVALID_DATA: int = 1002

# Реестр доменных роутеров v1: (имя_модуля, url_префикс, тег_для_Swagger)
ROUTER_SPECS: tuple[tuple[str, str, str], ...] = (
    ("auth", "/auth", "Auth"),
    ("users", "/users", "Users"),
    ("sources", "/sources", "Sources"),
    ("news", "/news", "News"),
    ("posts", "/posts", "Posts"),
)


def build_api_router(
    router_specs: tuple[tuple[str, str, str], ...] = ROUTER_SPECS,
) -> APIRouter:
    """Собирает единый APIRouter v1 из модулей в пакете `app.api.v1`.

    Каждый модуль по контракту экспортирует `router = APIRouter()` без префикса
    и тегов; префиксы и теги для группировки в Swagger задаются централизованно
    здесь. Отсутствие ещё не влитых модулей других блоков не роняет приложение.

    Args:
        router_specs: кортеж спецификаций (имя_модуля, префикс, тег).

    Returns:
        APIRouter: собранный роутер API v1.
    """
    combined_router: APIRouter = APIRouter()
    loaded_modules: list[str] = []

    for module_name, prefix, tag in router_specs:
        full_module_name: str = f"app.api.v1.{module_name}"
        try:
            # Динамический импорт позволяет безопасно стартовать приложение до слияния всех блоков
            module: ModuleType = importlib.import_module(full_module_name)
            module_router: Any = getattr(module, "router", None)
            if not isinstance(module_router, APIRouter):
                logger.error(
                    "[ERROR] [%d] Модуль '%s' не экспортирует корректный объект APIRouter",
                    ERR_INVALID_DATA,
                    full_module_name,
                )
                continue

            combined_router.include_router(module_router, prefix=prefix, tags=[tag])
            loaded_modules.append(module_name)
            logger.info(
                "[INFO] Роутер '%s' подключён (prefix='%s', tag='%s')",
                full_module_name,
                prefix,
                tag,
            )
        except ModuleNotFoundError as exc:
            # Если отсутствует сам модуль блока — пропускаем как ожидаемое состояние до мержа
            if exc.name == full_module_name:
                logger.info(
                    "[INFO] Модуль роутера '%s' пока не реализован в ветке и пропущен",
                    full_module_name,
                )
            else:
                logger.error(
                    "[ERROR] [%d] Не найдена зависимость '%s' при импорте роутера '%s': %s",
                    ERR_INVALID_DATA,
                    exc.name,
                    full_module_name,
                    exc,
                    exc_info=True,
                )
        except Exception as exc:
            logger.error(
                "[ERROR] [%d] Ошибка при подключении роутера '%s': %s",
                ERR_INVALID_DATA,
                full_module_name,
                exc,
                exc_info=True,
            )
        finally:
            logger.debug("Завершена обработка спецификации роутера '%s'", full_module_name)

    logger.info(
        "[INFO] Сборка api_router v1 завершена: подключено %d из %d модулей (%s)",
        len(loaded_modules),
        len(router_specs),
        ", ".join(loaded_modules) if loaded_modules else "нет подключённых модулей",
    )
    return combined_router


api_router: APIRouter = build_api_router()
