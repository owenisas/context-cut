"""Portable editing packets. Hash verification is not graph inspection or a signature."""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import signal
import stat
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .canonical import canonical_bytes, digest
from .errors import ContextCutError
from .io import loads_json, read_regular_bytes

PAYLOADS = ("case.rl", "cut.json", "cuts.csv", "cut.md")
MAX_PACKET_TEXT_BYTES = 8 * 1024 * 1024
MAX_PACKET_CASE_BYTES = 64 * 1024 * 1024
BINDINGS = ("case_id", "decision_id", "snapshot_digest", "request_digest", "plan_id")
_ID = re.compile(r"[a-z][a-z0-9_]{0,47}\Z")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")


def _require(condition, message):
    if not condition:
        raise ContextCutError("INVALID_INPUT", message)


def _object(value, fields, name):
    _require(isinstance(value, dict) and set(value) == set(fields), f"Invalid {name} fields")


def _id(value):
    _require(isinstance(value, str) and _ID.fullmatch(value) is not None, "Invalid logical ID")


def _text(value, *, limit=None, nonempty=False):
    _require(isinstance(value, str), "Expected text")
    _require(not nonempty or bool(value), "Text must not be empty")
    _require(limit is None or len(value) <= limit, "Text exceeds its bound")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise ContextCutError("INVALID_INPUT", "Invalid Unicode text") from error


def _integer(value, low, high=600000):
    _require(type(value) is int and low <= value <= high, "Invalid integer or bound")


def _ids(value, *, minimum=0, maximum=12):
    _require(isinstance(value, list) and minimum <= len(value) <= maximum, "Invalid ID list length")
    for item in value:
        _id(item)
    _require(len(value) == len(set(value)), "Duplicate logical IDs")


def _absolute(path):
    try:
        return Path(os.path.abspath(os.fspath(path)))
    except (TypeError, ValueError, OSError) as error:
        raise ContextCutError("INVALID_INPUT", "Invalid local path") from error


def _directory(path):
    """Require an existing directory with no symlink component, including ancestors."""
    path = _absolute(path)
    try:
        for component in (*reversed(path.parents), path):
            info = component.lstat()
            _require(stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode),
                     f"Expected a symlink-free directory: {component}")
    except OSError as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot access directory {path}: {error}") from error
    return path


def _reserve_directory(path):
    path = _absolute(path)
    _directory(path.parent)
    try:
        path.mkdir(mode=0o700)
    except OSError as error:
        raise ContextCutError("INVALID_INPUT", f"Export/demo requires a new directory: {path}",
                              {"destination": str(path), "reason": str(error)}) from error
    return path


