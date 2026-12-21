"""One error format for the whole API: {"error": {"code", "message", ...}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException

_log = logging.getLogger("app")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra: object):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra


def not_found(what: str) -> AppError:
    return AppError(404, "not_found", f"{what} not found")


def forbidden(message: str = "You do not have permission to do this") -> AppError:
    return AppError(403, "forbidden", message)


def _response(status: int, code: str, message: str, **extra: object) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, exc: AppError) -> JSONResponse:
        return _response(exc.status, exc.code, exc.message, **exc.extra)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return _response(exc.status_code, "http_error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        field = ".".join(str(part) for part in first["loc"][1:])
        return _response(422, "validation_error", f"{field}: {first['msg']}" if field else first["msg"])

    @app.exception_handler(IntegrityError)
    def integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        # sqlstate 23505 = unique violation, 23503 = foreign key violation
        if getattr(exc.orig, "sqlstate", "") == "23505":
            return _response(409, "duplicate", "A record with the same value already exists")
        return _response(400, "invalid_reference", "The request refers to something that does not exist")

    @app.exception_handler(OperationalError)
    def db_operational_error(_: Request, exc: OperationalError) -> JSONResponse:
        _log.exception("Database connection error: %s", exc)
        return _response(503, "database_unavailable", "Database is temporarily unavailable")

    @app.exception_handler(SQLAlchemyError)
    def db_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        _log.exception("Database error: %s", exc)
        return _response(500, "database_error", "A database error occurred")
