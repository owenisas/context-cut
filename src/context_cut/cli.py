"""One JSON envelope per invocation; all operator writes are explicit commands."""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import tempfile
from importlib import resources
from pathlib import Path

from .errors import ContextCutError, envelope, error_envelope, exit_code
from .io import loads_json, read_json

_ID = re.compile(r"[a-z][a-z0-9_]{0,47}\Z")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")


class _HelpRequested(Exception):
    def __init__(self, text):
        self.text = text


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise ContextCutError("INVALID_INPUT", f"Invalid CLI arguments: {message}",
                              {"usage": self.format_usage().strip()})

    def print_help(self, file=None):
        raise _HelpRequested(self.format_help())

    def exit(self, status=0, message=None):
        if status:
            self.error(message or "Argument parsing failed")
        raise _HelpRequested(message or self.format_help())


def _identifier(value):
    if not isinstance(value, str) or _ID.fullmatch(value) is None:
        raise argparse.ArgumentTypeError("expected [a-z][a-z0-9_]{0,47}")
    return value


def _digest(value):
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise argparse.ArgumentTypeError("expected sha256: followed by 64 lowercase hexadecimal digits")
    return value


def _parser():
    parser = _Parser(prog="context-cut", description="Offline reviewer-constrained cut planning. No model, video or publication.")
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="Validate and append an immutable snapshot")
    importer.add_argument("--input", required=True)
    importer.add_argument("--case", required=True)
    for command in ("check", "options", "plan"):
        operation = commands.add_parser(command, help=f"Read-only {command} under an exact request")
        operation.add_argument("--case", required=True)
        operation.add_argument("--request", required=True)
    decide = commands.add_parser("decide", help="Operator-only decision; recomputes an individual proposal")
    decide.add_argument("--case", required=True)
    decide.add_argument("--proposal", required=True)
    decide.add_argument("--plan-id", required=True, type=_digest)
    decide.add_argument("--decision", choices=("accept", "reject"), required=True)
    decide.add_argument("--action-id", required=True, type=_identifier)
    decide.add_argument("--actor", required=True, type=_identifier)
    decide.add_argument("--reason", default="")
    exporter = commands.add_parser("export", help="Export an accepted decision into a fresh directory")
    exporter.add_argument("--case", required=True)
    exporter.add_argument("--decision-id", required=True, type=_identifier)
    exporter.add_argument("--out", required=True)
    inspector = commands.add_parser("inspect", help="Recompute persisted decision from its graph")
    inspector.add_argument("--case", required=True)
    inspector.add_argument("--decision-id", required=True, type=_identifier)
    verifier = commands.add_parser("verify-packet", help="Check file consistency without opening Relate")
    verifier.add_argument("--packet", required=True)
    demo = commands.add_parser("demo", help="Scripted synthetic reference run; no model or network")
    demo.add_argument("--fixture", choices=("power-bank",), required=True)
    demo.add_argument("--out", help="New output directory (default: a new context-cut-demo-* in the current directory)")
    return parser


def _request_digest(request):
    if not isinstance(request, dict) or not isinstance(request.get("snapshot_digest"), str) or _DIGEST.fullmatch(request["snapshot_digest"]) is None:
        raise ContextCutError("INVALID_INPUT", "Request must identify an exact snapshot_digest")
    return request["snapshot_digest"]


def _read_operation(case_path, request, command):
    from .store import Store
    from .evaluate import check_cut, read_context_options
    from .planner import plan_repair

    snapshot_digest = _request_digest(request)
    with Store(case_path, read_only=True) as store:
        snapshot = store.get_snapshot(snapshot_digest)
        operation = {"check": check_cut, "options": read_context_options, "plan": plan_repair}[command]
        return operation(snapshot, request)


def _fixture(name):
    return loads_json(resources.files("context_cut").joinpath("fixtures", name).read_bytes())


