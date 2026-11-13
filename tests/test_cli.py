from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
from importlib.resources import files
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from context_cut.canonical import canonical_bytes
from context_cut.errors import ContextCutError

PROJECT = Path(__file__).resolve().parents[1]
TEMP_ROOT = PROJECT / ".runtime" / "tmp"


def fixture(name):
    return json.loads(files("context_cut").joinpath("fixtures", name).read_text("utf-8"))


class CliTestCase(unittest.TestCase):
    def setUp(self):
        TEMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="cli-tests-", dir=TEMP_ROOT)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def save_json(self, name, value):
        path = self.root / name
        path.write_bytes(canonical_bytes(value))
        return path

    def invoke(self, *arguments, code=0, status=None):
        environment = {**os.environ, "TMPDIR": str(TEMP_ROOT), "PYTHONDONTWRITEBYTECODE": "1"}
        completed = subprocess.run([sys.executable, "-I", "-B", "-m", "context_cut", *map(str, arguments)],
                                   cwd=PROJECT, env=environment, capture_output=True, timeout=60, check=False)
        self.assertEqual(completed.returncode, code, completed.stderr.decode("utf-8", "replace") + completed.stdout.decode("utf-8", "replace"))
        self.assertEqual(len(completed.stdout.splitlines()), 1, completed.stdout)
        result = json.loads(completed.stdout)
        self.assertEqual(set(result), {"schema_version", "ok", "status", "data", "errors"})
        self.assertEqual(result["schema_version"], "context-cut.cli/v1")
        self.assertIs(type(result["ok"]), bool)
        self.assertIsInstance(result["data"], dict)
        self.assertIsInstance(result["errors"], list)
        if result["ok"]:
            self.assertEqual(result["errors"], [])
        else:
            self.assertTrue(result["errors"])
            self.assertEqual(result["errors"][0]["code"], result["status"])
        if status is not None:
            self.assertEqual(result["status"], status, result)
        return result


class ProtocolTests(CliTestCase):
    def test_help_and_all_command_help_are_json(self):
        self.invoke("--help", status="HELP")
        for command in ("import", "check", "options", "plan", "decide", "export", "inspect", "verify-packet", "demo"):
            with self.subTest(command=command):
                self.invoke(command, "--help", status="HELP")

    def test_argument_failures_are_structured(self):
        cases = [(), ("unknown",), ("plan", "--case", "x", "--request"),
                 ("plan", "--case", "x", "--request", "x", "--extra", "x"),
                 ("plan", "--ca", "x", "--request", "x"),
                 ("demo", "--fixture", "unknown"),
                 ("decide", "--case", "x", "--proposal", "x", "--plan-id", "sha256:" + "a" * 64,
                  "--decision", "approve", "--action-id", "a", "--actor", "fixture_editor"),
                 ("decide", "--case", "x", "--proposal", "x", "--plan-id", "bad",
                  "--decision", "accept", "--action-id", "a", "--actor", "fixture_editor"),
                 ("decide", "--case", "x", "--proposal", "x", "--plan-id", "sha256:" + "a" * 64,
                  "--decision", "accept", "--action-id", "../bad", "--actor", "fixture_editor"),
                 ("decide", "--case", "x", "--proposal", "x", "--plan-id", "sha256:" + "a" * 64,
                  "--decision", "accept", "--action-id", "a", "--actor", "")]
        for arguments in cases:
            with self.subTest(arguments=arguments):
                result = self.invoke(*arguments, code=2, status="INVALID_INPUT")
                self.assertFalse(result["ok"])

    def test_input_parser_refuses_duplicate_nonfinite_surrogate_and_symlink(self):
        for text in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":"\\ud800"}', '[]'):
            path = self.root / "bad.json"
            path.write_text(text, encoding="utf-8")
            self.invoke("import", "--input", path, "--case", self.root / "bad.rl", code=2, status="INVALID_INPUT")
            self.assertFalse((self.root / "bad.rl").exists())
        source = self.save_json("section.json", fixture("power-bank.json"))
        link = self.root / "link.json"
        link.symlink_to(source)
        self.invoke("import", "--input", link, "--case", self.root / "bad.rl", code=2, status="INVALID_INPUT")

    def test_interrupt_and_unexpected_failure_are_not_infeasible(self):
        from context_cut.cli import main
        for failure, code, status in ((KeyboardInterrupt(), 130, "INTERRUPTED"), (RuntimeError("injected failure"), 6, "ENGINE_ERROR")):
            output = io.StringIO()
            errors = io.StringIO()
            with patch("context_cut.cli._dispatch", side_effect=failure), redirect_stdout(output), redirect_stderr(errors):
                actual = main(["demo", "--fixture", "power-bank"])
            self.assertEqual(actual, code)
            response = json.loads(output.getvalue())
            self.assertEqual(response["status"], status)
            self.assertFalse(response["ok"])
            self.assertNotIn("INFEASIBLE", output.getvalue())


