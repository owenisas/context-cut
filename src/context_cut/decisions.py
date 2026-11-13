from __future__ import annotations

from datetime import datetime, timezone

from .canonical import canonical_bytes
from .errors import ContextCutError
from .store import Store, ID, validate_action


def _record_data(case_id, record):
    action = record["action"]
    proposal = action["proposal"]
    return {
        "case_id": case_id, "decision_id": action["action_id"], "decision": action["decision"],
        "actor_label": action["actor_label"], "reason": action["reason"], "recorded_at": record["recorded_at"],
        "snapshot_digest": proposal["request"]["snapshot_digest"],
        "request_digest": proposal["request_digest"], "plan_id": proposal["plan_id"], "proposal": proposal,
    }


def record_decision(case_path, proposal, expected_plan_id, decision, action_id, actor_label, reason=""):
    for label, value in (("action_id", action_id), ("actor_label", actor_label)):
        if not isinstance(value, str) or not ID.fullmatch(value):
            raise ContextCutError("INVALID_INPUT", f"Invalid {label}")
    if decision not in ("accept", "reject"):
        raise ContextCutError("INVALID_INPUT", "Decision must be accept or reject")
    if not isinstance(reason, str) or len(reason) > 4096:
        raise ContextCutError("INVALID_INPUT", "Reason must be text of at most 4096 characters")
    try:
        reason.encode("utf-8", "strict")
    except UnicodeError as error:
        raise ContextCutError("INVALID_INPUT", "Reason contains invalid Unicode") from error
    if not isinstance(proposal, dict) or proposal.get("plan_id") != expected_plan_id:
        raise ContextCutError("BINDING_CONFLICT", "Explicit plan ID does not match the individual proposal")
    action = None
    try:
        with Store(case_path, read_only=False) as store:
            action = {
                "schema_version": "context-cut.decision-action/v1", "case_id": store.case_id,
                "action_id": action_id, "decision": decision, "actor_label": actor_label,
                "reason": reason, "proposal": proposal,
            }
            existing = store.get_decision(action_id)
            if existing is not None:
                if canonical_bytes(existing["action"]) != canonical_bytes(action):
                    raise ContextCutError("BINDING_CONFLICT", "Action ID was already used for different content")
                return {"status": "DECISION_EXISTS", "data": _record_data(store.case_id, existing)}
            try:
                snapshot_digest = proposal["request"]["snapshot_digest"]
            except (KeyError, TypeError) as error:
                raise ContextCutError("INVALID_INPUT", "Proposal is missing its complete request") from error
            action = validate_action(action, store.get_snapshot(snapshot_digest))
            recorded_at = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
            store.put_decision(action, recorded_at)
            return {"status": "DECISION_RECORDED", "data": _record_data(store.case_id, {"action": action, "recorded_at": recorded_at})}
    except ContextCutError as error:
        if error.status != "ENGINE_ERROR" or action is None:
            raise
        try:
            with Store(case_path) as reopened:
                existing = reopened.get_decision(action_id)
                if existing is not None:
                    if canonical_bytes(existing["action"]) != canonical_bytes(action):
                        raise ContextCutError("BINDING_CONFLICT", "Unacknowledged action conflicts with persisted content")
                    return {"status": "DECISION_EXISTS", "data": _record_data(reopened.case_id, existing)}
        except ContextCutError as recovery:
            if recovery.status == "BINDING_CONFLICT":
                raise
        raise error


def inspect_decision(case_path, decision_id):
    if not isinstance(decision_id, str) or not ID.fullmatch(decision_id):
        raise ContextCutError("INVALID_INPUT", "Invalid decision ID")
    with Store(case_path) as store:
        record = store.get_decision(decision_id)
        if record is None:
            raise ContextCutError("BINDING_CONFLICT", "Decision is not present in this case")
        action = record["action"]
        d = action["proposal"]["request"]["snapshot_digest"]
        verified = validate_action(action, store.get_snapshot(d))
        if canonical_bytes(verified) != canonical_bytes(action):
            raise ContextCutError("STORE_INVALID", "Persisted decision does not reproduce")
        return {"status": "DECISION_VALID", "data": _record_data(store.case_id, record)}