def _demo(output_directory):
    from .decisions import record_decision
    from .export import _directory, _reserve_directory, _inspect_fresh, export_packet, verify_packet
    from .model import normalize_input
    from .store import Store

    # The demo itself is an operator command operating only on this owned synthetic case.
    if output_directory is None:
        parent = _directory(Path.cwd())
        root = Path(tempfile.mkdtemp(prefix="context-cut-demo-", dir=parent))
    else:
        root = _reserve_directory(output_directory)
    try:
        workspace = root / "workspace"
        workspace.mkdir(mode=0o700)
        snapshot = normalize_input(_fixture("power-bank.json"))
        case_path = workspace / f"{snapshot['case_id']}.rl"
        with Store(case_path, read_only=False, allow_empty=True) as store:
            imported = store.import_snapshot(snapshot)
        requests = _fixture("power-bank-requests.json")
        golden = _fixture("power-bank-golden.json")
        steps = {"import": imported,
                 "check_original": _read_operation(case_path, requests[0], "check"),
                 "options": _read_operation(case_path, requests[0], "options")}
        for request, expected in zip(requests, golden["cases"]):
            planned = _read_operation(case_path, request, "plan")
            steps[f"plan_{request['budget_ms']}"] = planned
            data = planned["data"]
            if (planned["status"] != expected["status"] or data["request_digest"] != expected["request_digest"]
                    or data["search"]["complete"] is not True
                    or data["search"]["minimum_context_valid_duration_ms"] != expected["minimum_context_valid_duration_ms"]
                    or data["search"]["feasible_count"] != expected["feasible_count"]
                    or (data["proposals"][0]["plan_id"] if data["proposals"] else None) != expected["best_plan_id"]):
                raise ContextCutError("ENGINE_ERROR", "Runtime demo did not reproduce the packaged golden case",
                                      {"budget_ms": request["budget_ms"]})
        if steps["check_original"]["status"] != "CONSTRAINTS_UNMET":
            raise ContextCutError("ENGINE_ERROR", "The original demo selection must fail its context constraints")
        compact = steps["plan_25000"]["data"]["proposals"][0]
        steps["decision"] = record_decision(case_path, compact, compact["plan_id"], "accept", "demo_compact",
                                             "fixture_operator", "Scripted synthetic fixture acceptance; no model.")
        steps["export"] = export_packet(case_path, "demo_compact", root / "packet")
        steps["inspect"] = {"status": "DECISION_VALID", "data": _inspect_fresh(root / "packet" / "case.rl", "demo_compact")}
        steps["verify_packet"] = verify_packet(root / "packet")
    except ContextCutError as error:
        raise ContextCutError(error.status, error.message, {"demo_directory": str(root), "cause": error.details}) from error
    return {"status": "DEMO_COMPLETED", "data": {"mode": "scripted-offline", "fixture": "power-bank",
            "model_used": False, "network_used": False, "output_directory": str(root), "case_path": str(case_path),
            "steps": steps, "limits": "Synthetic reviewed constraints only; no truth, video or publication claim."}}


def _dispatch(args):
    if args.command == "import":
        from .model import normalize_input
        from .store import Store

        snapshot = normalize_input(read_json(args.input))
        with Store(args.case, read_only=False, allow_empty=True) as store:
            return store.import_snapshot(snapshot)
    if args.command in ("check", "options", "plan"):
        return _read_operation(args.case, read_json(args.request), args.command)
    if args.command == "decide":
        from .decisions import record_decision

        if len(args.reason) > 4096:
            raise ContextCutError("INVALID_INPUT", "Operator reason exceeds 4096 characters")
        try:
            args.reason.encode("utf-8", errors="strict")
        except UnicodeError as error:
            raise ContextCutError("INVALID_INPUT", "Operator reason contains invalid Unicode") from error
        return record_decision(args.case, read_json(args.proposal), args.plan_id, args.decision, args.action_id, args.actor, args.reason)
    if args.command == "inspect":
        from .decisions import inspect_decision

        return inspect_decision(args.case, args.decision_id)
    if args.command == "export":
        from .export import export_packet

        return export_packet(args.case, args.decision_id, args.out)
    if args.command == "verify-packet":
        from .export import verify_packet

        return verify_packet(args.packet)
    if args.command == "demo":
        return _demo(args.out)
    raise ContextCutError("INVALID_INPUT", "Unknown command")


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        # Any Python/native-wrapper diagnostics belong on stderr, never before the envelope.
        with contextlib.redirect_stdout(sys.stderr):
            result = _dispatch(args)
        response = envelope(result)
    except _HelpRequested as help_requested:
        response = envelope({"status": "HELP", "data": {"usage": help_requested.text}})
    except KeyboardInterrupt:
        response = error_envelope(ContextCutError("INTERRUPTED", "Operation interrupted; no feasibility conclusion is implied"))
    except ContextCutError as error:
        response = error_envelope(error)
    except Exception as error:
        # Never translate a failed engine/search/staging operation into INFEASIBLE.
        print(f"context-cut: {type(error).__name__}: {str(error)[:1024]}", file=sys.stderr)
        response = error_envelope(ContextCutError("ENGINE_ERROR", "Operation failed; no feasibility conclusion is available"))
    sys.stdout.write(json.dumps(response, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
    return exit_code(response["status"])