class PacketConsistencyTests(CliTestCase):
    """These intentionally use inert bytes for case.rl, not a mocked database.

    Physical verification must not claim to interpret these bytes as a graph.
    IntegrationTests separately exercise native semantic inspection.
    """
    def setUp(self):
        super().setUp()
        from context_cut.export import _cut, _csv_bytes, _markdown_bytes
        proposal = fixture("power-bank-proposals.json")[1]
        inspection = {"case_id": "power_bank_case", "decision_id": "review_001", "decision": "accept",
                      "actor_label": "fixture_editor", "reason": "Owned synthetic packet consistency test.",
                      "recorded_at": "2026-11-12T00:00:00.000000Z", "proposal": proposal,
                      "snapshot_digest": proposal["request"]["snapshot_digest"],
                      "request_digest": proposal["request_digest"], "plan_id": proposal["plan_id"]}
        self.cut = _cut(inspection, fixture("power-bank.json"))
        self.packet = self.root / "packet"
        self.packet.mkdir()
        (self.packet / "case.rl").write_bytes(b"inert bytes: physical consistency only, not a native database\n")
        (self.packet / "cut.json").write_bytes(canonical_bytes(self.cut))
        (self.packet / "cuts.csv").write_bytes(_csv_bytes(self.cut))
        (self.packet / "cut.md").write_bytes(_markdown_bytes(self.cut))
        self.manifest = {"schema_version": "context-cut.packet/v1",
                         **{key: inspection[key] for key in ("case_id", "decision_id", "snapshot_digest", "request_digest", "plan_id")},
                         "files": {}}
        self.rehash()

    def rehash(self):
        for name in ("case.rl", "cut.json", "cuts.csv", "cut.md"):
            content = (self.packet / name).read_bytes()
            self.manifest["files"][name] = {"size_bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        self.write_manifest()

    def write_manifest(self):
        (self.packet / "manifest.json").write_bytes(canonical_bytes(self.manifest))

    def test_verification_is_engine_free_and_explicitly_consistency_only(self):
        result = self.invoke("verify-packet", "--packet", self.packet, status="PACKET_VALID")
        self.assertIs(result["data"]["semantic_inspection"], False)
        script = ("import json,sys; from context_cut.export import verify_packet; "
                  "result=verify_packet(sys.argv[1]); "
                  "assert not any(k=='relate' or k.startswith('relate.') for k in sys.modules); "
                  "print(json.dumps(result))")
        completed = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(self.packet)],
                                   cwd=PROJECT, capture_output=True, timeout=15, check=False)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["status"], "PACKET_VALID")

    def test_each_payload_hash_is_checked(self):
        for name in ("case.rl", "cut.json", "cuts.csv", "cut.md"):
            with self.subTest(name=name):
                path = self.packet / name
                original = path.read_bytes()
                path.write_bytes(original + b"tampered")
                self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
                path.write_bytes(original)

    def test_extra_missing_nonregular_and_symlink_files_are_refused(self):
        extra = self.packet / "extra.txt"
        extra.write_text("extra", encoding="utf-8")
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
        extra.unlink()
        path = self.packet / "cuts.csv"
        original = path.read_bytes()
        path.unlink()
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
        path.mkdir()
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
        path.rmdir()
        target = self.root / "outside.csv"
        target.write_bytes(original)
        path.symlink_to(target)
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
        path.unlink()
        os.mkfifo(path)
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
        path.unlink()
        path.write_bytes(original)
        alias = self.root / "packet-link"
        alias.symlink_to(self.packet, target_is_directory=True)
        self.invoke("verify-packet", "--packet", alias, code=2, status="INVALID_INPUT")
        manifest = self.packet / "manifest.json"
        stored = self.root / "manifest-copy.json"
        manifest.rename(stored)
        manifest.symlink_to(stored)
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")

    def test_manifest_is_strict_and_cross_bound(self):
        original = deepcopy(self.manifest)
        for mutate in (lambda m: m.update(extra=True),
                       lambda m: m.update(decision_id="different_decision"),
                       lambda m: m["files"].update({"../escape": {"size_bytes": 1, "sha256": "a" * 64}}),
                       lambda m: m["files"]["case.rl"].update(size_bytes=True),
                       lambda m: m["files"]["case.rl"].update(sha256="a")):
            self.manifest = deepcopy(original)
            mutate(self.manifest)
            self.write_manifest()
            self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")

    def test_rehashed_csv_or_markdown_still_must_regenerate(self):
        for name, content in (("cuts.csv", b"cut_position,source_id\n=1+1,wrong\n"), ("cut.md", b"# Replaced transcript\n")):
            path = self.packet / name
            original = path.read_bytes()
            path.write_bytes(content)
            self.rehash()
            self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")
            path.write_bytes(original)
            self.rehash()

    def test_rehashed_malformed_or_rebound_cut_is_refused(self):
        original = deepcopy(self.cut)
        for mutate in (lambda c: c.update(extra=True),
                       lambda c: c.update(plan_id="sha256:" + "0" * 64),
                       lambda c: c["action"]["proposal"].update(assembled_text="rewritten words"),
                       lambda c: c["action"].update(decision="reject"),
                       lambda c: c["context"][0].update(bundle_span_ids=["s02", "s08"])):
            cut = deepcopy(original)
            mutate(cut)
            (self.packet / "cut.json").write_bytes(canonical_bytes(cut))
            self.rehash()
            self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")

    def test_incomplete_packet_never_verifies(self):
        (self.packet / "manifest.json").unlink()
        self.invoke("verify-packet", "--packet", self.packet, code=2, status="INVALID_INPUT")

    def test_markdown_fences_cannot_be_closed_by_original_text(self):
        from context_cut.export import _preformatted
        text = "Original\n```\n<script>alert('x')</script>\n``````\n# not a heading"
        block = _preformatted(text)
        self.assertEqual(block.splitlines()[0], "`" * 7)
        self.assertEqual(block, "`" * 7 + "\n" + text + "\n" + "`" * 7 + "\n")
        csv_text = (self.packet / "cuts.csv").read_text("utf-8")
        self.assertNotIn("Acme", csv_text)
        self.assertEqual(csv_text.splitlines()[0], "cut_position,source_id,span_id,source_in_ms,source_out_ms,duration_ms")


