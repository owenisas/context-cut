"""Evaluate exact selected blocks, activating every retained occurrence."""
from __future__ import annotations

from .model import _bindings, _pending_review, normalize_input, validate_request


def _index(snapshot: dict) -> dict:
    positions = {span["id"]: index for index, span in enumerate(snapshot["spans"])}
    bundles = {occurrence["id"]: [] for occurrence in snapshot["occurrences"]}
    for bundle in snapshot["bundles"]:  # normalized by bundle ID
        bundles[bundle["occurrence_id"]].append(bundle)
    return {
        "spans": {span["id"]: span for span in snapshot["spans"]},
        "positions": positions,
        "occurrences": sorted(snapshot["occurrences"], key=lambda item: (positions[item["span_id"]], item["id"])),
        "bundles": bundles,
    }


def _test_bundle(index: dict, bundle: dict, selected: list[str], selected_set: set[str]) -> dict:
    members = bundle["span_ids"]
    missing = [span_id for span_id in members if span_id not in selected_set]
    first, last = index["positions"][members[0]], index["positions"][members[-1]]
    member_set = set(members)
    intervening = [
        span_id for span_id in selected
        if first < index["positions"][span_id] < last and span_id not in member_set
    ]
    matches = False
    if not missing:
        start = selected.index(members[0])
        matches = selected[start:start + len(members)] == members
    return {
        "bundle_id": bundle["id"],
        "span_ids": list(members),
        "obligation_ids": list(bundle["covers"]),
        "matches": matches,
        "missing_span_ids": missing,
        "intervening_span_ids": intervening,
    }


def _evaluate_selection(index: dict, selected: list[str], budget_ms: int) -> dict:
    """Internal bounded evaluator; callers already validated order and focus."""
    selected_set = set(selected)
    witnesses = []
    unmet = []
    for occurrence in index["occurrences"]:
        if occurrence["span_id"] not in selected_set:
            continue
        alternatives = [
            _test_bundle(index, bundle, selected, selected_set)
            for bundle in index["bundles"][occurrence["id"]]
        ]
        matching = [alternative for alternative in alternatives if alternative["matches"]]
        obligations = [item["id"] for item in occurrence["obligations"]]
        if matching:
            witnesses.append({
                "occurrence_id": occurrence["id"],
                "bundle_id": matching[0]["bundle_id"],  # lexicographically first, not shortest
                "obligation_ids": obligations,
            })
        else:
            unmet.append({
                "occurrence_id": occurrence["id"],
                "span_id": occurrence["span_id"],
                "obligation_ids": obligations,
                "tested_alternatives": alternatives,
            })
    duration = sum(index["spans"][span_id]["out_ms"] - index["spans"][span_id]["in_ms"] for span_id in selected)
    failures = [
        {"code": "MISSING_CONTEXT", "occurrence_id": item["occurrence_id"], "obligation_ids": list(item["obligation_ids"])}
        for item in unmet
    ]
    if duration > budget_ms:
        failures.append({"code": "BUDGET_EXCEEDED", "duration_ms": duration, "budget_ms": budget_ms, "excess_ms": duration - budget_ms})
    return {
        "selected_span_ids": list(selected),
        "duration_ms": duration,
        "budget_ms": budget_ms,
        "context_valid": not unmet,
        "within_budget": duration <= budget_ms,
        "witnesses": witnesses,
        "unmet_occurrences": unmet,
        "failures": failures,
    }


def check_cut(snapshot, request) -> dict:
    snapshot = normalize_input(snapshot)
    request = validate_request(snapshot, request)
    data = _bindings(snapshot, request)
    pending = _pending_review(snapshot)
    if pending["snapshot"] or pending["span_ids"] or pending["occurrence_ids"]:
        data["pending_review"] = pending
        return {"status": "REVIEW_REQUIRED", "data": data}
    checked = _evaluate_selection(_index(snapshot), request["original_span_ids"], request["budget_ms"])
    data.update(checked)
    satisfied = checked["context_valid"] and checked["within_budget"]
    return {"status": "CONSTRAINTS_SATISFIED" if satisfied else "CONSTRAINTS_UNMET", "data": data}


def read_context_options(snapshot, request) -> dict:
    """Return the entire small section, including claims activated by options."""
    snapshot = normalize_input(snapshot)
    request = validate_request(snapshot, request)
    data = _bindings(snapshot, request)
    index = _index(snapshot)
    original = set(request["original_span_ids"])
    data["spans"] = [
        {"span_id": span["id"], "source_in_ms": span["in_ms"], "source_out_ms": span["out_ms"], "text": span["text"], "occurrence_ids": list(span["occurrence_ids"])}
        for span in snapshot["spans"]
    ]
    data["occurrences"] = []
    for occurrence in index["occurrences"]:
        alternatives = []
        for bundle in index["bundles"][occurrence["id"]]:
            members = set(bundle["span_ids"])
            alternatives.append({
                "bundle_id": bundle["id"],
                "obligation_ids": list(bundle["covers"]),
                "span_ids": list(bundle["span_ids"]),
                "activates_occurrence_ids": [item["id"] for item in index["occurrences"] if item["span_id"] in members],
            })
        data["occurrences"].append({
            "occurrence_id": occurrence["id"],
            "span_id": occurrence["span_id"],
            "summary": occurrence["summary"],
            "review_state": occurrence["review_state"],
            "obligations": occurrence["obligations"],
            "originally_activated": occurrence["span_id"] in original,
            "alternatives": alternatives,
        })
    pending = _pending_review(snapshot)
    data["pending_review"] = pending
    needs_review = pending["snapshot"] or pending["span_ids"] or pending["occurrence_ids"]
    return {"status": "REVIEW_REQUIRED" if needs_review else "CONTEXT_OPTIONS", "data": data}