def _write_new(path, content):
    descriptor = None
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = None
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        raise ContextCutError("ENGINE_ERROR", f"Cannot write new packet file {path.name}: {error}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _file_hash(path):
    descriptor = None
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        before = os.fstat(descriptor)
        _require(stat.S_ISREG(before.st_mode) and not path.is_symlink(), f"Not a regular payload: {path.name}")
        _require(before.st_size <= MAX_PACKET_CASE_BYTES, f"Payload exceeds packet case bound: {path.name}")
        remaining = before.st_size
        hasher = hashlib.sha256()
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            _require(bool(chunk), f"Truncated payload: {path.name}")
            hasher.update(chunk)
            remaining -= len(chunk)
        _require(not os.read(descriptor, 1), f"Payload grew during verification: {path.name}")
        after = os.fstat(descriptor)
        _require((before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
                 f"Payload changed during verification: {path.name}")
        return {"size_bytes": before.st_size, "sha256": hasher.hexdigest()}
    except OSError as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot hash payload {path.name}: {error}") from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _context(snapshot, proposal):
    occurrences = {item["id"]: item for item in snapshot["occurrences"]}
    bundles = {item["id"]: item for item in snapshot["bundles"]}
    result = []
    for witness in proposal["witnesses"]:
        occurrence = occurrences[witness["occurrence_id"]]
        bundle = bundles[witness["bundle_id"]]
        result.append({"occurrence_id": occurrence["id"], "span_id": occurrence["span_id"],
                       "summary": occurrence["summary"], "bundle_id": bundle["id"],
                       "bundle_span_ids": bundle["span_ids"], "obligations": occurrence["obligations"]})
    return result


def _cut(inspection, snapshot):
    action = {"schema_version": "context-cut.decision-action/v1", "case_id": inspection["case_id"],
              "action_id": inspection["decision_id"], "decision": inspection["decision"],
              "actor_label": inspection["actor_label"], "reason": inspection["reason"],
              "proposal": inspection["proposal"]}
    result = {"schema_version": "context-cut.cut/v1", "recorded_at": inspection["recorded_at"],
              "action": action, "context": _context(snapshot, inspection["proposal"])}
    result.update({key: inspection[key] for key in BINDINGS})
    _validate_cut(result)
    return result


def _validate_cut(cut):
    """Validate portable structure/arithmetic/bindings; never infer graph semantics."""
    _object(cut, (*BINDINGS, "schema_version", "recorded_at", "action", "context"), "cut")
    _require(cut["schema_version"] == "context-cut.cut/v1", "Unknown cut schema")
    _id(cut["case_id"])
    _id(cut["decision_id"])
    for key in ("snapshot_digest", "request_digest", "plan_id"):
        _require(isinstance(cut[key], str) and _DIGEST.fullmatch(cut[key]), f"Invalid {key}")
    _text(cut["recorded_at"], limit=64, nonempty=True)
    _require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)", cut["recorded_at"]),
             "Decision time must use a UTC ISO timestamp")
    try:
        recorded = datetime.fromisoformat(cut["recorded_at"])
        _require(recorded.utcoffset() == timedelta(0), "Decision time must be UTC")
    except ValueError as error:
        raise ContextCutError("INVALID_INPUT", "Invalid decision time") from error
    action = cut["action"]
    _object(action, ("schema_version", "case_id", "action_id", "decision", "actor_label", "reason", "proposal"), "action")
    _require(action["schema_version"] == "context-cut.decision-action/v1" and action["decision"] == "accept",
             "A packet must contain an accepted decision action")
    _require(action["case_id"] == cut["case_id"] and action["action_id"] == cut["decision_id"], "Decision ID mismatch")
    _id(action["actor_label"])
    _text(action["reason"], limit=4096)
    plan = action["proposal"]
    _object(plan, ("schema_version", "planner_version", "request", "request_digest", "source_id",
                   "selected_span_ids", "spans", "assembled_text", "duration_ms", "score",
                   "added_span_ids", "removed_span_ids", "witnesses", "plan_id"), "proposal")
    _require(plan["schema_version"] == "context-cut.plan/v1" and plan["planner_version"] == "context-cut.planner/v1",
             "Unknown proposal version")
    _id(plan["source_id"])
    request = plan["request"]
    _object(request, ("schema_version", "snapshot_digest", "original_span_ids", "focal_occurrence_id", "budget_ms"), "request")
    _require(request["schema_version"] == "context-cut.request/v1", "Unknown request version")
    _require(request["snapshot_digest"] == cut["snapshot_digest"], "Snapshot binding mismatch")
    _id(request["focal_occurrence_id"])
    _integer(request["budget_ms"], 1)
    _ids(request["original_span_ids"], minimum=1)
    _require(digest({"planner_version": plan["planner_version"], "request": request}) == plan["request_digest"] == cut["request_digest"],
             "Request digest mismatch")
    _require(digest({key: value for key, value in plan.items() if key != "plan_id"}) == plan["plan_id"] == cut["plan_id"],
             "Plan digest mismatch")
    selected = plan["selected_span_ids"]
    _ids(selected, minimum=1)
    spans = plan["spans"]
    _require(isinstance(spans, list) and len(spans) == len(selected), "Invalid span inventory")
    previous = 0
    duration = 0
    for span_id, span in zip(selected, spans):
        _object(span, ("span_id", "source_in_ms", "source_out_ms", "text"), "span")
        _require(span["span_id"] == span_id, "Span order mismatch")
        _integer(span["source_in_ms"], 0)
        _integer(span["source_out_ms"], 1)
        _require(previous <= span["source_in_ms"] < span["source_out_ms"], "Invalid source interval order")
        _text(span["text"], limit=4096, nonempty=True)
        previous = span["source_out_ms"]
        duration += span["source_out_ms"] - span["source_in_ms"]
    _require(sum(len(span["text"]) for span in spans) <= 32768, "Excess selected text")
    _text(plan["assembled_text"])
    _require(plan["assembled_text"] == "\n".join(span["text"] for span in spans), "Assembled text mismatch")
    _integer(plan["duration_ms"], 1)
    _require(duration == plan["duration_ms"] <= request["budget_ms"], "Duration/budget mismatch")
    _ids(plan["added_span_ids"])
    _ids(plan["removed_span_ids"])
    added = [item for item in selected if item not in request["original_span_ids"]]
    removed = [item for item in request["original_span_ids"] if item not in selected]
    _require(added == plan["added_span_ids"] and removed == plan["removed_span_ids"], "Change inventory mismatch")
    score = plan["score"]
    _object(score, ("changed_count", "added_count", "duration_ms", "source_indices"), "score")
    for key in ("changed_count", "added_count", "duration_ms"):
        _integer(score[key], 0)
    _require((score["changed_count"], score["added_count"], score["duration_ms"]) == (len(added) + len(removed), len(added), duration),
             "Score arithmetic mismatch")
    indices = score["source_indices"]
    _require(isinstance(indices, list) and len(indices) == len(selected), "Invalid source index inventory")
    for index in indices:
        _integer(index, 0, 11)
    _require(indices == sorted(set(indices)), "Invalid source index order")
    witnesses = plan["witnesses"]
    context = cut["context"]
    _require(isinstance(witnesses, list) and 1 <= len(witnesses) <= 24 and isinstance(context, list)
             and len(context) == len(witnesses), "Invalid context/witness inventory")
    ordering = []
    for witness, item in zip(witnesses, context):
        _object(witness, ("occurrence_id", "bundle_id", "obligation_ids"), "witness")
        _id(witness["occurrence_id"])
        _id(witness["bundle_id"])
        _ids(witness["obligation_ids"], minimum=1, maximum=8)
        _require(witness["obligation_ids"] == sorted(witness["obligation_ids"]), "Unsorted witness obligations")
        _object(item, ("occurrence_id", "span_id", "summary", "bundle_id", "bundle_span_ids", "obligations"), "context")
        _require(item["occurrence_id"] == witness["occurrence_id"] and item["bundle_id"] == witness["bundle_id"],
                 "Context witness mismatch")
        _id(item["span_id"])
        _text(item["summary"], nonempty=True)
        _ids(item["bundle_span_ids"], minimum=1)
        block = item["bundle_span_ids"]
        _require(item["span_id"] in block and item["span_id"] in selected, "Context occurrence span mismatch")
        _require(any(selected[start:start + len(block)] == block for start in range(len(selected))), "Context block is not contiguous")
        obligations = item["obligations"]
        _require(isinstance(obligations, list) and len(obligations) == len(witness["obligation_ids"]), "Invalid obligation inventory")
        for obligation in obligations:
            _object(obligation, ("id", "description"), "obligation")
            _id(obligation["id"])
            _text(obligation["description"], nonempty=True)
        _require([obligation["id"] for obligation in obligations] == witness["obligation_ids"], "Obligation binding mismatch")
        ordering.append((selected.index(item["span_id"]), item["occurrence_id"]))
    _require(ordering == sorted(set(ordering)) and len({item[1] for item in ordering}) == len(ordering), "Invalid witness order/ownership")
    _require(request["focal_occurrence_id"] in {item[1] for item in ordering}, "Missing focal witness")


