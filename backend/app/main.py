"""FastAPI 应用入口。所有路由挂到 API_PREFIX 下，统一错误体与 CORS 在中枢注册。"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.errors import (
    ApiError,
    api_error_handler,
    http_error_handler,
    integrity_error_handler,
    internal_error_handler,
    validation_error_handler,
)
from app.db import init_db
from starlette.exceptions import HTTPException as StarletteHTTPException


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.services.ingest_scheduler import start as start_ingest, stop as stop_ingest
    from app.services.followup_scheduler import start as start_followup, stop as stop_followup
    init_db()
    start_ingest()
    start_followup()
    try:
        yield
    finally:
        stop_ingest()
        stop_followup()


app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 访问密码闸门：未登录时 /api/* 一律 401（/api/auth/* 放行；静态资源与 /health 放行，
# 前端静态壳加载后显示锁屏层，业务数据拿不到）。
@app.middleware("http")
async def _access_guard(request, call_next):
    from fastapi.responses import JSONResponse
    from app.api.auth import is_authed
    if request.method == "OPTIONS":
        return await call_next(request)
    path = request.url.path
    prefix = settings.API_PREFIX.rstrip("/")
    if path.startswith(prefix + "/") and not path.startswith(prefix + "/auth/"):
        if not is_authed(request):
            return JSONResponse(
                status_code=401,
                content={"code": "UNAUTHORIZED", "message": "需要访问密码", "detail": None},
            )
    return await call_next(request)

for exc_type, handler in [
    (ApiError, api_error_handler),
    (StarletteHTTPException, http_error_handler),
    (RequestValidationError, validation_error_handler),
    (IntegrityError, integrity_error_handler),
    (Exception, internal_error_handler),
]:
    app.add_exception_handler(exc_type, handler)


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok", "version": settings.APP_VERSION}


# 路由注册（各模块自带 prefix 与 tags）
from app.api import auth, backup_api, favorites, files, import_api, ledger, memory_api, records, sessions, settings_api, todos, uploads  # noqa: E402

for router in [
    auth.router, records.router, favorites.router, files.router,
    ledger.router, todos.router, sessions.router, settings_api.router, uploads.router,
    memory_api.router, backup_api.router, import_api.router,
]:
    app.include_router(router, prefix=settings.API_PREFIX)

# 单端口部署：由本服务一并托管前端构建产物（开发期仍走 Vite 5173）。
# 挂载放在最后：API 路由优先匹配，未匹配的 /api/* 由静态层返回 404，不会误回首页。
from fastapi.responses import FileResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if (_STATIC_DIR / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=_STATIC_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def _spa_index(full_path: str):
        if full_path.startswith("api/") or full_path == "health":
            raise StarletteHTTPException(status_code=404, detail="Not Found")
        candidate = _STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_STATIC_DIR / "index.html")
