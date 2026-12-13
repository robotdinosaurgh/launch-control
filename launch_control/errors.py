"""API errors: the {code, message, field_errors, request_id} envelope and fail()."""

from typing import NoReturn

from fastapi.responses import JSONResponse


# Errors ---------------------------------------------------------------------
# Every error response is {code, message, field_errors, request_id}; no stack traces or secrets.

MAX_BODY = 12_000_000


ERROR_CODES = {
    400: "malformed",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    411: "length_required",
    413: "too_large",
    415: "unsupported_media_type",
    422: "validation",
    500: "internal",
}


class ApiError(Exception):
    def __init__(self, status, message, code=None, field_errors=()):
        super().__init__(message)
        self.status, self.message = status, message
        self.code = code or ERROR_CODES.get(status, "error")
        self.field_errors = list(field_errors)


def fail(msg: str, status: int = 422, code: str | None = None, field: str | None = None) -> NoReturn:
    raise ApiError(status, msg, code, [{"field": field, "message": msg}] if field else [])


def error_response(r, status, message, code=None, field_errors=()):
    body = {
        "code": code or ERROR_CODES.get(status, "error"),
        "message": message,
        "field_errors": list(field_errors),
        "request_id": getattr(r.state, "request_id", None),
    }
    return JSONResponse(body, status)
