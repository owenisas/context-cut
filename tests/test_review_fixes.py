from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from context_cut.errors import ContextCutError
from context_cut.export import _inspect_fresh

from context_cut.canonical import canonical_bytes, digest
from context_cut.decisions import inspect_decision, record_decision
from context_cut.export import export_packet, verify_packet
from context_cut.model import normalize_input
from context_cut.planner import plan_repair
from context_cut.store import Store


class DerivedPacketSizeTests(unittest.TestCase):
    def test_valid_near_limit_input_exports_larger_derived_packet(self):
        document = {
            "schema_version": "context-cut.input/v1", "case_id": "large_case",
            "source": {"id": "large_source", "title": "Owned boundary fixture", "duration_ms": 12000},
            "review": {"reviewer_id": "reviewer", "revision": "v1", "state": "complete"},
            "spans": [], "occurrences": [], "bundles": [],
        }
        for index in range(12):
            span_id = f"s{index:02d}"
            occurrence_ids = [f"c{2 * index + n:02d}" for n in range(2)]
            document["spans"].append({
                "id": span_id, "in_ms": index * 1000, "out_ms": (index + 1) * 1000,
                "text": "\U0001f50d" * 2730, "review_state": "complete", "occurrence_ids": occurrence_ids,
            })
            for occurrence_id in occurrence_ids:
                obligations = [{"id": f"o{n}", "description": "d" * 4000} for n in range(8)]
                document["occurrences"].append({"id": occurrence_id, "span_id": span_id,
                    "summary": "s" * 4000, "review_state": "complete", "obligations": obligations})
                document["bundles"].append({"id": f"b_{occurrence_id}", "occurrence_id": occurrence_id,
                    "covers": [o["id"] for o in obligations], "span_ids": [span_id]})
        self.assertLess(len(canonical_bytes(document)), 1024 * 1024)
        snapshot = normalize_input(document)
        request = {"schema_version": "context-cut.request/v1", "snapshot_digest": digest(snapshot),
                   "original_span_ids": [s["id"] for s in snapshot["spans"]],
                   "focal_occurrence_id": "c00", "budget_ms": 12000}
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            case = directory / "case.rl"
            with Store(case, read_only=False, allow_empty=True) as store:
                store.import_snapshot(snapshot)
            plan = plan_repair(snapshot, request)["data"]["proposals"][0]
            record_decision(case, plan, plan["plan_id"], "accept", "large_review", "fixture_editor")
            result = export_packet(case, "large_review", directory / "packet")
            self.assertEqual(result["status"], "PACKET_EXPORTED")
            self.assertGreater((directory / "packet/cut.json").stat().st_size, 1024 * 1024)
            self.assertEqual(verify_packet(directory / "packet")["status"], "PACKET_VALID")
            copied = inspect_decision(directory / "packet/case.rl", "large_review")
            self.assertEqual(copied["data"]["proposal"]["selected_span_ids"], request["original_span_ids"])
            manifest = json.loads((directory / "packet/manifest.json").read_text())
            self.assertEqual(manifest["files"]["cut.json"]["size_bytes"], (directory / "packet/cut.json").stat().st_size)


class InspectorErrorMappingTests(unittest.TestCase):
    def test_child_operational_failures_are_not_reported_as_corruption(self):
        for status, code, expected in (("ENGINE_ERROR", 6, "ENGINE_ERROR"), ("STORE_INVALID", 6, "STORE_INVALID"),
                                       ("INTERRUPTED", 130, "INTERRUPTED"), ("INVALID_INPUT", 2, "ENGINE_ERROR")):
            with self.subTest(status=status):
                body = {"schema_version": "context-cut.cli/v1", "ok": False, "status": status, "data": {}, "errors": []}
                child = SimpleNamespace(returncode=code, stdout=json.dumps(body).encode(), stderr=b"")
                with patch("context_cut.export.subprocess.run", return_value=child):
                    with self.assertRaises(ContextCutError) as caught:
                        _inspect_fresh(Path("unused.rl"), "fixture_decision")
                self.assertEqual(caught.exception.status, expected)

    def test_signal_interrupt_does_not_require_a_child_envelope(self):
        child = SimpleNamespace(returncode=-2, stdout=b"", stderr=b"")
        with patch("context_cut.export.subprocess.run", return_value=child):
            with self.assertRaises(ContextCutError) as caught:
                _inspect_fresh(Path("unused.rl"), "fixture_decision")
        self.assertEqual(caught.exception.status, "INTERRUPTED")

    def test_malformed_inspector_field_types_are_engine_errors(self):
        for field, bad in (("ok", "true"), ("status", []), ("data", []), ("errors", {})):
            with self.subTest(field=field):
                body = {"schema_version": "context-cut.cli/v1", "ok": True, "status": "DECISION_VALID", "data": {}, "errors": []}
                body[field] = bad
                child = SimpleNamespace(returncode=0, stdout=json.dumps(body).encode(), stderr=b"")
                with patch("context_cut.export.subprocess.run", return_value=child):
                    with self.assertRaises(ContextCutError) as caught:
                        _inspect_fresh(Path("unused.rl"), "fixture_decision")
                self.assertEqual(caught.exception.status, "ENGINE_ERROR")


if __name__ == "__main__":
    unittest.main()
