from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
import os
from pathlib import Path
import re
import stat

import relate

from .canonical import canonical_bytes, digest
from .errors import ContextCutError
from .io import loads_json
from .model import normalize_input, ready

STORE_VERSION = "context-cut.store/v1"
CANONICAL_VERSION = "context-cut.canonical/v1"
MAX_CASE_BYTES = 64 * 1024 * 1024
MAX_NODES = 100_000
MAX_EDGES = 250_000
ID = re.compile(r"[a-z][a-z0-9_]{0,47}\Z")
LABELS = {
    "case": "Case", "snapshot": "Snapshot", "span": "Span",
    "occurrence": "Occurrence", "obligation": "Obligation",
    "bundle": "Bundle", "decision": "ReviewDecision",
}
RELATIONS = {
    "HAS_SNAPSHOT", "HAS_SPAN", "HAS_OCCURRENCE", "HAS_BUNDLE",
    "EXPRESSES", "REQUIRES", "FOR", "COVERS", "NEEDS", "ABOUT",
    "SelectedSpan", "UsedBundle",
}


def node_key(snapshot_digest: str, kind: str, local_id: str) -> str:
    return f"{snapshot_digest}:{kind}:{local_id}"


def obligation_key(snapshot_digest: str, occurrence_id: str, local_id: str) -> str:
    return node_key(snapshot_digest, "obligation", f"{occurrence_id}:{local_id}")


def _invalid(message, details=None):
    raise ContextCutError("STORE_INVALID", message, details)


def _case_node(case_id):
    return {"key": f"case:{case_id}", "kind": "case", "case_id": case_id, "format": STORE_VERSION}


def _snapshot_projection(document):
    d = digest(document)
    sk = node_key(d, "snapshot", "root")
    nodes = [{
        "key": sk, "kind": "snapshot", "digest": d,
        "schema_version": document["schema_version"], "canonical_version": CANONICAL_VERSION,
        "source_id": document["source"]["id"], "source_title": document["source"]["title"],
        "source_duration_ms": document["source"]["duration_ms"],
        "reviewer_id": document["review"]["reviewer_id"], "review_revision": document["review"]["revision"],
        "review_state": document["review"]["state"], "span_count": len(document["spans"]),
        "occurrence_count": len(document["occurrences"]),
        "obligation_count": sum(len(o["obligations"]) for o in document["occurrences"]),
        "bundle_count": len(document["bundles"]),
        "needs_count": sum(len(b["span_ids"]) for b in document["bundles"]),
    }]
    edges = [(f"case:{document['case_id']}", sk, "HAS_SNAPSHOT", {})]
    for index, span in enumerate(document["spans"]):
        key = node_key(d, "span", span["id"])
        nodes.append({"key": key, "kind": "span", "id": span["id"], "source_index": index,
                      "in_ms": span["in_ms"], "out_ms": span["out_ms"],
                      "text": span["text"], "review_state": span["review_state"]})
        edges.append((sk, key, "HAS_SPAN", {}))
        for occurrence_id in span["occurrence_ids"]:
            edges.append((key, node_key(d, "occurrence", occurrence_id), "EXPRESSES", {}))
    for occurrence in document["occurrences"]:
        key = node_key(d, "occurrence", occurrence["id"])
        nodes.append({"key": key, "kind": "occurrence", "id": occurrence["id"],
                      "span_id": occurrence["span_id"], "summary": occurrence["summary"],
                      "review_state": occurrence["review_state"]})
        edges.append((sk, key, "HAS_OCCURRENCE", {}))
        for obligation in occurrence["obligations"]:
            ok = obligation_key(d, occurrence["id"], obligation["id"])
            nodes.append({"key": ok, "kind": "obligation", "id": obligation["id"],
                          "occurrence_id": occurrence["id"], "description": obligation["description"]})
            edges.append((key, ok, "REQUIRES", {}))
    for bundle in document["bundles"]:
        key = node_key(d, "bundle", bundle["id"])
        nodes.append({"key": key, "kind": "bundle", "id": bundle["id"],
                      "occurrence_id": bundle["occurrence_id"]})
        edges.extend([(sk, key, "HAS_BUNDLE", {}),
                      (key, node_key(d, "occurrence", bundle["occurrence_id"]), "FOR", {})])
        for obligation_id in bundle["covers"]:
            edges.append((key, obligation_key(d, bundle["occurrence_id"], obligation_id), "COVERS", {}))
        for position, span_id in enumerate(bundle["span_ids"]):
            edges.append((key, node_key(d, "span", span_id), "NEEDS", {"position": position}))
    return nodes, edges