def _csv_bytes(cut):
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("cut_position", "source_id", "span_id", "source_in_ms", "source_out_ms", "duration_ms"))
    plan = cut["action"]["proposal"]
    for position, span in enumerate(plan["spans"]):
        writer.writerow((position, plan["source_id"], span["span_id"], span["source_in_ms"], span["source_out_ms"],
                         span["source_out_ms"] - span["source_in_ms"]))
    return output.getvalue().encode("utf-8")


def _preformatted(text):
    # A longer fence prevents transcript/annotation text from terminating its block.
    longest = max((len(match[0]) for match in re.finditer(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}\n"


def _markdown_bytes(cut):
    action = cut["action"]
    plan = action["proposal"]
    ids = lambda values: ", ".join(f"`{item}`" for item in values) or "None"
    lines = ["# Context Cut\n", f"Case: `{cut['case_id']}`. Decision: `{cut['decision_id']}` (accept).\n",
             f"Actor label: `{action['actor_label']}`. Recorded UTC: `{cut['recorded_at']}`.\n",
             f"Snapshot: `{cut['snapshot_digest']}`.\n", f"Request: `{cut['request_digest']}`.\n",
             f"Plan: `{cut['plan_id']}`.\n", "## Selection\n",
             f"Source: `{plan['source_id']}`. Duration: {plan['duration_ms']} ms. Budget: {plan['request']['budget_ms']} ms.\n",
             f"Keep in source order: {ids(plan['selected_span_ids'])}.\n",
             f"Add: {ids(plan['added_span_ids'])}. Remove: {ids(plan['removed_span_ids'])}.\n",
             "Intervals are half-open integer milliseconds; CSV positions are zero-based.\n", "## Original selected text\n",
             _preformatted(plan["assembled_text"]), "## Approved context witnesses\n"]
    for item in cut["context"]:
        lines += [f"Occurrence `{item['occurrence_id']}` on `{item['span_id']}` uses `{item['bundle_id']}`.\n",
                  _preformatted(item["summary"]), f"Complete context block: {ids(item['bundle_span_ids'])}.\n"]
        for obligation in item["obligations"]:
            lines += [f"Obligation `{obligation['id']}`:\n", _preformatted(obligation["description"])]
    lines += ["## Operator reason\n", _preformatted(action["reason"]), "## Limits\n",
              "This selection satisfies the supplied, version-bound reviewer constraints. It does not certify truth, annotation completeness, audience understanding, audiovisual continuity, legal compliance or permission to publish.\n",
              "No speech was rewritten or generated. This is a cut list, not a video render or frame-accurate editor interchange.\n",
              "The manifest checks consistency, not authenticity. Actor labels are not authentication; hashes are not signatures.\n"]
    return "\n".join(lines).encode("utf-8")


def _inspect_fresh(case_path, decision_id):
    """A separate installed Python process; no origin JSON files or PYTHONPATH."""
    try:
        completed = subprocess.run([sys.executable, "-I", "-B", "-m", "context_cut", "inspect", "--case", str(case_path),
                                    "--decision-id", decision_id], cwd=Path(__file__).resolve().parent,
                                   capture_output=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ContextCutError("ENGINE_ERROR", f"Fresh case inspector did not complete: {error}") from error
    if completed.returncode in (130, -signal.SIGINT):
        raise ContextCutError("INTERRUPTED", "Fresh case inspection was interrupted")
    try:
        result = loads_json(completed.stdout)
        _object(result, ("schema_version", "ok", "status", "data", "errors"), "inspector envelope")
        _require(result["schema_version"] == "context-cut.cli/v1", "Unknown inspector envelope")
        _require(type(result["ok"]) is bool and isinstance(result["status"], str)
                 and isinstance(result["data"], dict) and isinstance(result["errors"], list), "Malformed inspector fields")
    except ContextCutError as error:
        raise ContextCutError("ENGINE_ERROR", "Fresh inspector returned malformed output") from error
    if completed.returncode != 0 or result["ok"] is not True or result["status"] != "DECISION_VALID":
        status = result["status"] if result["status"] in {"INTERRUPTED", "ENGINE_ERROR", "STORE_INVALID"} else "ENGINE_ERROR"
        raise ContextCutError(status, "Fresh inspector refused the staged case", {"inspector_status": result["status"]})
    return result["data"]


def export_packet(case_path, decision_id, output_directory):
    from .decisions import inspect_decision
    from .store import Store

    _id(decision_id)
    inspection = inspect_decision(case_path, decision_id)["data"]
    if inspection["decision"] != "accept":
        raise ContextCutError("BINDING_CONFLICT", "Only an accepted decision can be exported")
    destination = _reserve_directory(output_directory)
    # Never clean up/reuse an incomplete directory: the operator chooses a fresh retry path.
    try:
        with Store(case_path, read_only=True) as store:
            record = store.get_decision(decision_id)
            snapshot = store.get_snapshot(inspection["snapshot_digest"])
            cut = _cut(inspection, snapshot)
            if store.case_id != cut["case_id"] or record is None or canonical_bytes(record["action"]) != canonical_bytes(cut["action"]):
                raise ContextCutError("STORE_INVALID", "Source decision changed before copying")
            store.copy_to(destination / "case.rl")
        independent = _inspect_fresh(destination / "case.rl", decision_id)
        if canonical_bytes(independent) != canonical_bytes(inspection):
            raise ContextCutError("STORE_INVALID", "Staged decision differs from source inspection")
        _write_new(destination / "cut.json", canonical_bytes(cut))
        _write_new(destination / "cuts.csv", _csv_bytes(cut))
        _write_new(destination / "cut.md", _markdown_bytes(cut))
        manifest = {"schema_version": "context-cut.packet/v1", **{key: cut[key] for key in BINDINGS},
                    "files": {name: _file_hash(destination / name) for name in PAYLOADS}}
        # Validate every payload before the completion marker is published last.
        try:
            _verify_payloads(destination, manifest, published=False)
        except ContextCutError as error:
            raise ContextCutError("ENGINE_ERROR", "Generated packet failed its export-side verification", {"cause": error.as_dict()}) from error
        _write_new(destination / "manifest.json", canonical_bytes(manifest))
        verify_packet(destination)
    except ContextCutError as error:
        status = "ENGINE_ERROR" if error.status == "INVALID_INPUT" else error.status
        raise ContextCutError(status, error.message,
                              {"incomplete_destination": str(destination), "cause": error.details}) from error
    except OSError as error:
        raise ContextCutError("ENGINE_ERROR", "Packet staging failed", {"incomplete_destination": str(destination), "reason": str(error)}) from error
    return {"status": "PACKET_EXPORTED", "data": {"packet_directory": str(destination),
            **{key: cut[key] for key in BINDINGS}, "files": manifest["files"], "fresh_inspection": True}}


def _verify_payloads(directory, manifest, *, published):
    _object(manifest, ("schema_version", *BINDINGS, "files"), "manifest")
    _require(manifest["schema_version"] == "context-cut.packet/v1", "Unknown packet version")
    _object(manifest["files"], PAYLOADS, "payload inventory")
    expected = set(PAYLOADS) | ({"manifest.json"} if published else set())
    try:
        _require({item.name for item in directory.iterdir()} == expected, "Packet has missing or unexpected files")
        for name in expected:
            info = (directory / name).lstat()
            _require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), f"Not a regular packet file: {name}")
    except OSError as error:
        raise ContextCutError("INVALID_INPUT", f"Cannot list packet: {error}") from error
    contents = {}
    for name in PAYLOADS:
        entry = manifest["files"][name]
        _object(entry, ("size_bytes", "sha256"), "file digest")
        maximum = MAX_PACKET_CASE_BYTES if name == "case.rl" else MAX_PACKET_TEXT_BYTES
        _integer(entry["size_bytes"], 0, maximum)
        _require((directory / name).stat().st_size == entry["size_bytes"], f"Payload length mismatch: {name}")
        _require(isinstance(entry["sha256"], str) and _HEX.fullmatch(entry["sha256"]), "Malformed payload hash")
        if name == "case.rl":
            actual = _file_hash(directory / name)
        else:
            contents[name] = read_regular_bytes(directory / name, max_bytes=MAX_PACKET_TEXT_BYTES)
            actual = {"size_bytes": len(contents[name]), "sha256": hashlib.sha256(contents[name]).hexdigest()}
        _require(actual == entry, f"Payload digest/length mismatch: {name}")
    cut = loads_json(contents["cut.json"], max_bytes=MAX_PACKET_TEXT_BYTES)
    _validate_cut(cut)
    _require(contents["cut.json"] == canonical_bytes(cut), "cut.json is not canonical")
    _require(all(manifest[key] == cut[key] for key in BINDINGS), "Manifest/cut binding mismatch")
    _require(contents["cuts.csv"] == _csv_bytes(cut), "CSV does not reproduce the cut")
    _require(contents["cut.md"] == _markdown_bytes(cut), "Markdown does not reproduce the cut")


def verify_packet(packet_directory):
    # Deliberately imports neither Store nor Relate. Physical consistency only.
    directory = _directory(packet_directory)
    manifest = loads_json(read_regular_bytes(directory / "manifest.json"))
    _verify_payloads(directory, manifest, published=True)
    return {"status": "PACKET_VALID", "data": {"packet_directory": str(directory),
            **{key: manifest[key] for key in BINDINGS}, "files": manifest["files"], "semantic_inspection": False}}
