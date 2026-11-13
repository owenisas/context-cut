"""Application canonical JSON, not a general cross-language canonicalization."""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from .errors import ContextCutError

CANONICALIZATION_VERSION = "context-cut.canonical/v1"


def _json_value(value: Any, depth: int = 0) -> None:
    """Check in-memory callers too; json.dumps otherwise coerces keys/tuples."""
    if depth > 64:
        raise ValueError("JSON nesting exceeds 64 levels (or contains a cycle)")
    kind = type(value)
    if kind is str:
        value.encode("utf-8", errors="strict")
    elif kind is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("JSON object keys must be strings")
            key.encode("utf-8", errors="strict")
            _json_value(item, depth + 1)
    elif kind is list:
        for item in value:
            _json_value(item, depth + 1)
    elif kind is float:
        if not math.isfinite(value):
            raise ValueError("Non-finite numbers are not JSON values")
    elif kind not in (int, bool, type(None)):
        raise ValueError(f"Not a JSON value: {kind.__name__}")


def canonical_bytes(value: Any) -> bytes:
    """Serialize exactly; snapshot collection normalization belongs to model."""
    try:
        _json_value(value)
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8")
    except (ValueError, UnicodeError, TypeError, RecursionError, OverflowError) as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot canonicalize JSON: {error}") from error


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_bytes(value)).hexdigest()