def validate_action(action, snapshot):
    from .planner import validate_proposal

    fields = {"schema_version", "case_id", "action_id", "decision", "actor_label", "reason", "proposal"}
    if not isinstance(action, dict) or set(action) != fields:
        raise ContextCutError("INVALID_INPUT", "Invalid decision action fields")
    if action["schema_version"] != "context-cut.decision-action/v1":
        raise ContextCutError("INVALID_INPUT", "Unsupported decision action schema")
    for field in ("case_id", "action_id", "actor_label"):
        if not isinstance(action[field], str) or not ID.fullmatch(action[field]):
            raise ContextCutError("INVALID_INPUT", f"Invalid {field}")
    if action["case_id"] != snapshot["case_id"]:
        raise ContextCutError("BINDING_CONFLICT", "Decision belongs to another logical case")
    if action["decision"] not in ("accept", "reject"):
        raise ContextCutError("INVALID_INPUT", "Decision must be accept or reject")
    if not isinstance(action["reason"], str) or len(action["reason"]) > 4096:
        raise ContextCutError("INVALID_INPUT", "Decision reason exceeds 4096 characters or is not text")
    action["reason"].encode("utf-8", "strict")
    proposal = validate_proposal(snapshot, action["proposal"])
    return {**action, "proposal": proposal}


def _decision_projection(action, recorded_at):
    proposal = action["proposal"]
    d = proposal["request"]["snapshot_digest"]
    key = f"{action['case_id']}:decision:{action['action_id']}"
    props = {
        "key": key, "kind": "decision", "case_id": action["case_id"],
        "decision_id": action["action_id"], "action_id": action["action_id"],
        "decision": action["decision"], "actor_label": action["actor_label"], "reason": action["reason"],
        "recorded_at": recorded_at, "snapshot_digest": d,
        "request_digest": proposal["request_digest"], "plan_id": proposal["plan_id"],
        "request_json": canonical_bytes(proposal["request"]).decode(),
        "proposal_json": canonical_bytes(proposal).decode(),
        "action_json": canonical_bytes(action).decode(), "action_digest": digest(action),
    }
    edges = [(key, node_key(d, "snapshot", "root"), "ABOUT", {})]
    for position, span_id in enumerate(proposal["selected_span_ids"]):
        edges.append((key, node_key(d, "span", span_id), "SelectedSpan", {"position": position}))
    for witness in proposal["witnesses"]:
        edges.append((key, node_key(d, "bundle", witness["bundle_id"]), "UsedBundle",
                      {"occurrence_id": witness["occurrence_id"]}))
    return [props], edges


