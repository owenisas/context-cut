"""Strict dictionary boundary for the pure, snapshot-bound solver.

No Relate or other storage API is imported here. Dictionaries reconstructed from
native graph rows receive the same validation as caller-supplied dictionaries.
"""
from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from .canonical import canonical_bytes, digest
from .errors import ContextCutError

INPUT_VERSION = "context-cut.input/v1"
REQUEST_VERSION = "context-cut.request/v1"
PLANNER_VERSION = "context-cut.planner/v1"
MAX_DOCUMENT_BYTES = 1024 * 1024


def _invalid(message: str, details=None) -> None:
    raise ContextCutError("INVALID_INPUT", message, details)


def _reject_floats(value) -> None:
    # JSON Schema considers 1.0 an integer; this application's timecodes,
    # budgets, counts and indices require actual Python/JSON integers.
    if type(value) is float:
        _invalid("Context Cut numeric fields require integers, not floats")
    if type(value) is dict:
        for item in value.values():
            _reject_floats(item)
    elif type(value) is list:
        for item in value:
            _reject_floats(item)


@lru_cache(maxsize=4)
def _validator(name: str) -> Draft202012Validator:
    if name not in {"input", "request", "proposal", "result"}:
        raise ContextCutError("ENGINE_ERROR", "Unknown bundled schema")
    try:
        schema = json.loads(files("context_cut").joinpath("schemas", name + ".json").read_text("utf-8"))
        # All references must stay inside this single bundled resource. No
        # input-provided schema, registry or remote reference resolver is used.
        def local_refs(node):
            if isinstance(node, dict):
                if "$ref" in node and not node["$ref"].startswith("#/"):
                    raise ValueError("Bundled schemas must use local definitions")
                for child in node.values():
                    local_refs(child)
            elif isinstance(node, list):
                for child in node:
                    local_refs(child)
        local_refs(schema)
        Draft202012Validator.check_schema(schema)
        return Draft202012Validator(schema)
    except (OSError, ValueError, SchemaError) as error:
        raise ContextCutError("ENGINE_ERROR", f"Invalid bundled {name} schema: {error}") from error


def _validate_document(name: str, value) -> dict:
    raw = canonical_bytes(value)  # also rejects non-JSON types, cycles and invalid Unicode
    if len(raw) > MAX_DOCUMENT_BYTES:
        _invalid("Document exceeds 1 MiB")
    copied = json.loads(raw)
    _reject_floats(copied)
    error = next(_validator(name).iter_errors(copied), None)
    if error is not None:
        _invalid(f"Invalid {name} document: {error.message}", {"path": list(error.absolute_path)})
    return copied


def _by_id(items: list[dict], label: str) -> dict[str, dict]:
    result = {}
    for item in items:
        if item["id"] in result:
            _invalid(f"Duplicate {label} ID: {item['id']}")
        result[item["id"]] = item
    return result


def _ordered_ids(ids: list[str], positions: dict[str, int], label: str) -> None:
    if any(item not in positions for item in ids):
        _invalid(f"{label} references an unknown span")
    indices = [positions[item] for item in ids]
    if indices != sorted(set(indices)):
        _invalid(f"{label} must contain unique spans in source order")


