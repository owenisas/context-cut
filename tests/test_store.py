from __future__ import annotations

from copy import deepcopy
from importlib.resources import files
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import relate

from context_cut.canonical import digest
from context_cut.decisions import inspect_decision, record_decision
from context_cut.errors import ContextCutError
from context_cut.io import loads_json, read_json, read_regular_bytes
from context_cut.model import normalize_input
from context_cut.planner import plan_repair
from context_cut.store import Store, node_key


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.case = self.directory / "case.rl"
        self.document = normalize_input(json.loads(files("context_cut").joinpath("fixtures/power-bank.json").read_text()))
        self.snapshot_digest = digest(self.document)
        self.request = {
            "schema_version": "context-cut.request/v1", "snapshot_digest": self.snapshot_digest,
            "original_span_ids": ["s02", "s05", "s06"], "focal_occurrence_id": "battery_claim", "budget_ms": 25000,
        }
        with Store(self.case, read_only=False, allow_empty=True) as store:
            self.first_import = store.import_snapshot(self.document)

    def tearDown(self):
        self.temp.cleanup()

    def proposal(self):
        with Store(self.case) as store:
            result = plan_repair(store.get_snapshot(self.snapshot_digest), self.request)
        return result["data"]["proposals"][0]

    def accept(self, action_id="review_001", **kwargs):
        proposal = self.proposal()
        return record_decision(self.case, proposal, proposal["plan_id"], "accept", action_id, "fixture_editor", **kwargs)

    def assert_status(self, status, fn, *args, **kwargs):
        with self.assertRaises(ContextCutError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.status, status, caught.exception)

    def mutate(self, query, params=None):
        db = relate.Database(str(self.case))
        try:
            db.execute(query, params)
        finally:
            db.close()

    def assert_invalid_store(self):
        with self.assertRaises(ContextCutError) as caught:
            with Store(self.case):
                pass
        self.assertEqual(caught.exception.status, "STORE_INVALID", caught.exception)

    def test_regular_single_file_and_graph_roundtrip(self):
        self.assertTrue(self.case.is_file())
        self.assertTrue(self.first_import["data"]["created"])
        with Store(self.case) as store:
            self.assertEqual(store.case_id, "power_bank_case")
            self.assertEqual(store.get_snapshot(self.snapshot_digest), self.document)
            changed = store.get_snapshot(self.snapshot_digest)
            changed["spans"][0]["text"] = "caller mutation"
            self.assertEqual(store.get_snapshot(self.snapshot_digest), self.document)
        db = relate.Database(str(self.case), read_only=True)
        try:
            self.assertEqual(db.execute("MATCH (n:Span) RETURN count(n) AS n").data, [{"n": 9}])
            self.assertEqual(db.execute("MATCH ()-[r:NEEDS]->() RETURN count(r) AS n").data, [{"n": 8}])
        finally:
            db.close()

    def test_idempotent_import_and_new_revision(self):
        second = deepcopy(self.document)
        second["review"]["revision"] = "annotation_v2"
        second["bundles"] = [b for b in second["bundles"] if b["id"] != "battery_compact"]
        second = normalize_input(second)
        with Store(self.case, read_only=False) as store:
            self.assertFalse(store.import_snapshot(self.document)["data"]["created"])
            result = store.import_snapshot(second)
            self.assertTrue(result["data"]["created"])
            self.assertEqual(store.get_snapshot(self.snapshot_digest), self.document)
            self.assertEqual(store.get_snapshot(digest(second)), second)
        with Store(self.case) as store:
            updated_request = {**self.request, "snapshot_digest": digest(second)}
            self.assertNotEqual(plan_repair(store.get_snapshot(digest(second)), updated_request)["data"]["proposals"][0]["selected_span_ids"], ["s02", "s07", "s08"])

    def test_same_local_obligation_id_is_occurrence_scoped(self):
        second = deepcopy(self.document)
        second["review"]["revision"] = "shared_ids"
        for occurrence in second["occurrences"]:
            if occurrence["id"] == "warranty_claim":
                occurrence["obligations"][0]["id"] = "test_scope"
        for bundle in second["bundles"]:
            if bundle["id"] == "warranty_scope":
                bundle["covers"] = ["test_scope"]
        second = normalize_input(second)
        with Store(self.case, read_only=False) as store:
            store.import_snapshot(second)
        with Store(self.case) as store:
            self.assertEqual(store.get_snapshot(digest(second)), second)

    def test_wrong_case_import_is_refused(self):
        second = deepcopy(self.document)
        second["case_id"] = "another_case"
        with Store(self.case, read_only=False) as store:
            self.assert_status("BINDING_CONFLICT", store.import_snapshot, second)

    def test_pending_review_survives_storage(self):
        pending = deepcopy(self.document)
        pending["review"]["revision"] = "pending_review"
        pending["spans"][0]["review_state"] = "pending"
        with Store(self.case, read_only=False) as store:
            result = store.import_snapshot(pending)
        self.assertEqual(result["data"]["readiness"], "pending")
        with Store(self.case) as store:
            r = {**self.request, "snapshot_digest": result["data"]["snapshot_digest"]}
            self.assertEqual(plan_repair(store.get_snapshot(r["snapshot_digest"]), r)["status"], "REVIEW_REQUIRED")

    def test_changed_text_is_detected(self):
        self.mutate("MATCH (n:Span {id:'s01'}) SET n.text='tampered'")
        self.assert_invalid_store()

    def test_unexpected_node_or_property_is_detected(self):
        for query in ("CREATE (:Unexpected {name:'extra'})", "MATCH (n:Span {id:'s01'}) SET n.extra='injected'"):
            with self.subTest(query=query):
                fresh = self.directory / ("extra_node.rl" if "CREATE" in query else "extra_property.rl")
                with Store(fresh, read_only=False, allow_empty=True) as store:
                    store.import_snapshot(self.document)
                db = relate.Database(str(fresh))
                try:
                    db.execute(query)
                finally:
                    db.close()
                with self.assertRaises(ContextCutError) as caught:
                    with Store(fresh):
                        pass
                self.assertEqual(caught.exception.status, "STORE_INVALID")

    def test_bad_bundle_position_is_detected(self):
        self.mutate("MATCH (:Bundle {id:'battery_full'})-[r:NEEDS]->(:Span {id:'s01'}) SET r.position=true")
        self.assert_invalid_store()

    def test_missing_obligation_relationship_is_detected(self):
        self.mutate("MATCH (:Occurrence {id:'warranty_claim'})-[r:REQUIRES]->() DELETE r")
        self.assert_invalid_store()

    def test_extra_cross_snapshot_relationship_is_detected(self):
        other = deepcopy(self.document)
        other["review"]["revision"] = "another_revision"
        with Store(self.case, read_only=False) as store:
            store.import_snapshot(other)
        self.mutate("MATCH (a:Bundle {key:$a}), (b:Span {key:$b}) CREATE (a)-[:NEEDS {position:99}]->(b)", {
            "a": node_key(self.snapshot_digest, "bundle", "battery_full"), "b": node_key(digest(normalize_input(other)), "span", "s01"),
        })
        self.assert_invalid_store()

    def test_failed_import_rolls_back_without_harming_previous_snapshot(self):
        other = deepcopy(self.document)
        other["review"]["revision"] = "failed_revision"
        original = Store._write_projection
        def fail(store, nodes, edges):
            original(store, nodes, edges)
            raise RuntimeError("injected pre-commit failure")
        with patch.object(Store, "_write_projection", fail):
            with Store(self.case, read_only=False) as store:
                self.assert_status("ENGINE_ERROR", store.import_snapshot, other)
        with Store(self.case) as store:
            self.assertEqual(store.get_snapshot(self.snapshot_digest), self.document)
            self.assert_status("BINDING_CONFLICT", store.get_snapshot, digest(normalize_input(other)))

    def test_import_recovers_lost_commit_acknowledgment(self):
        other = deepcopy(self.document)
        other["review"]["revision"] = "committed_revision"
        original = Store._commit
        def commit_then_fail(store):
            original(store)
            raise RuntimeError("lost commit acknowledgement")
        with patch.object(Store, "_commit", commit_then_fail):
            with Store(self.case, read_only=False) as store:
                result = store.import_snapshot(other)
        with Store(self.case) as store:
            self.assertEqual(store.get_snapshot(result["data"]["snapshot_digest"]), normalize_input(other))

    def test_decision_recomputed_and_idempotent(self):
        result = self.accept()
        proposal = self.proposal()
        repeat = record_decision(self.case, proposal, proposal["plan_id"], "accept", "review_001", "fixture_editor")
        self.assertEqual(result["status"], "DECISION_RECORDED")
        self.assertEqual(repeat["status"], "DECISION_EXISTS")
        self.assertEqual(result["data"]["recorded_at"], repeat["data"]["recorded_at"])
        readback = inspect_decision(self.case, "review_001")
        self.assertEqual(readback["data"]["proposal"]["selected_span_ids"], ["s02", "s07", "s08"])
        self.assertEqual(readback["data"]["proposal"], proposal)
        self.assert_status("BINDING_CONFLICT", record_decision, self.case, proposal, proposal["plan_id"], "accept", "review_001", "fixture_editor", "changed reason")

    def test_rejection_is_not_an_acceptance(self):
        proposal = self.proposal()
        result = record_decision(self.case, proposal, proposal["plan_id"], "reject", "reject_001", "fixture_editor")
        self.assertEqual(result["data"]["decision"], "reject")
        self.assertEqual(inspect_decision(self.case, "reject_001")["data"]["decision"], "reject")

    def test_forged_proposal_cannot_be_decided(self):
        proposal = self.proposal()
        forged = deepcopy(proposal)
        forged["spans"][0]["text"] = "invented words"
        with self.assertRaises(ContextCutError):
            record_decision(self.case, forged, forged["plan_id"], "accept", "forged_001", "fixture_editor")
        with Store(self.case) as store:
            self.assertIsNone(store.get_decision("forged_001"))
        self.assert_status("BINDING_CONFLICT", record_decision, self.case, proposal, "sha256:" + "0" * 64, "accept", "wrong_plan", "fixture_editor")

    def test_decision_rolls_back_partial_write(self):
        original = Store._write_projection
        def fail(store, nodes, edges):
            original(store, nodes, edges)
            raise RuntimeError("injected decision write failure")
        proposal = self.proposal()
        with patch.object(Store, "_write_projection", fail):
            self.assert_status("ENGINE_ERROR", record_decision, self.case, proposal, proposal["plan_id"], "accept", "partial_001", "fixture_editor")
        with Store(self.case) as store:
            self.assertIsNone(store.get_decision("partial_001"))
            self.assertEqual(store.get_snapshot(self.snapshot_digest), self.document)

    def test_decision_recovers_lost_commit_acknowledgment(self):
        proposal = self.proposal()
        original = Store._commit
        def commit_then_fail(store):
            original(store)
            raise RuntimeError("lost decision acknowledgement")
        with patch.object(Store, "_commit", commit_then_fail):
            result = record_decision(self.case, proposal, proposal["plan_id"], "accept", "recovered_001", "fixture_editor")
        self.assertEqual(result["status"], "DECISION_EXISTS")
        self.assertEqual(inspect_decision(self.case, "recovered_001")["data"]["proposal"], proposal)

    def test_decision_revalidation_preserves_interruption_and_engine_errors(self):
        self.accept()
        for failure, expected in ((KeyboardInterrupt(), "INTERRUPTED"), (RuntimeError("injected solver failure"), "ENGINE_ERROR")):
            with self.subTest(expected=expected):
                with patch("context_cut.planner._evaluate_selection", side_effect=failure):
                    self.assert_status(expected, inspect_decision, self.case, "review_001")
        self.assertEqual(inspect_decision(self.case, "review_001")["status"], "DECISION_VALID")

    def test_forged_decision_property_is_detected(self):
        self.accept()
        self.mutate("MATCH (n:ReviewDecision) SET n.actor_label='different_actor'")
        self.assert_invalid_store()

    def test_historical_decision_survives_new_annotation_revision(self):
        self.accept()
        other = deepcopy(self.document)
        other["review"]["revision"] = "new_annotation"
        other["bundles"] = []
        with Store(self.case, read_only=False) as store:
            store.import_snapshot(other)
        readback = inspect_decision(self.case, "review_001")
        self.assertEqual(readback["data"]["snapshot_digest"], self.snapshot_digest)

    def test_read_only_copy_and_relocated_inspection(self):
        self.accept()
        relocated = self.directory / "relocated.rl"
        with Store(self.case) as store:
            store.copy_to(relocated)
            self.assert_status("ENGINE_ERROR", store.copy_to, relocated)
        self.case.unlink()
        self.assertEqual(inspect_decision(relocated, "review_001")["data"]["proposal"]["duration_ms"], 18000)

    def test_regular_file_and_writer_ownership_bounds(self):
        link = self.directory / "link.rl"
        link.symlink_to(self.case)
        with self.assertRaises(ContextCutError):
            with Store(link):
                pass
        with Store(self.case, read_only=False):
            with self.assertRaises(ContextCutError):
                with Store(self.case, read_only=False):
                    pass

    def test_decision_argument_bounds(self):
        proposal = self.proposal()
        for actor, reason in (("bad actor", ""), ("fixture_editor", "a" * 4097), ("fixture_editor", "\ud800")):
            with self.subTest(actor=actor, reason_length=len(reason)):
                self.assert_status("INVALID_INPUT", record_decision, self.case, proposal, proposal["plan_id"], "accept", "bounds_001", actor, reason)


class JsonSafetyTests(unittest.TestCase):
    def test_strict_json_parser(self):
        for bad in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e999}', '{"a":"\\ud800"}', b'\xff'):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(ContextCutError) as caught:
                    loads_json(bad)
                self.assertEqual(caught.exception.status, "INVALID_INPUT")
        self.assertEqual(loads_json('{"text":"emoji: \U0001f50d"}'), {"text": "emoji: \U0001f50d"})

    def test_symlink_and_size_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "data.json"
            target.write_text('{"a":1}')
            link = Path(directory) / "link.json"
            link.symlink_to(target)
            self.assertEqual(read_json(target), {"a": 1})
            for fn, args in ((read_json, (link,)), (read_regular_bytes, (Path(directory),))):
                with self.assertRaises(ContextCutError):
                    fn(*args)
            with self.assertRaises(ContextCutError):
                read_regular_bytes(target, max_bytes=2)


if __name__ == "__main__":
    unittest.main()