class Store:
    def __init__(self, case_path, read_only=True, allow_empty=False):
        self.path = Path(case_path).absolute()
        self.read_only = read_only
        self.allow_empty = allow_empty
        self._db = None
        self._state = None
        self._identity = None

    def __enter__(self):
        try:
            if self.path.suffix != ".rl":
                raise ContextCutError("INVALID_INPUT", "Case path must end with .rl")
            if not self.path.parent.is_dir():
                raise ContextCutError("INVALID_INPUT", "Case parent directory must already exist")
            if self.path.exists() or self.path.is_symlink():
                info = self.path.lstat()
                if not stat.S_ISREG(info.st_mode) or self.path.is_symlink():
                    raise ContextCutError("INVALID_INPUT", "Case must be a regular non-symlink file")
                if info.st_size > MAX_CASE_BYTES:
                    raise ContextCutError("INVALID_INPUT", "Case exceeds the 64 MiB MVP inspection bound")
            elif self.read_only or not self.allow_empty:
                raise ContextCutError("INVALID_INPUT", "Case does not exist")
            self._db = relate.Database(str(self.path), read_only=self.read_only)
            info = self.path.lstat()
            self._identity = (info.st_dev, info.st_ino)
            self._state = self._read_graph(self.allow_empty and not self.read_only)
            return self
        except BaseException as error:
            self.close(suppress=True)
            if isinstance(error, (ContextCutError, KeyboardInterrupt, SystemExit)):
                raise
            raise ContextCutError("ENGINE_ERROR", f"Cannot open Relate case: {error}") from error

    def __exit__(self, exc_type, exc, traceback):
        self.close(suppress=exc is not None)
        return False

    def close(self, suppress=False):
        db, self._db = self._db, None
        if db is not None:
            try:
                db.close()
            except Exception as error:
                if not suppress:
                    raise ContextCutError("ENGINE_ERROR", f"Cannot close Relate case: {error}") from error

    def _query(self, query, params=None):
        return self._db.execute(query, params).data

    @property
    def case_id(self):
        return self._state["case_id"]

    def _read_graph(self, allow_empty=False):
        try:
            count = self._query("MATCH (n) RETURN count(n) AS n")[0]["n"]
            edge_count = self._query("MATCH ()-[r]->() RETURN count(r) AS n")[0]["n"]
            if count > MAX_NODES or edge_count > MAX_EDGES:
                _invalid("Graph exceeds the MVP inspection bound")
            raw_nodes = self._query("MATCH (n) RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props")
            raw_edges = self._query("MATCH (a)-[r]->(b) RETURN elementId(a) AS source, elementId(b) AS target, type(r) AS type, properties(r) AS props")
            if not raw_nodes:
                if raw_edges or not allow_empty:
                    _invalid("Case has no application root")
                return {"case_id": None, "snapshots": {}, "decisions": {}}
            nodes = {}
            eids = {}
            for row in raw_nodes:
                props = row["props"]
                if not isinstance(props, dict) or not isinstance(props.get("key"), str):
                    _invalid("Graph node has no application key")
                key = props["key"]
                if key in nodes:
                    _invalid("Duplicate graph application key")
                if props.get("kind") not in LABELS:
                    _invalid("Unknown graph node kind")
                nodes[key] = props
                eids[row["eid"]] = key
            edges = []
            outgoing = defaultdict(list)
            for row in raw_edges:
                source, target = eids[row["source"]], eids[row["target"]]
                if row["type"] not in RELATIONS or not isinstance(row["props"], dict):
                    _invalid("Unexpected relationship type or properties")
                edge = (source, target, row["type"], row["props"])
                edges.append(edge)
                outgoing[(source, row["type"])].append((target, row["props"]))
            cases = [n for n in nodes.values() if n["kind"] == "case"]
            if len(cases) != 1 or not isinstance(cases[0].get("case_id"), str) or not ID.fullmatch(cases[0]["case_id"]):
                _invalid("Expected one valid logical case root")
            case_id = cases[0]["case_id"]
            expected_nodes = [_case_node(case_id)]
            expected_edges = []
            snapshots = {}
            for meta in [n for n in nodes.values() if n["kind"] == "snapshot"]:
                sk = meta["key"]
                span_rows = [nodes[k] for k, _ in outgoing[(sk, "HAS_SPAN")]]
                if any(type(n.get("source_index")) is not int for n in span_rows):
                    _invalid("Missing or invalid span source positions")
                span_rows.sort(key=lambda n: n["source_index"])
                if [n["source_index"] for n in span_rows] != list(range(len(span_rows))):
                    _invalid("Duplicate or non-contiguous source positions")
                spans = []
                for n in span_rows:
                    spans.append({"id": n["id"], "in_ms": n["in_ms"], "out_ms": n["out_ms"],
                                  "text": n["text"], "review_state": n["review_state"],
                                  "occurrence_ids": sorted(nodes[k]["id"] for k, _ in outgoing[(n["key"], "EXPRESSES")])})
                occurrences = []
                for k, _ in outgoing[(sk, "HAS_OCCURRENCE")]:
                    n = nodes[k]
                    obligations = [{"id": nodes[ok]["id"], "description": nodes[ok]["description"]}
                                   for ok, _ in outgoing[(k, "REQUIRES")]]
                    occurrences.append({"id": n["id"], "span_id": n["span_id"], "summary": n["summary"],
                                        "review_state": n["review_state"], "obligations": obligations})
                bundles = []
                for k, _ in outgoing[(sk, "HAS_BUNDLE")]:
                    n = nodes[k]
                    members = outgoing[(k, "NEEDS")]
                    if any(type(props.get("position")) is not int for _, props in members):
                        _invalid("Bundle member has no valid position")
                    members = sorted(members, key=lambda item: item[1]["position"])
                    if [props["position"] for _, props in members] != list(range(len(members))):
                        _invalid("Duplicate or non-contiguous bundle positions")
                    bundles.append({"id": n["id"], "occurrence_id": n["occurrence_id"],
                                    "covers": [nodes[ok]["id"] for ok, _ in outgoing[(k, "COVERS")]],
                                    "span_ids": [nodes[mk]["id"] for mk, _ in members]})
                document = normalize_input({
                    "schema_version": meta["schema_version"], "case_id": case_id,
                    "source": {"id": meta["source_id"], "title": meta["source_title"], "duration_ms": meta["source_duration_ms"]},
                    "review": {"reviewer_id": meta["reviewer_id"], "revision": meta["review_revision"], "state": meta["review_state"]},
                    "spans": spans, "occurrences": occurrences, "bundles": bundles,
                })
                d = digest(document)
                if d != meta["digest"] or d in snapshots:
                    _invalid("Snapshot content/digest or ownership mismatch")
                snapshots[d] = document
                ns, es = _snapshot_projection(document)
                expected_nodes.extend(ns)
                expected_edges.extend(es)
            if not snapshots:
                _invalid("Case contains no snapshots")
            decisions = {}
            for n in [n for n in nodes.values() if n["kind"] == "decision"]:
                action = loads_json(n["action_json"])
                d = action["proposal"]["request"]["snapshot_digest"]
                if d not in snapshots:
                    _invalid("Decision refers to an unknown snapshot")
                action = validate_action(action, snapshots[d])
                action_id = action["action_id"]
                if action_id in decisions:
                    _invalid("Duplicate decision action ID")
                recorded_at = n["recorded_at"]
                if not isinstance(recorded_at, str) or not recorded_at.endswith("Z"):
                    _invalid("Decision timestamp is not UTC")
                datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
                decisions[action_id] = {"action": action, "recorded_at": recorded_at}
                ns, es = _decision_projection(action, recorded_at)
                expected_nodes.extend(ns)
                expected_edges.extend(es)
            actual_node_signatures = Counter((tuple(sorted(row["labels"])), canonical_bytes(row["props"])) for row in raw_nodes)
            expected_node_signatures = Counter((tuple(sorted(["CCNode", LABELS[n["kind"]]])), canonical_bytes(n)) for n in expected_nodes)
            actual_edge_signatures = Counter((a, b, kind, canonical_bytes(props)) for a, b, kind, props in edges)
            expected_edge_signatures = Counter((a, b, kind, canonical_bytes(props)) for a, b, kind, props in expected_edges)
            if actual_node_signatures != expected_node_signatures or actual_edge_signatures != expected_edge_signatures:
                _invalid("Graph properties, labels, inventories, ownership or relationships differ from the reconstructed projection")
            return {"case_id": case_id, "snapshots": snapshots, "decisions": decisions}
        except ContextCutError as error:
            if error.status in {"STORE_INVALID", "INTERRUPTED", "ENGINE_ERROR"}:
                raise
            raise ContextCutError("STORE_INVALID", f"Invalid graph content: {error.message}") from error
        except (KeyError, IndexError, TypeError, ValueError, UnicodeError, RecursionError) as error:
            raise ContextCutError("STORE_INVALID", f"Cannot reconstruct graph content: {error}") from error
        except Exception as error:
            raise ContextCutError("ENGINE_ERROR", f"Cannot query Relate graph: {error}") from error

    def get_snapshot(self, snapshot_digest):
        try:
            return deepcopy(self._state["snapshots"][snapshot_digest])
        except (KeyError, TypeError) as error:
            raise ContextCutError("BINDING_CONFLICT", "Snapshot is not present in this case") from error

    def get_decision(self, decision_id):
        record = self._state["decisions"].get(decision_id)
        return deepcopy(record) if record is not None else None

    def _write_projection(self, nodes, edges):
        by_kind = defaultdict(list)
        for n in nodes:
            by_kind[n["kind"]].append(n)
        for kind, rows in by_kind.items():
            label = LABELS[kind]
            self._query(f"UNWIND $rows AS row CREATE (n:CCNode:{label}) SET n += row", {"rows": rows})
        by_relation = defaultdict(list)
        for a, b, kind, props in edges:
            if kind not in RELATIONS:
                raise ContextCutError("ENGINE_ERROR", "Internal unsupported relationship")
            by_relation[kind].append({"source": a, "target": b, "props": props})
        for kind, rows in by_relation.items():
            self._query(f"UNWIND $rows AS row MATCH (a:CCNode {{key:row.source}}), (b:CCNode {{key:row.target}}) CREATE (a)-[r:{kind}]->(b) SET r += row.props", {"rows": rows})

    def _commit(self):
        return self._db.commit_transaction()

    def _transact(self, nodes, edges):
        if self.read_only:
            raise ContextCutError("ENGINE_ERROR", "Cannot mutate a read-only Store")
        try:
            self._query("CREATE CONSTRAINT cc_key IF NOT EXISTS FOR (n:CCNode) REQUIRE n.key IS UNIQUE")
            self._db.begin_transaction()
            self._write_projection(nodes, edges)
            new_state = self._read_graph()
            self._commit()
            self._state = new_state
        except BaseException as error:
            try:
                if self._db is not None and self._db.transaction_active():
                    self._db.rollback_transaction()
            except Exception:
                pass
            if isinstance(error, (ContextCutError, KeyboardInterrupt, SystemExit)):
                raise
            raise ContextCutError("ENGINE_ERROR", f"Relate transaction did not acknowledge completion: {error}") from error

    def import_snapshot(self, snapshot):
        snapshot = normalize_input(snapshot)
        d = digest(snapshot)
        if self.case_id is not None and self.case_id != snapshot["case_id"]:
            raise ContextCutError("BINDING_CONFLICT", "Cannot import another logical case into this store")
        if d in self._state["snapshots"]:
            return {"status": "SNAPSHOT_IMPORTED", "data": {"case_id": self.case_id, "snapshot_digest": d,
                    "readiness": "complete" if ready(snapshot) else "pending", "created": False}}
        nodes, edges = _snapshot_projection(snapshot)
        if self.case_id is None:
            nodes.insert(0, _case_node(snapshot["case_id"]))
        try:
            self._transact(nodes, edges)
        except ContextCutError as error:
            if error.status != "ENGINE_ERROR":
                raise
            self.close(suppress=True)
            try:
                with Store(self.path) as reopened:
                    reopened.get_snapshot(d)
            except ContextCutError:
                raise error
        return {"status": "SNAPSHOT_IMPORTED", "data": {"case_id": snapshot["case_id"], "snapshot_digest": d,
                "readiness": "complete" if ready(snapshot) else "pending", "created": True}}

    def put_decision(self, action, recorded_at):
        d = action["proposal"]["request"]["snapshot_digest"]
        action = validate_action(action, self.get_snapshot(d))
        if self.get_decision(action["action_id"]) is not None:
            raise ContextCutError("BINDING_CONFLICT", "Decision action ID already exists")
        nodes, edges = _decision_projection(action, recorded_at)
        self._transact(nodes, edges)

    def copy_to(self, destination):
        if not self.read_only or self._db is None:
            raise ContextCutError("ENGINE_ERROR", "Case copying requires an active read-only Store")
        source_fd = target_fd = None
        try:
            source_fd = os.open(self.path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            info = os.fstat(source_fd)
            if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != self._identity:
                raise ValueError("Source case was replaced")
            if info.st_size > MAX_CASE_BYTES:
                raise ValueError("Source exceeds the case size bound")
            target_fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            total = 0
            while chunk := os.read(source_fd, 65536):
                total += len(chunk)
                if total > MAX_CASE_BYTES:
                    raise ValueError("Source grew beyond the case size bound")
                view = memoryview(chunk)
                while view:
                    written = os.write(target_fd, view)
                    view = view[written:]
            os.fsync(target_fd)
        except (OSError, ValueError) as error:
            raise ContextCutError("ENGINE_ERROR", f"Case copy did not complete: {error}") from error
        finally:
            if source_fd is not None:
                os.close(source_fd)
            if target_fd is not None:
                os.close(target_fd)