class IntegrationTests(CliTestCase):
    def setUp(self):
        super().setUp()
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.case = self.workspace / "power_bank_case.rl"
        self.section = self.save_json("section.json", fixture("power-bank.json"))
        self.requests = fixture("power-bank-requests.json")
        self.request = self.save_json("request.json", self.requests[1])
        self.imported = self.invoke("import", "--input", self.section, "--case", self.case, status="SNAPSHOT_IMPORTED")

    def accept(self, *, decision="accept", action_id="review_001", actor="fixture_editor", reason=""):
        proposal = fixture("power-bank-proposals.json")[1]
        self.proposal_path = self.save_json("proposal.json", proposal)
        return self.invoke("decide", "--case", self.case, "--proposal", self.proposal_path,
                           "--plan-id", proposal["plan_id"], "--decision", decision,
                           "--action-id", action_id, "--actor", actor, "--reason", reason)

    def test_idempotent_import_and_fresh_process_reads(self):
        expected = fixture("power-bank-golden.json")["snapshot_digest"]
        self.assertEqual(self.imported["data"]["snapshot_digest"], expected)
        self.assertIs(self.imported["data"]["created"], True)
        repeated = self.invoke("import", "--input", self.section, "--case", self.case, status="SNAPSHOT_IMPORTED")
        self.assertIs(repeated["data"]["created"], False)
        self.assertEqual(repeated["data"]["snapshot_digest"], expected)
        before = self.case.read_bytes()
        checked = self.invoke("check", "--case", self.case, "--request", self.request, code=3, status="CONSTRAINTS_UNMET")
        self.assertIs(checked["ok"], True)
        self.assertEqual(checked["data"]["duration_ms"], 17000)
        self.assertEqual(checked["data"]["unmet_occurrences"][0]["occurrence_id"], "battery_claim")
        options = self.invoke("options", "--case", self.case, "--request", self.request, status="CONTEXT_OPTIONS")
        self.assertEqual({item["occurrence_id"] for item in options["data"]["occurrences"]}, {"battery_claim", "warranty_claim"})
        self.assertEqual(self.case.read_bytes(), before)

    def test_all_golden_outcomes_and_plan_writes_nothing(self):
        before = {path.name: path.read_bytes() for path in self.workspace.iterdir() if path.is_file()}
        expected_proposals = fixture("power-bank-proposals.json")
        golden = fixture("power-bank-golden.json")
        for index, (request, expected) in enumerate(zip(self.requests, golden["cases"])):
            path = self.save_json("request.json", request)
            result = self.invoke("plan", "--case", self.case, "--request", path,
                                 code=3 if expected["status"] == "INFEASIBLE" else 0, status=expected["status"])
            self.assertTrue(result["ok"])
            data = result["data"]
            self.assertEqual(data["request_digest"], expected["request_digest"])
            search = data["search"]
            self.assertEqual(search["universe_subsets"], 512)
            self.assertEqual(search["focal_candidates_evaluated"], 256)
            self.assertEqual(search["context_valid_count"], 28)
            self.assertEqual(search["feasible_count"], expected["feasible_count"])
            self.assertEqual(search["minimum_context_valid_duration_ms"], 18000)
            self.assertIs(search["complete"], True)
            if index < 2:
                self.assertEqual(data["proposals"][0], expected_proposals[index])
                self.assertEqual(data["proposals"][0]["plan_id"], expected["best_plan_id"])
                self.assertIsNone(data["infeasibility_reason"])
            else:
                self.assertEqual(data["proposals"], [])
                self.assertEqual(data["infeasibility_reason"], "BUDGET_TOO_SMALL")
        after = {path.name: path.read_bytes() for path in self.workspace.iterdir() if path.is_file()}
        self.assertEqual(after, before)

    def test_passing_check_invalid_request_and_pending_review_exit_codes(self):
        good = {**self.requests[1], "original_span_ids": ["s02", "s07", "s08"]}
        self.invoke("check", "--case", self.case, "--request", self.save_json("good.json", good), status="CONSTRAINTS_SATISFIED")
        invalid = {**self.requests[1], "original_span_ids": ["s05"]}
        self.invoke("check", "--case", self.case, "--request", self.save_json("invalid.json", invalid), code=2, status="INVALID_INPUT")
        pending = fixture("power-bank.json")
        pending["review"]["revision"] = "pending_revision"
        pending["spans"][8]["review_state"] = "pending"
        imported = self.invoke("import", "--case", self.case, "--input", self.save_json("pending.json", pending))
        request = {**self.requests[1], "snapshot_digest": imported["data"]["snapshot_digest"]}
        self.invoke("plan", "--case", self.case, "--request", self.save_json("pending-request.json", request), code=4, status="REVIEW_REQUIRED")

    def test_no_context_is_distinct_from_insufficient_budget(self):
        document = fixture("power-bank.json")
        document["bundles"] = [item for item in document["bundles"] if item["occurrence_id"] != "battery_claim"]
        document["review"]["revision"] = "no_battery_context"
        imported = self.invoke("import", "--case", self.case, "--input", self.save_json("no-context.json", document))
        request = {**self.requests[0], "snapshot_digest": imported["data"]["snapshot_digest"]}
        result = self.invoke("plan", "--case", self.case, "--request", self.save_json("no-context-request.json", request), code=3, status="INFEASIBLE")
        self.assertEqual(result["data"]["infeasibility_reason"], "NO_CONTEXT_VALID_SELECTION")
        self.assertIsNone(result["data"]["search"]["minimum_context_valid_duration_ms"])

    def test_operator_decision_retry_binding_conflict_and_proposal_shape(self):
        first = self.accept()
        self.assertEqual(first["status"], "DECISION_RECORDED")
        second = self.accept()
        self.assertEqual(second["status"], "DECISION_EXISTS")
        self.assertEqual(first["data"], second["data"])
        self.assertEqual(first["data"]["decision_id"], "review_001")
        proposal = fixture("power-bank-proposals.json")[1]
        self.invoke("decide", "--case", self.case, "--proposal", self.proposal_path, "--plan-id", proposal["plan_id"],
                    "--decision", "accept", "--action-id", "review_001", "--actor", "other_editor", code=5, status="BINDING_CONFLICT")
        bad = deepcopy(proposal)
        bad["request"]["budget_ms"] = 24000
        path = self.save_json("changed-proposal.json", bad)
        self.invoke("decide", "--case", self.case, "--proposal", path, "--plan-id", proposal["plan_id"],
                    "--decision", "accept", "--action-id", "review_002", "--actor", "fixture_editor", code=5, status="BINDING_CONFLICT")
        response = self.invoke("plan", "--case", self.case, "--request", self.request)
        path = self.save_json("whole-response.json", response)
        self.invoke("decide", "--case", self.case, "--proposal", path, "--plan-id", proposal["plan_id"],
                    "--decision", "accept", "--action-id", "review_003", "--actor", "fixture_editor", code=5, status="BINDING_CONFLICT")

    def test_rejection_cannot_be_exported(self):
        self.accept(decision="reject")
        self.invoke("inspect", "--case", self.case, "--decision-id", "review_001", status="DECISION_VALID")
        output = self.root / "rejected-packet"
        self.invoke("export", "--case", self.case, "--decision-id", "review_001", "--out", output, code=5, status="BINDING_CONFLICT")
        self.assertFalse(output.exists())

    def test_export_relocation_no_overwrite_and_independent_inspection(self):
        accepted = self.accept(reason="Use the compact reviewer-approved route.")
        output = self.root / "packet"
        exported = self.invoke("export", "--case", self.case, "--decision-id", "review_001", "--out", output, status="PACKET_EXPORTED")
        self.assertIs(exported["data"]["fresh_inspection"], True)
        self.assertEqual({item.name for item in output.iterdir()}, {"case.rl", "cut.json", "cuts.csv", "cut.md", "manifest.json"})
        before = {item.name: item.read_bytes() for item in output.iterdir()}
        self.invoke("export", "--case", self.case, "--decision-id", "review_001", "--out", output, code=2, status="INVALID_INPUT")
        self.assertEqual(before, {item.name: item.read_bytes() for item in output.iterdir()})
        self.invoke("verify-packet", "--packet", output, status="PACKET_VALID")
        relocated = self.root / "relocated"
        shutil.copytree(output, relocated)
        for path in (self.case, self.section, self.request, self.proposal_path):
            path.unlink()
        inspected = self.invoke("inspect", "--case", relocated / "case.rl", "--decision-id", "review_001", status="DECISION_VALID")
        self.assertEqual(inspected["data"], accepted["data"])
        cut = json.loads((relocated / "cut.json").read_bytes())
        self.assertEqual(cut["action"]["proposal"], inspected["data"]["proposal"])
        self.invoke("verify-packet", "--packet", relocated, status="PACKET_VALID")

    def test_incomplete_export_preserves_decision_and_requires_fresh_destination(self):
        from context_cut import export
        self.accept()
        output = self.root / "interrupted-packet"
        write = export._write_new

        def fail_markdown(path, content):
            if path.name == "cut.md":
                raise OSError("injected staging failure")
            return write(path, content)

        with patch("context_cut.export._write_new", side_effect=fail_markdown):
            with self.assertRaises(ContextCutError) as raised:
                export.export_packet(self.case, "review_001", output)
        self.assertEqual(raised.exception.status, "ENGINE_ERROR")
        self.assertTrue(output.is_dir())
        self.assertFalse((output / "manifest.json").exists())
        self.invoke("verify-packet", "--packet", output, code=2, status="INVALID_INPUT")
        self.invoke("inspect", "--case", self.case, "--decision-id", "review_001", status="DECISION_VALID")
        self.invoke("export", "--case", self.case, "--decision-id", "review_001", "--out", output, code=2, status="INVALID_INPUT")
        self.invoke("export", "--case", self.case, "--decision-id", "review_001", "--out", self.root / "retry-packet", status="PACKET_EXPORTED")

    def test_graph_tampering_is_store_failure_not_infeasible(self):
        import relate
        self.accept()
        database = relate.Database(str(self.case))
        try:
            database.execute("MATCH (s:Span) WHERE s.key = $key SET s.text = $text",
                             {"key": self.imported["data"]["snapshot_digest"] + ":span:s02", "text": "Changed graph text"})
        finally:
            database.close()
        self.invoke("plan", "--case", self.case, "--request", self.request, code=6, status="STORE_INVALID")
        self.invoke("inspect", "--case", self.case, "--decision-id", "review_001", code=6, status="STORE_INVALID")

    def test_restricted_tool_aliases_preserve_domain_results(self):
        from context_cut import tools
        self.assertEqual(tools.__all__, ["check_cut", "read_context_options", "plan_repair"])
        checked = tools.check_cut(self.workspace, "power_bank_case", self.requests[1])
        self.assertTrue(checked["ok"])
        self.assertEqual(checked["status"], "CONSTRAINTS_UNMET")
        self.assertEqual(tools.read_context_options(self.workspace, "power_bank_case", self.requests[1])["status"], "CONTEXT_OPTIONS")
        infeasible = tools.plan_repair(self.workspace, "power_bank_case", self.requests[2])
        self.assertTrue(infeasible["ok"])
        self.assertEqual(infeasible["status"], "INFEASIBLE")
        for case_id in ("../power_bank_case", str(self.case), "power_bank_case.rl", ""):
            response = tools.plan_repair(self.workspace, case_id, self.requests[1])
            self.assertFalse(response["ok"])
            self.assertEqual(response["status"], "INVALID_INPUT")
        alias = self.workspace / "linked_case.rl"
        alias.symlink_to(self.case)
        self.assertEqual(tools.check_cut(self.workspace, "linked_case", self.requests[1])["status"], "INVALID_INPUT")
        root_alias = self.root / "linked-workspace"
        root_alias.symlink_to(self.workspace, target_is_directory=True)
        self.assertEqual(tools.check_cut(root_alias, "power_bank_case", self.requests[1])["status"], "INVALID_INPUT")
        shutil.copyfile(self.case, self.workspace / "wrong_case.rl")
        self.assertEqual(tools.check_cut(self.workspace, "wrong_case", self.requests[1])["status"], "BINDING_CONFLICT")

    def test_scripted_offline_demo_is_live_execution_not_prepared_output(self):
        output = self.root / "demo"
        result = self.invoke("demo", "--fixture", "power-bank", "--out", output, status="DEMO_COMPLETED")
        data = result["data"]
        self.assertEqual(data["mode"], "scripted-offline")
        self.assertFalse(data["model_used"])
        self.assertFalse(data["network_used"])
        self.assertEqual(data["steps"]["check_original"]["status"], "CONSTRAINTS_UNMET")
        self.assertEqual(data["steps"]["plan_17000"]["status"], "INFEASIBLE")
        self.assertEqual(data["steps"]["decision"]["data"]["decision_id"], "demo_compact")
        self.assertEqual(data["steps"]["inspect"]["data"]["proposal"]["selected_span_ids"], ["s02", "s07", "s08"])
        self.invoke("verify-packet", "--packet", output / "packet", status="PACKET_VALID")
        self.invoke("demo", "--fixture", "power-bank", "--out", output, code=2, status="INVALID_INPUT")


if __name__ == "__main__":
    unittest.main()