def normalize_input(value) -> dict:
    """Validate structure/references, then normalize only unordered collections."""
    snapshot = _validate_document("input", value)
    spans = _by_id(snapshot["spans"], "span")
    occurrences = _by_id(snapshot["occurrences"], "occurrence")
    _by_id(snapshot["bundles"], "bundle")
    positions = {span["id"]: index for index, span in enumerate(snapshot["spans"])}
    end = 0
    characters = 0
    for span in snapshot["spans"]:
        if not end <= span["in_ms"] < span["out_ms"] <= snapshot["source"]["duration_ms"]:
            _invalid("Spans must be source-ordered, nonoverlapping and within source duration", {"span_id": span["id"]})
        end = span["out_ms"]
        characters += len(span["text"])
    if characters > 32768:
        _invalid("Combined span text exceeds 32,768 Unicode characters")

    inverse = {span_id: [] for span_id in spans}
    obligation_ids = {}
    for occurrence in snapshot["occurrences"]:
        if occurrence["span_id"] not in spans:
            _invalid("Occurrence references an unknown span", {"occurrence_id": occurrence["id"]})
        inverse[occurrence["span_id"]].append(occurrence["id"])
        owned = _by_id(occurrence["obligations"], f"obligation in {occurrence['id']}")
        obligation_ids[occurrence["id"]] = set(owned)
        occurrence["obligations"].sort(key=lambda item: item["id"])
    for span in snapshot["spans"]:
        if set(span["occurrence_ids"]) != set(inverse[span["id"]]):
            _invalid("Span occurrence inventory disagrees with occurrence ownership", {"span_id": span["id"]})
        span["occurrence_ids"].sort()

    counts = {occurrence_id: 0 for occurrence_id in occurrences}
    for bundle in snapshot["bundles"]:
        occurrence_id = bundle["occurrence_id"]
        if occurrence_id not in occurrences:
            _invalid("Bundle references an unknown occurrence", {"bundle_id": bundle["id"]})
        if set(bundle["covers"]) != obligation_ids[occurrence_id]:
            _invalid("Bundle must cover exactly its occurrence's complete obligation inventory", {"bundle_id": bundle["id"]})
        _ordered_ids(bundle["span_ids"], positions, "Bundle " + bundle["id"])
        if occurrences[occurrence_id]["span_id"] not in bundle["span_ids"]:
            _invalid("Bundle must include its occurrence's own span", {"bundle_id": bundle["id"]})
        counts[occurrence_id] += 1
        if counts[occurrence_id] > 4:
            _invalid("An occurrence may have at most four approved bundle alternatives", {"occurrence_id": occurrence_id})
        bundle["covers"].sort()
    snapshot["occurrences"].sort(key=lambda item: item["id"])
    snapshot["bundles"].sort(key=lambda item: item["id"])
    return snapshot


def validate_request(snapshot, request) -> dict:
    """Return a deep request copy bound to the exact normalized snapshot."""
    snapshot = normalize_input(snapshot)
    request = _validate_document("request", request)
    if request["snapshot_digest"] != digest(snapshot):
        _invalid("Request snapshot_digest does not match this snapshot")
    positions = {span["id"]: index for index, span in enumerate(snapshot["spans"])}
    _ordered_ids(request["original_span_ids"], positions, "Original selection")
    occurrences = {item["id"]: item for item in snapshot["occurrences"]}
    focal = occurrences.get(request["focal_occurrence_id"])
    if focal is None:
        _invalid("Unknown focal occurrence")
    if focal["span_id"] not in request["original_span_ids"]:
        _invalid("Original selection must include the exact focal occurrence's span")
    if request["budget_ms"] > snapshot["source"]["duration_ms"]:
        _invalid("Budget exceeds source duration")
    return request


def _pending_review(snapshot: dict) -> dict:
    positions = {span["id"]: index for index, span in enumerate(snapshot["spans"])}
    return {
        "snapshot": snapshot["review"]["state"] != "complete",
        "span_ids": [span["id"] for span in snapshot["spans"] if span["review_state"] != "complete"],
        "occurrence_ids": [
            occurrence["id"] for occurrence in sorted(
                snapshot["occurrences"], key=lambda item: (positions[item["span_id"]], item["id"]),
            ) if occurrence["review_state"] != "complete"
        ],
    }


def ready(snapshot) -> bool:
    pending = _pending_review(normalize_input(snapshot))
    return not (pending["snapshot"] or pending["span_ids"] or pending["occurrence_ids"])


def _request_digest(request: dict) -> str:
    return digest({"planner_version": PLANNER_VERSION, "request": request})


def _bindings(snapshot: dict, request: dict) -> dict:
    return {
        "planner_version": PLANNER_VERSION,
        "snapshot_digest": request["snapshot_digest"],
        "request": request,
        "request_digest": _request_digest(request),
        "source_id": snapshot["source"]["id"],
    }
