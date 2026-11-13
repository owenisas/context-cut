"""Complete finite search with source-order ranking and exact plan identity."""
from __future__ import annotations

from copy import deepcopy

from .canonical import canonical_bytes, digest
from .errors import ContextCutError
from .evaluate import _evaluate_selection, _index
from .model import (
    PLANNER_VERSION, _bindings, _pending_review, _request_digest,
    _validate_document, normalize_input, validate_request,
)


def _focal_masks(count: int, focal_index: int):
    for mask in range(1 << count):
        if mask & (1 << focal_index):
            yield mask


def _score(index: dict, original: list[str], selected: list[str], duration: int) -> tuple:
    before, after = set(original), set(selected)
    return (len(before ^ after), len(after - before), duration, tuple(index["positions"][span_id] for span_id in selected))


def _proposal(snapshot: dict, request: dict, selected: list[str], checked: dict, score: tuple) -> dict:
    spans_by_id = {span["id"]: span for span in snapshot["spans"]}
    before, after = set(request["original_span_ids"]), set(selected)
    body = {
        "schema_version": "context-cut.plan/v1",
        "planner_version": PLANNER_VERSION,
        "request": deepcopy(request),
        "request_digest": _request_digest(request),
        "source_id": snapshot["source"]["id"],
        "selected_span_ids": list(selected),
        "spans": [
            {"span_id": span_id, "source_in_ms": spans_by_id[span_id]["in_ms"], "source_out_ms": spans_by_id[span_id]["out_ms"], "text": spans_by_id[span_id]["text"]}
            for span_id in selected
        ],
        "assembled_text": "\n".join(spans_by_id[span_id]["text"] for span_id in selected),
        "duration_ms": checked["duration_ms"],
        "score": {"changed_count": score[0], "added_count": score[1], "duration_ms": score[2], "source_indices": list(score[3])},
        "added_span_ids": [span_id for span_id in selected if span_id not in before],
        "removed_span_ids": [span_id for span_id in request["original_span_ids"] if span_id not in after],
        "witnesses": deepcopy(checked["witnesses"]),
    }
    return {**body, "plan_id": digest(body)}


def plan_repair(snapshot, request) -> dict:
    snapshot = normalize_input(snapshot)
    request = validate_request(snapshot, request)
    data = _bindings(snapshot, request)
    search = {
        "universe_subsets": 1 << len(snapshot["spans"]),
        "focal_candidates_evaluated": 0,
        "complete": False,
        "context_valid_count": 0,
        "feasible_count": 0,
    }
    data.update({"search": search, "proposals": [], "infeasibility_reason": None})
    pending = _pending_review(snapshot)
    if pending["snapshot"] or pending["span_ids"] or pending["occurrence_ids"]:
        data["pending_review"] = pending
        return {"status": "REVIEW_REQUIRED", "data": data}
    index = _index(snapshot)
    ids = [span["id"] for span in snapshot["spans"]]
    focal_span = next(item["span_id"] for item in snapshot["occurrences"] if item["id"] == request["focal_occurrence_id"])
    focal_index = index["positions"][focal_span]
    minimum = None
    feasible = []
    try:
        for mask in _focal_masks(len(ids), focal_index):
            selected = [span_id for position, span_id in enumerate(ids) if mask & (1 << position)]
            checked = _evaluate_selection(index, selected, request["budget_ms"])
            search["focal_candidates_evaluated"] += 1
            if not checked["context_valid"]:
                continue
            search["context_valid_count"] += 1
            duration = checked["duration_ms"]
            minimum = duration if minimum is None else min(minimum, duration)
            if checked["within_budget"]:
                search["feasible_count"] += 1
                score = _score(index, request["original_span_ids"], selected, duration)
                feasible.append((score, selected, checked))
        feasible.sort(key=lambda candidate: candidate[0])
        proposals = [_proposal(snapshot, request, selected, checked, score) for score, selected, checked in feasible[:3]]
    except KeyboardInterrupt:
        # Partial counts are observations only. Neither a proved minimum nor
        # any individually acceptable proposal is returned on cancellation.
        return {"status": "INTERRUPTED", "data": data}
    except Exception as error:
        raise ContextCutError("ENGINE_ERROR", "Finite planner evaluation failed", {"search": search, "error_type": type(error).__name__}) from error
    search["complete"] = True
    search["minimum_context_valid_duration_ms"] = minimum
    data["proposals"] = proposals
    if not feasible:
        data["infeasibility_reason"] = "NO_CONTEXT_VALID_SELECTION" if minimum is None else "BUDGET_TOO_SMALL"
    return {"status": "FEASIBLE" if feasible else "INFEASIBLE", "data": data}


def validate_proposal(snapshot, proposal, expected_plan_id=None) -> dict:
    """Recompute all fields and ranked membership; never trust a stored verdict."""
    snapshot = normalize_input(snapshot)
    submitted = _validate_document("proposal", proposal)
    if expected_plan_id is not None and expected_plan_id != submitted["plan_id"]:
        raise ContextCutError("BINDING_CONFLICT", "Expected plan ID does not match the individual proposal")
    body = {key: value for key, value in submitted.items() if key != "plan_id"}
    if digest(body) != submitted["plan_id"]:
        raise ContextCutError("BINDING_CONFLICT", "Proposal content does not match its plan ID")
    if submitted["request"]["snapshot_digest"] != digest(snapshot):
        raise ContextCutError("BINDING_CONFLICT", "Proposal is bound to a different snapshot")
    request = validate_request(snapshot, submitted["request"])
    if _request_digest(request) != submitted["request_digest"]:
        raise ContextCutError("BINDING_CONFLICT", "Proposal request digest does not match its full request")
    result = plan_repair(snapshot, request)
    if result["status"] in {"REVIEW_REQUIRED", "INTERRUPTED"}:
        raise ContextCutError(result["status"], "A complete reviewed search is required to validate a proposal")
    submitted_bytes = canonical_bytes(submitted)
    for actual in result["data"]["proposals"]:
        if canonical_bytes(actual) == submitted_bytes:
            return actual
    raise ContextCutError("BINDING_CONFLICT", "Proposal is not an exact member of the recomputed ranked top three")
