from __future__ import annotations

from typing import Any

EXIT_CODES = {
    "CONSTRAINTS_UNMET": 3,
    "INFEASIBLE": 3,
    "REVIEW_REQUIRED": 4,
    "INVALID_INPUT": 2,
    "BINDING_CONFLICT": 5,
    "STORE_INVALID": 6,
    "ENGINE_ERROR": 6,
    "INTERRUPTED": 130,
}


class ContextCutError(Exception):
    def __init__(self, status: str, message: str, details: Any = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details

    def as_dict(self) -> dict:
        result = {"code": self.status, "message": self.message}
        if self.details is not None:
            result["details"] = self.details
        return result


def envelope(result: dict) -> dict:
    return {
        "schema_version": "context-cut.cli/v1",
        "ok": True,
        "status": result["status"],
        "data": result.get("data", {}),
        "errors": [],
    }


def error_envelope(error: ContextCutError) -> dict:
    return {
        "schema_version": "context-cut.cli/v1",
        "ok": False,
        "status": error.status,
        "data": {},
        "errors": [error.as_dict()],
    }


def exit_code(status: str) -> int:
    return EXIT_CODES.get(status, 0)
