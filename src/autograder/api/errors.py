# SPDX-License-Identifier: AGPL-3.0-or-later
"""Error mapping: every error leaves the API as `{"code", "message", "params"}`, so that the front
end can translate it by `code`, with `message` (English) as the fallback."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from ..application.errors import (
    AppError,
    ExternalServiceError,
    InvalidRequest,
    NotAuthenticated,
    NotFound,
    TooManyAttempts,
)
from .schemas import ErrorOut

STATUS: list[tuple[type[AppError], int]] = [
    (NotAuthenticated, 401),
    (TooManyAttempts, 429),
    (NotFound, 404),
    (InvalidRequest, 422),
    (ExternalServiceError, 502),
]

HTTP_CODES = {401: "unauthorized", 403: "forbidden", 404: "not_found",
              405: "method_not_allowed", 429: "too_many_attempts"}

# For the OpenAPI document of every router.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {"model": ErrorOut} for status in (401, 404, 422, 429, 502)}


def status_of(exc: AppError) -> int:
    return next((status for kind, status in STATUS if isinstance(exc, kind)), 500)


def _response(status: int, code: str, message: str, params: dict[str, Any] | None = None,
              headers: dict[str, str] | None = None) -> JSONResponse:
    body = ErrorOut(code=code, message=message, params=jsonable_encoder(params or {}))
    return JSONResponse(status_code=status, content=body.model_dump(), headers=headers)


async def _app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    status = status_of(exc)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    if isinstance(exc, TooManyAttempts):
        headers = {"Retry-After": str(exc.retry_after)}
    return _response(status, exc.code, exc.message, exc.params, headers)


async def _http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, HTTPException)
    return _response(exc.status_code, HTTP_CODES.get(exc.status_code, "http_error"),
                     str(exc.detail), headers=getattr(exc, "headers", None))


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return _response(422, "validation_error", "the request is not valid",
                     {"errors": exc.errors()})


def install(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
