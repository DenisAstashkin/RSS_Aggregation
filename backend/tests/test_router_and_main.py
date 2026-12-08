"""Юнит-тесты сборки роутера v1 (app.api.v1.router), приложения FastAPI (app.main) и Docker Compose."""
from __future__ import annotations

from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import patch

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.api.v1 import router as v1_router_module
from app import main as main_module


class _StubItemResponse(BaseModel):
    """Тестовая Pydantic-схема ответа заглушек эндпоинтов v1."""

    module: str


def _make_stub_router_module(module_name: str, endpoint_path: str) -> ModuleType:
    """Создаёт временный модуль с APIRouter по контракту v1."""
    mod: ModuleType = ModuleType(f"app.api.v1.{module_name}")
    sub_router: APIRouter = APIRouter()

    @sub_router.get(endpoint_path, response_model=_StubItemResponse)
    def _handler() -> _StubItemResponse:
        return _StubItemResponse(module=module_name)

    mod.router = sub_router  # type: ignore[attr-defined]
    return mod


def test_build_api_router_includes_all_five_v1_modules_and_tags() -> None:
    """Единый роутер v1 собирает auth, users, sources, news и posts с тегами в Swagger."""
    stub_modules: dict[str, ModuleType] = {
        "app.api.v1.auth": _make_stub_router_module("auth", "/ping"),
        "app.api.v1.users": _make_stub_router_module("users", "/me"),
        "app.api.v1.sources": _make_stub_router_module("sources", ""),
        "app.api.v1.news": _make_stub_router_module("news", ""),
        "app.api.v1.posts": _make_stub_router_module("posts", ""),
    }

    with patch.object(
        v1_router_module.importlib,
        "import_module",
        side_effect=lambda name: stub_modules[name],
    ):
        assembled_router: APIRouter = v1_router_module.build_api_router()

    test_app: FastAPI = main_module.create_app(v1_router=assembled_router)
    client: TestClient = TestClient(test_app)

    # Проверяем доступность всех 5 групп маршрутов под /api/v1/...
    assert client.get("/api/v1/auth/ping").json() == {"module": "auth"}
    assert client.get("/api/v1/users/me").json() == {"module": "users"}
    assert client.get("/api/v1/sources").json() == {"module": "sources"}
    assert client.get("/api/v1/news").json() == {"module": "news"}
    assert client.get("/api/v1/posts").json() == {"module": "posts"}

    # Проверяем Swagger UI (/api/docs) и теги в OpenAPI-схеме
    docs_response: Any = client.get("/api/docs")
    assert docs_response.status_code == 200

    openapi_schema: dict[str, Any] = client.get("/api/openapi.json").json()
    tags_in_schema: set[str] = set()
    for path_item in openapi_schema["paths"].values():
        for operation in path_item.values():
            tags_in_schema.update(operation.get("tags", []))

    assert {"Auth", "Users", "Sources", "News", "Posts", "Health"}.issubset(tags_in_schema)


def test_build_api_router_handles_missing_and_invalid_modules() -> None:
    """Отсутствующие, повреждённые и некорректные модули обрабатываются без падения."""
    bad_module: ModuleType = ModuleType("app.api.v1.users")
    bad_module.router = "not_a_router"  # type: ignore[attr-defined]

    def _fake_import(name: str) -> ModuleType:
        if name == "app.api.v1.auth":
            err: ModuleNotFoundError = ModuleNotFoundError("No module named 'app.api.v1.auth'")
            err.name = "app.api.v1.auth"
            raise err
        if name == "app.api.v1.users":
            return bad_module
        if name == "app.api.v1.sources":
            dep_err: ModuleNotFoundError = ModuleNotFoundError("No module named 'missing_dep'")
            dep_err.name = "missing_dep"
            raise dep_err
        if name == "app.api.v1.news":
            raise RuntimeError("syntax or init failure")
        return _make_stub_router_module("posts", "")

    with patch.object(v1_router_module.importlib, "import_module", side_effect=_fake_import):
        assembled_router: APIRouter = v1_router_module.build_api_router()

    test_app: FastAPI = main_module.create_app(v1_router=assembled_router)
    client: TestClient = TestClient(test_app)
    assert client.get("/api/v1/posts").status_code == 200


def test_main_healthcheck_and_prefix_resolution() -> None:
    """Healthcheck работает по /api/health, а префиксы корректно нормализуются для обоих вариантов."""
    assert main_module._resolve_api_v1_prefix("/api") == "/api/v1"
    assert main_module._resolve_api_v1_prefix("/api/v1") == "/api/v1"
    assert main_module._resolve_api_v1_prefix("/api/v1/") == "/api/v1"
    assert main_module._resolve_api_v1_prefix("/") == "/api/v1"

    assert main_module._resolve_docs_base_prefix("/api") == "/api"
    assert main_module._resolve_docs_base_prefix("/api/v1") == "/api"
    assert main_module._resolve_docs_base_prefix("/") == "/api"

    with TestClient(main_module.app) as client:
        response: Any = client.get("/api/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "service": "backend"}


def test_create_app_with_api_v1_prefix_setting() -> None:
    """Если settings.API_PREFIX равен '/api/v1', маршруты и Swagger остаются на ожидаемых URL."""
    stub_router: APIRouter = APIRouter()

    @stub_router.get("/posts", response_model=_StubItemResponse)
    def _posts() -> _StubItemResponse:
        return _StubItemResponse(module="posts")

    with patch.object(main_module.settings, "API_PREFIX", "/api/v1"):
        test_app: FastAPI = main_module.create_app(v1_router=stub_router)

    client: TestClient = TestClient(test_app)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/docs").status_code == 200
    assert client.get("/api/v1/posts").json() == {"module": "posts"}


def test_docker_compose_runs_real_worker_module() -> None:
    """Docker Compose конфигурации запускают реальный модуль python -m app.worker."""
    repo_root: Path = Path(__file__).resolve().parents[2]
    compose_text: str = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    override_text: str = (repo_root / "docker-compose.override.yml").read_text(encoding="utf-8")

    assert "command: python -m app.worker" in compose_text
    assert "Worker placeholder running" not in compose_text
    assert "command: python -m app.worker" in override_text
    assert "Worker dev loop" not in override_text
