"""统一错误体：业务异常 → {code,message,detail}；FastAPI 校验异常也转成同一形状。"""
from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, http_status: int, code: str, message: str, detail: dict | None = None):
        self.http_status = http_status
        self.code = code
        self.message = message
        self.detail = detail
        super().__init__(message)


def not_found(what: str, ident: str) -> ApiError:
    return ApiError(404, "NOT_FOUND", f"{what}不存在", {"id": ident})


def conflict(message: str, detail: dict | None = None) -> ApiError:
    return ApiError(409, "CONFLICT", message, detail)


def bad_request(message: str, detail: dict | None = None) -> ApiError:
    return ApiError(400, "BAD_REQUEST", message, detail)


async def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message, "detail": exc.detail},
    )


async def http_error_handler(_: Request, exc: StarletteHTTPException):
    code = {
        401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED", 409: "CONFLICT",
    }.get(exc.status_code, "HTTP_ERROR")
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": code, "message": str(exc.detail), "detail": None},
    )


async def validation_error_handler(_: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "code": "VALIDATION_ERROR",
            "message": "请求参数校验失败",
            "detail": {"errors": [
                {"loc": list(e.get("loc", [])), "msg": e.get("msg", "")}
                for e in exc.errors()
            ]},
        },
    )


async def integrity_error_handler(_: Request, exc: IntegrityError):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={"code": "CONFLICT", "message": "数据唯一性冲突", "detail": None},
    )


async def internal_error_handler(_: Request, exc: Exception):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"code": "INTERNAL_ERROR", "message": "服务端异常", "detail": None},
    )
