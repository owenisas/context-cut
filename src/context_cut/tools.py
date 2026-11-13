"""Three read-only aliases for an operator-approved workspace, not an OS sandbox."""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from .errors import ContextCutError, envelope, error_envelope

__all__ = ["check_cut", "read_context_options", "plan_repair"]
_ID = re.compile(r"[a-z][a-z0-9_]{0,47}\Z")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")


def _case_path(workspace, case_id):
    if not isinstance(case_id, str) or _ID.fullmatch(case_id) is None:
        raise ContextCutError("INVALID_INPUT", "Tool case_id must be a logical ID, not a path")
    try:
        root = Path(os.path.abspath(os.fspath(workspace)))
        for component in (*reversed(root.parents), root):
            info = component.lstat()
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                raise ContextCutError("INVALID_INPUT", "Approved workspace must be a symlink-free directory")
        case_path = root / f"{case_id}.rl"
        info = case_path.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise ContextCutError("INVALID_INPUT", "Case alias must be a regular, non-symlink file")
        return case_path
    except (OSError, TypeError, ValueError) as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot resolve case alias: {error}") from error


def _call(operation, workspace, case_id, request):
    try:
        case_path = _case_path(workspace, case_id)
        if not isinstance(request, dict) or not isinstance(request.get("snapshot_digest"), str) or _DIGEST.fullmatch(request["snapshot_digest"]) is None:
            raise ContextCutError("INVALID_INPUT", "Request must identify an exact snapshot_digest")
        from .store import Store

        with Store(case_path, read_only=True) as store:
            if store.case_id != case_id:
                raise ContextCutError("BINDING_CONFLICT", "Case alias does not match the stored logical case_id")
            snapshot = store.get_snapshot(request["snapshot_digest"])
            if operation == "check":
                from .evaluate import check_cut as evaluate
            elif operation == "options":
                from .evaluate import read_context_options as evaluate
            else:
                from .planner import plan_repair as evaluate
            return envelope(evaluate(snapshot, request))
    except KeyboardInterrupt:
        return error_envelope(ContextCutError("INTERRUPTED", "Operation interrupted; no feasibility conclusion is implied"))
    except ContextCutError as error:
        return error_envelope(error)
    except Exception:
        return error_envelope(ContextCutError("ENGINE_ERROR", "Read-only tool failed; no feasibility conclusion is available"))


def check_cut(workspace, case_id, request):
    return _call("check", workspace, case_id, request)


def read_context_options(workspace, case_id, request):
    return _call("options", workspace, case_id, request)


def plan_repair(workspace, case_id, request):
    return _call("plan", workspace, case_id, request)
