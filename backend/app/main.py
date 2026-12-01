from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s...", settings.PROJECT_NAME)
    yield
    logger.info("Shutting down %s...", settings.PROJECT_NAME)


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=lifespan,
    docs_url=f"{settings.API_PREFIX}/docs",
    redoc_url=f"{settings.API_PREFIX}/redoc",
    openapi_url=f"{settings.API_PREFIX}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(f"{settings.API_PREFIX}/health", tags=["Health"])
def healthcheck():
    return {"status": "ok", "service": "backend"}


# Подключаются по мере готовности модулей:
# from app.api.auth import router as auth_router
# from app.api.sources import router as sources_router
# from app.api.feed import router as feed_router
# from app.api.posts import router as posts_router
#
# app.include_router(auth_router, prefix=settings.API_PREFIX)
# app.include_router(sources_router, prefix=settings.API_PREFIX)
# app.include_router(feed_router, prefix=settings.API_PREFIX)
# app.include_router(posts_router, prefix=settings.API_PREFIX)