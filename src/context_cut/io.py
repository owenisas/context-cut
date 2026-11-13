from __future__ import annotations

import json
import math
import os
import stat
from pathlib import Path

from .errors import ContextCutError

MAX_JSON_BYTES = 1024 * 1024


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError(f"Non-finite JSON number: {value}")


def _unicode(value, depth=0):
    if depth > 64:
        raise ValueError("JSON nesting exceeds 64 levels")
    if isinstance(value, str):
        value.encode("utf-8", errors="strict")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite JSON number")
    elif isinstance(value, dict):
        for key, item in value.items():
            key.encode("utf-8", errors="strict")
            _unicode(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _unicode(item, depth + 1)


def loads_json(value: str | bytes, *, max_bytes: int = MAX_JSON_BYTES):
    try:
        raw = value.encode("utf-8") if isinstance(value, str) else value
        if len(raw) > max_bytes:
            raise ValueError(f"JSON exceeds {max_bytes} bytes")
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_nonfinite)
        _unicode(result)
        return result
    except (ValueError, UnicodeError, RecursionError, TypeError) as error:
        raise ContextCutError("INVALID_INPUT", f"Invalid JSON: {error}") from error


def read_regular_bytes(path: str | Path, *, max_bytes: int = MAX_JSON_BYTES) -> bytes:
    path = Path(path)
    descriptor = None
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(path, flags)
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or path.is_symlink():
            raise ValueError("Expected a regular, non-symlink file")
        if info.st_size > max_bytes:
            raise ValueError(f"File exceeds {max_bytes} bytes")
        chunks = []
        total = 0
        while total <= max_bytes:
            chunk = os.read(descriptor, min(65536, max_bytes + 1 - total))
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
            total += len(chunk)
        raise ValueError(f"File exceeds {max_bytes} bytes")
    except (OSError, ValueError) as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot read regular file {path}: {error}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def read_json(path: str | Path):
    return loads_json(read_regular_bytes(path))
