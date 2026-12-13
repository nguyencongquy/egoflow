"""Structured errors shared by the HTTP layer and Studio operations."""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Structured HTTP-mapped business error."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.extra = dict(extra or {})
        super().__init__(f"{code}: {message}")

    def to_payload(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"error": self.code, "message": self.message}
        payload.update(self.extra)
        return payload


class BadRequestError(ApiError):
    def __init__(self, code: str, message: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(400, code, message, extra=extra)


class ForbiddenError(ApiError):
    def __init__(self, code: str, message: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(403, code, message, extra=extra)


class NotFoundError(ApiError):
    def __init__(self, code: str, message: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(404, code, message, extra=extra)


class ConflictError(ApiError):
    def __init__(self, code: str, message: str, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(409, code, message, extra=extra)
