# Context Cut: build specification

Last updated: 2026-11-12

Status: offline MVP implemented on 2026-11-12. The Python CLI, normalized Relate store, deterministic planner, decision/export flow and restricted tools are present. The complete 83-test acceptance/regression suite passed against both editable and clean wheel installations on Apple Silicon macOS with Python 3.15.2. A relocated packet passed fresh-process semantic inspection and physical verification. No live model/tool loop, rendered-video workflow, real editor usefulness trial or hackathon submission is complete. This document remains the canonical build contract; see [README.md](README.md) for actual commands and evidence, and [the local submission checklist](submission/CHECKLIST.md) for event research.

## 1. Product and v1 boundary

Context Cut produces a source-bound editing plan for a factual Short. Given a proposed selection, an exact focal statement, a duration budget and reviewer-authored context constraints, it returns a permitted cut or establishes that none exists in the bounded selection space.

The user is a creator handing a reviewed recording excerpt to an editor. The output tells the editor which original spans to retain and remove, with timestamps, assembled transcript and reasons. It does not generate replacement speech, alter quoted wording or render video.

A passing result means only: **this selection satisfies the supplied, version-bound constraints**. It does not certify truth, completeness of the annotation, audience understanding, audiovisual continuity, legal compliance or permission to publish.

### Included

- One transcript section from one logical source asset, at most twelve selectable spans.
- One reviewer-authored annotation revision and a source-ordered proposed selection.
- Claim-occurrence-specific obligations and approved complete context-block alternatives.
- Deterministic checking and exhaustive repair search over the bounded spans.
- Native Relate persistence, an operator decision record and a fresh-process inspector.
- Portable JSON import and JSON, CSV and Markdown cut-list export.
- A documented, bounded tool surface for an optional existing-harness caller.

### Excluded

Transcription, media upload/playback/rendering, generated wording, automatic claim extraction, automatic annotation approval, source monitoring, general fact-checking, nonlinear editing integrations, frame-rate conversion, transitions, multiple source assets, collaborative writers, web UI, public posting and production release gates.

Do not add a browser/native interchange layer, scheduler or general agent platform. The optional live-agent demonstration is separate from the deterministic core and requires an actual recorded model/tool loop. A scripted reference run must remain labeled as scripted.

## 2. User journey and deliverables

1. Prepare `section.json`: original spans and their reviewed context annotations.
2. Import it into a new `.rl` case, or append it as a new immutable snapshot in an existing case.
3. Prepare a request identifying that snapshot, the original selected spans, focal occurrence and budget.
4. Check the original cut. Inspect missing context and permitted alternatives.
5. Plan a repair. Compare at most three deterministically ranked proposals, or inspect a bounded infeasibility result.
6. The operator accepts or rejects an exact proposal. Planning cannot approve its own output.
7. Export an editing packet. Close the writer and independently inspect a relocated copy of the case.

Required user artifacts:

- `case.rl`: self-contained text, constraints, snapshots and decisions; no media or secrets.
- `cut.json`: machine-readable exact selection, evidence bindings and time intervals.
- `cuts.csv`: numeric source intervals and logical IDs for an editor.
- `cut.md`: readable assembled text, changes, reasons and limitations.
- `manifest.json`: export file names and content digests, linked to the accepted decision.

The CSV is a cut list, not a claimed CMX/AAF/XML editor interchange format. Source intervals are milliseconds, not frame-accurate edits.

## 3. Runtime and dependency decisions

- Python implementation, with a declared minimum of Python 3.12. Test the actual chosen Python interpreter; do not advertise all 3.12+ combinations as verified.
- Pin `relate-db==1.0.0` for the first implementation. The prior release audit used commit `b02f283c3620be87cba88703fb8d43cf6fb66a12` and successfully exercised its prebuilt arm64 wheel on Python 3.15.2.
- Use the native API: `relate.Database(path).execute(cypher, params).data`, explicit transaction methods and explicit `close()`.
- Validate the bundled JSON Schema with `jsonschema` Draft 2020-12. Version 4.26.0 exists and its validator API was checked; implementation must create a reproducible lock with resolved dependencies.
- Use the standard library for canonical JSON, hashes, CSV, CLI parsing, filesystem staging and finite search.
- No vector database, embeddings, web framework or model dependency is required for the deterministic core.

One process owns a writable case and uses its database connection only on the owning thread. All public read operations use a read-only open and close promptly. Multi-process readers must not be assumed to coexist with a writable `.rl` owner; the independent inspector runs after writer closure.

No long-lived native Node owner in v1: the audited 1.0.0 wrapper lacks a public close/disconnect/finalizer. Browser OPFS cannot directly open native `.rl`; it is out of scope. Do not use CLI JSON formatting as the internal database API.

## 4. Input model

### 4.1 Structural limits

These are application limits chosen to keep the prototype bounded, not SDK capability claims.

- UTF-8 JSON, at most 1 MiB; reject duplicate object keys, non-finite numbers and escaped unpaired Unicode surrogate code points. Preserve valid Unicode exactly, without normalization.
- One source asset; source duration from 1 to 600,000 integer milliseconds.
- Between one and twelve selectable spans, each with nonempty original text.
- At most 4,096 Unicode characters per span and 32,768 across all spans.
- At most twenty-four context-bearing claim occurrences; at most eight obligations per occurrence and four approved bundle alternatives per occurrence.
- IDs match `[a-z][a-z0-9_]{0,47}` and are unique within their declared collection. Application graph keys include snapshot identity, not just the local ID.
- No executable expressions, user-provided schemas, URLs to fetch, arbitrary Cypher, archives, external file references or media paths inside the input.

The importer accepts an explicitly supplied local regular file. It does not execute code, follow a remote reference or traverse an arbitrary directory. Reject symlink inputs and non-regular files in this v1 contract. Store logical asset IDs, not host-specific absolute paths.

### 4.2 Required document fields

| Field | Meaning |
| --- | --- |
| `schema_version` | Literal `context-cut.input/v1`. |
| `case_id` | Logical case ID. |
| `source` | Object with exact keys `id`, `title` and integer `duration_ms`. |
| `review` | Object with exact keys `reviewer_id`, `revision` and `state` of `complete` or `pending`. Both labels follow the ID syntax; they do not authenticate a person. |
| `spans` | IDs, source intervals, exact text, explicit review state and occurrence-ID inventory. |
| `occurrences` | Exact span binding, summary and exhaustive reviewed obligation inventory for each context-bearing occurrence. |
| `bundles` | Approved alternative context blocks for specific occurrences. |

Every object disallows unknown fields except the intentionally bounded free-text summary/description fields. The implementation schema must use local definitions only. It must not retrieve remote `$ref` resources or accept an input-provided schema.

### 4.3 Span rules

Each span has `id`, `in_ms`, `out_ms`, `text`, `review_state` and `occurrence_ids`.

- Intervals are half-open `[in_ms, out_ms)`, satisfy `0 <= in_ms < out_ms <= source.duration_ms`, and are strictly source-ordered and nonoverlapping. Adjacent intervals are allowed; gaps are allowed.
- The supplied array order must match interval order; reject rather than silently reorder it.
- `review_state` is `complete` or `pending`.
- `occurrence_ids` is required even when empty. Empty means the reviewer explicitly marked the span as carrying no context-bearing occurrences for this case; it is not a factual verification claim.
- Each occurrence references exactly one span, and the span inventory must match those reverse references exactly.
- Selected spans retain their complete original text and intervals. Partial words, trimmed intervals, reordered spans and rewritten text are not v1 operations.

### 4.4 Occurrence and obligation rules

An occurrence has `id`, `span_id`, `summary`, `review_state` and a nonempty `obligations` array. Each obligation has a local ID and a human-readable description.

The same words at two positions are different occurrences. Keeping a similarly worded occurrence cannot substitute for the requested focal occurrence. V1 binds occurrences at whole-span granularity, not character/byte offsets: multiple occurrences on one span are always retained and activated together, and no partial-span focal extraction is supported. Obligations are mandatory conjuncts, not a count or a confidence score.

If a reviewer wants no contextual constraints for a span, its explicit reviewed inventory is empty; do not invent an occurrence with an implicit unconstrained pass. Selecting a span activates **all** its context-bearing occurrences, not only the focal one.

### 4.5 Approved bundle rules

A bundle has `id`, `occurrence_id`, `covers` and `span_ids`.

- It applies to exactly one occurrence in this snapshot.
- `covers` must equal that occurrence's complete obligation-ID set. Partial bundles are not supported in v1.
- `span_ids` is a nonempty, unique, strictly source-ordered list that includes the occurrence's own span.
- Each referenced span and occurrence must exist in this exact snapshot.
- Different complete bundles are alternatives: **any one** may satisfy the occurrence, but every obligation within the chosen bundle is covered together.
- Zero approved bundles is a meaningful reviewed conclusion: no permitted context block for that occurrence is available in this section. It is not silently treated as pending or as a free pass.
- Bundles may overlap, including sharing an anchor span. Each activated occurrence still needs its own matching bundle.

A bundle matches a selected cut only when its `span_ids` are an exact contiguous subsequence of the **selected** span sequence. Original source gaps may be omitted, but another selected span cannot intervene within an approved block. This is a deliberately restrictive proxy for editorial scope. Its adequacy depends on the reviewer approving the block, not on the engine understanding language.

## 5. Snapshot identity and graph integrity

### 5.1 Canonical identity

After structural and reference validation, construct the canonical input object with exactly the declared fields. Preserve text, source-ordered `spans` and ordered bundle `span_ids`; do not trim, normalize Unicode or infer missing fields. Normalize collections whose order has no meaning: sort `occurrences` and `bundles` by local ID, each occurrence's `obligations` by ID, and `covers`/span `occurrence_ids` lexicographically. Duplicate collection members are invalid, not silently deduplicated. Serialize using Python `json.dumps` semantics with `sort_keys=True`, `ensure_ascii=False`, `allow_nan=False` and `separators=(',', ':')`, then encode UTF-8 without a terminal newline. Compute SHA-256 over these canonical bytes. Prefix the result with `sha256:` to obtain `snapshot_digest`.

Object-key order and the explicitly normalized collection order are insignificant. Source span order, required bundle-span order, wording, timecodes, review states and the annotation revision label are significant. This is application canonicalization, not a claim to implement a general cross-language canonical-JSON standard. Store enough explicit source/member positions to reconstruct the ordered arrays; reconstruct normalized sets by their specified sort order. Include golden canonical-byte vectors in tests.

The application computes digests itself. An imported file or tool caller cannot choose a trusted digest.

### 5.2 Relate graph projection

Use application-owned `key` properties. A source item key is `snapshot_digest + ':' + kind + ':' + local_id`, except that an obligation key is `snapshot_digest + ':obligation:' + occurrence_id + ':' + obligation_id`. Obligation IDs are local to their occurrence; two occurrences may each have an obligation named `scope` without collision. REQUIRES/COVERS links and witnesses must preserve that ownership. Decision keys are `case_id + ':decision:' + action_id` as defined in section 7.

| Node | Essential properties and links |
| --- | --- |
| `Case` | `case_id`; `HAS_SNAPSHOT` to snapshots. |
| `Snapshot` | Digest, schema/canonicalization versions, source metadata, review metadata, expected inventory counts; `HAS_SPAN`, `HAS_OCCURRENCE`, `HAS_BUNDLE`. |
| `Span` | Local ID, source index, intervals, exact text, review state; `EXPRESSES` occurrences. |
| `Occurrence` | Local ID, span ID, summary, review state; `REQUIRES` obligations. |
| `Obligation` | Local ID scoped to occurrence and description. |
| `Bundle` | Local ID; `FOR` one occurrence, `COVERS` its complete obligations, and `NEEDS` spans with integer `position`. |
| `ReviewDecision` | Action/decision ID, accepted/rejected, actor label, recorded time, full canonical request/proposal/action payloads, digests and reason; `ABOUT` snapshot. |
| `SelectedSpan` relationship | Decision-to-span link carrying selected position. |
| `UsedBundle` relationship | Decision-to-bundle link carrying occurrence ID. |

Create uniqueness constraints for application keys where supported by the pinned engine. Uniqueness constraints do not replace semantic validation of required fields, ownership, cardinality or exact relationship inventories.

Read back the normalized graph with fixed parameterized queries. Reconstruct the canonical input and compare its digest and inventories before checking, planning, accepting or inspecting. Detect missing or additional scoped nodes/edges, duplicate positions, multiple owners, wrong-snapshot endpoints, missing required properties and dangling references. Do not silently take the first match or drop invalid rows. Graph inspection returns structured `STORE_INVALID`, not a passing result.

Normalized graph relationships drive obligations and alternatives. A raw JSON blob plus a decorative graph is not the implementation. Do not call a stored verdict authoritative; the independent inspector recomputes from the graph.

### 5.3 Import transaction

Parse and validate outside the write transaction. Open the case, validate case/schema compatibility, begin one explicit transaction, create the complete snapshot projection, validate its inventories/digest, commit, then close. Roll back on a pre-commit failure and retain prior snapshots. If commit outcome is uncertain, close/reopen and reconcile by snapshot digest before retrying; do not blindly replay an append.

Reimport of an identical snapshot is idempotent and returns its existing identity. Different content never overwrites an earlier snapshot; it creates a new immutable revision. A caller must explicitly select a snapshot digest, rather than relying on an ambient current pointer.

The digests identify content. They do not authenticate the reviewer or make the database tamper-proof.

## 6. Request, check and planner contracts

### 6.1 Request

A `context-cut.request/v1` object contains:

- `snapshot_digest`.
- `original_span_ids`: unique source-ordered proposed spans, including the focal occurrence's span.
- `focal_occurrence_id`.
- `budget_ms`: positive integer, no greater than source duration.

The original cut may lack context or exceed the budget; those are conditions to repair. Unknown IDs, duplicates, reordering, missing focus or malformed numbers are invalid requests. The request cannot alter annotations, wording or source intervals.

Compute `request_digest` over canonical JSON of `{"planner_version": "context-cut.planner/v1", "request": REQUEST_OBJECT}`, using the serialization rules in section 5.1 but without applying the snapshot-specific collection sorting to the request. The exact budget, source-ordered original cut and focal occurrence are part of the binding. A proposal from another request is not interchangeable even when it chooses the same spans.

### 6.2 Readiness and status separation

All selectable spans and occurrences, and the snapshot review, must be explicitly complete before planning. This corpus-wide v1 rule prevents claiming exhaustive infeasibility when unreviewed material might provide an alternative.

| Result | Meaning |
| --- | --- |
| `INVALID_INPUT` | Structure, references, request or bounds are invalid. No search. |
| `REVIEW_REQUIRED` | Structurally valid snapshot contains pending review. No feasibility verdict or accepted decision. |
| `CONSTRAINTS_SATISFIED` | A checked selection meets focus, complete context blocks and budget under this snapshot. Not editorial acceptance. |
| `CONSTRAINTS_UNMET` | A checked selection has missing context or exceeds budget. Return the specific failures. |
| `FEASIBLE` | Complete bounded search found at least one permitted repair. |
| `INFEASIBLE` | Complete bounded search found none. Scope is this snapshot, focus, allowed spans and budget. |
| `INTERRUPTED` | Search did not complete; no optimality or infeasibility assertion. |
| `STORE_INVALID` / `ENGINE_ERROR` | Evidence cannot be read or trusted under this contract. No substituted empty result. |

A pending corpus can expose readiness diagnostics, but not a passing constraint or feasibility result. Distinguish invalid data from a valid, fully reviewed corpus whose focus has no approved context option.

### 6.3 Candidate validity

For source-ordered selected sequence `S`:

1. Its IDs are a unique subset of the allowed spans.
2. It contains the exact focal occurrence's span.
3. Every selected span and activated occurrence belongs to this snapshot.
4. For every activated occurrence, at least one approved complete bundle matches contiguously in `S`.
5. Duration is `sum(out_ms - in_ms)` over the selected spans and does not exceed the budget.

Evaluate newly activated occurrences in a repair just like the focus. The evaluator checks the whole candidate; it does not stop once the focus has a bundle. Finite all-occurrence checking avoids an unbounded textual repair loop.

If several bundles match one occurrence, choose its lexicographically smallest local bundle ID as the deterministic witness. Witness selection does not relax validity. Return all unmet occurrence/obligation IDs and tested alternatives for a failing cut; do not describe a single missing path as a complete cause if more failures exist.

### 6.4 Exhaustive repair and ranking

Enumerate all subsets of the at most twelve spans, with source order fixed. Evaluate every subset containing the focal span, using the validated graph-derived constraints. At most 4,096 subsets exist in the full universe; focus reduces the candidates that need substantive checking. Do not call an LLM per subset.

Rank feasible selections lexicographically by:

1. Number of selected IDs changed relative to the original cut: size of symmetric difference.
2. Number of added IDs.
3. Total duration in integer milliseconds.
4. Tuple of selected source indices.

Report additions and removals separately. The objective is **minimum changes under this declared ranking**, not the best editorial cut or shortest possible cut. Choosing fewer additions is a deliberate tie-breaker, not a universal quality claim.

Return the first three ranked selections, or fewer if fewer exist. The search still completes before making optimality or infeasibility statements. Also report `minimum_context_valid_duration_ms`: the minimum duration across all context-valid focal selections before applying the budget, or JSON null when that set is empty. A complete INFEASIBLE result uses reason `BUDGET_TOO_SMALL` with a finite minimum exceeding the budget, or `NO_CONTEXT_VALID_SELECTION` with null when no context-valid focal selection exists at any duration. Zero approved bundles or mutually incompatible blocks may cause the latter. On incomplete search, do not populate this field as a proved minimum. The diagnostic does not authorize extending the budget.

For a completed search, required `data.search` fields are `universe_subsets`, `focal_candidates_evaluated`, `complete`, `context_valid_count`, `feasible_count` and `minimum_context_valid_duration_ms`; include `planner_version` and the full request/bindings at result level. `context_valid_count` ignores the budget, while `feasible_count` includes it. `data.proposals` contains up to three individual objects, and `data.infeasibility_reason` is null for FEASIBLE or one of the two reasons above for INFEASIBLE. On cancellation or engine failure, set `complete` false, omit proved-minimum/optimality claims and return no acceptable plan object. Never convert a timeout, row cap or missing schema row into INFEASIBLE.

### 6.5 Proposal identity and witnesses

`plan` returns proposals in `data.proposals`, ranked as defined above. Each individual proposal is a self-contained `context-cut.plan/v1` object. The exact plan-ID preimage has these fields and no others:

- `schema_version`: literal `context-cut.plan/v1`.
- `planner_version`: literal `context-cut.planner/v1`.
- `request`: the full validated `context-cut.request/v1` object, not merely its digest.
- `request_digest`.
- `source_id`: logical source ID.
- `selected_span_ids`: source-ordered selected IDs.
- `spans`: same-order objects with exactly `span_id`, `source_in_ms`, `source_out_ms`, `text`.
- `assembled_text`: exact selected span texts joined by one LF, without trimming or generated words.
- `duration_ms`.
- `score`: object with exactly `changed_count`, `added_count`, `duration_ms`, `source_indices`; indices are zero-based integers in the snapshot's span array.
- `added_span_ids` and `removed_span_ids`: each in source order.
- `witnesses`: objects with exactly `occurrence_id`, `bundle_id`, `obligation_ids`. Sort witnesses by occurrence's source index then occurrence ID, and obligation IDs lexicographically.

Canonicalize this object using the JSON serialization rules in section 5.1, without snapshot-specific collection reordering. `plan_id` is `sha256:` plus SHA-256 of those bytes. Add `plan_id` as the only extra field in the individual proposal. Timestamps, timings, displayed rank, explanations and planner search statistics are outside this object and cannot affect plan identity. Required schema fields are not optional merely because a caller can derive them.

A proposal file consumed by `decide` is exactly one such individual object, saved from `data.proposals`; `--plan-id` must match its embedded ID. The command rejects a multi-proposal response passed as if it were an individual proposal. Persist the complete request, planner version and proposal body in each decision as canonical JSON properties, in addition to graph selection/bundle links. This retained payload is necessary to recompute a decision after the original request/proposal files are removed. Compare its links and projections with the reconstructed graph; it is not a second source of constraint authority.

For display, resolve obligation descriptions and contributing span IDs from the bound snapshot and structured witnesses. Model-generated explanation prose cannot replace those witnesses.

## 7. Operator decision, export and independent inspection

Planning tools are read-only and return self-contained proposals; they do not need to persist a plan just to identify it. An operator may accept/reject through a separate CLI surface.

For acceptance, reopen the exact snapshot, reconstruct and validate it, rerun the request and locate the exact ranked proposal. Verify request digest, plan ID, selected IDs and witness content. Recompute rather than trusting submitted `status`, duration or score. Refuse any changed request, budget, snapshot or planner version. Accept only one of the returned ranked proposals in v1.

The operator provides `action_id` through `--action-id`. It follows the local-ID syntax and is unique within the case. The returned `decision_id` is exactly that action ID; export and inspection use this same ID with the explicit case path. The stored key additionally includes `case_id` to prevent cross-case ambiguity.

The exact idempotency-comparison object is `{"schema_version": "context-cut.decision-action/v1", "case_id": CASE_ID, "action_id": ACTION_ID, "decision": "accept" or "reject", "actor_label": LABEL, "reason": REASON_STRING, "proposal": INDIVIDUAL_PROPOSAL}`. Omitted operator reason is normalized to the empty string. Canonicalize it by the serialization rules above. These capitalized values describe fields, not literal JSON tokens. Compare the complete canonical object for an identical retry; server-assigned UTC recording time is not part of equality. Same action ID with different content returns `BINDING_CONFLICT`.

Persist the full request/proposal/action payload, recording time and ordered selected-span/bundle links in one transaction. Return the action ID as decision ID only after commit or reconciliation confirms persistence. On failure after commit but before acknowledgement, reopen and look up that case/action key: matching complete content returns the existing decision, absent content may be retried, conflicting or invalid content fails. Do not blindly repeat the write. A rejection is retained without becoming an approved cut. Historical decisions remain bound to their original snapshots.

The model-facing tool set contains no accept, reject, annotation-write, arbitrary-Cypher or export-path tool. This is an application interface boundary, not an OS sandbox: a process with direct filesystem/tool access can bypass it. Do not claim tamper resistance or authenticated human approval.

Export reads an accepted decision and recomputes its bindings. Atomically reserve the requested new output directory with exclusive directory creation; an existing destination is an error. Populate only that reserved directory and publish `manifest.json` last after all required files are complete and verified. A directory without its valid final manifest is an incomplete export, even if some files exist. This avoids claiming a portable atomic no-overwrite directory rename that the application has not supplied. Do not reuse or overwrite an incomplete destination on retry; report it and require a fresh output path.

Include a `case.rl` copy in the packet. Keep the source case read-only and its ownership protection held while making the copy, then close it. Before publishing the manifest, open the staged copy with a fresh native inspector, recompute the recorded decision and close it. A managed writer must not mutate the source during copying; raw external writes are outside the guarantee and must be detected where integrity validation catches them. No byte-identical source database digest is substituted for the logical snapshot/plan bindings.

A failed export must not claim completion; it leaves the valid graph decision available for an explicit retry to a fresh destination. Database commit and filesystem publication are separate operations. Packet completion is evidenced by its final verified manifest, not merely by the output directory's existence.

CSV fields: `cut_position`, `source_id`, `span_id`, `source_in_ms`, `source_out_ms`, `duration_ms`. Keep free-form source text out of CSV to avoid spreadsheet-formula ambiguity. Exact original text lives in JSON and a safely formatted preformatted block in Markdown. Preserve IDs, timecodes and text; never insert generated connective narration.

`manifest.json` uses schema `context-cut.packet/v1` and contains the case/decision IDs, snapshot/request/plan digests and exactly four payload entries: `case.rl`, `cut.json`, `cuts.csv`, `cut.md`, each with byte length and SHA-256. It does not hash itself. Reject missing, extra, non-regular or symlink payloads during packet verification. This is a consistency manifest, not a signature. `verify-packet` verifies physical payload hashes and cross-file identifiers without claiming semantic graph validation; `inspect` opens `case.rl` and recomputes the decision from its graph and embedded request/proposal. That semantic inspection must reproduce the same ordered cut, witnesses and canonical export data after writer closure, without origin paths, original request files, a running agent, internet access or external sidecars.

## 8. Planned CLI and application tools

These command contracts are implemented by the offline MVP. Package/entrypoint: `context-cut`; it can also be invoked as `python -I -m context_cut` after installation. The optional live-agent path remains unimplemented.

| Command | Contract |
| --- | --- |
| `import --input section.json --case case.rl` | Validate and append an immutable snapshot; return its digest and readiness. |
| `check --case case.rl --request request.json` | Check the original selection under the exact request. Read-only. |
| `options --case case.rl --request request.json` | Return required obligations and approved alternatives for relevant occurrences, including those introduced by options. Read-only. |
| `plan --case case.rl --request request.json` | Complete finite search and return up to three proposals or scoped infeasibility. Read-only. |
| `decide --case case.rl --proposal proposal.json --plan-id ID --decision VALUE --action-id ID --actor LABEL` | Operator-only decision, with VALUE exactly `accept` or `reject`; consume one individual proposal, recompute bindings and return decision ID equal to action ID. |
| `export --case case.rl --decision-id ID --out NEW_DIRECTORY` | Revalidate an accepted decision and stage a complete export. |
| `inspect --case case.rl --decision-id ID` | Independent read-only reconstruction and validation, including the embedded original request. |
| `verify-packet --packet DIRECTORY` | Recompute export file hashes and structured cross-file bindings; no database needed. This checks packet consistency, not reviewer authenticity. |
| `demo --fixture power-bank` | Scripted reference walkthrough, explicitly labeled scripted; no model call or network. |

Every command returns one JSON object on stdout, using a shared versioned envelope: `schema_version`, `ok`, `status`, `data`, `errors`. Send logs to stderr. No mixed banners, unbounded traces or pretty tables on machine stdout. `ok` means command evaluation completed, not that a cut passed. Domain failures are explicit in `status`.

Exit codes: 0 completed success/passing operation; 3 evaluated constraint failure or INFEASIBLE; 4 REVIEW_REQUIRED; 2 invalid input; 5 binding/idempotency conflict; 6 store/engine failure; 130 interrupted. The harness adapter must preserve structured domain results instead of reporting every nonzero exit as a crashed tool.

Application tools `check_cut`, `read_context_options` and `plan_repair` use the same evaluator and request/result schemas. They accept a case ID resolved within an operator-approved workspace, never an agent-selected arbitrary path. Return bounded structured witnesses and original text from that case. These are Context Cut interfaces, not existing Relate SDK methods.

### Optional live-agent demonstration

The deterministic core is mandatory and offline. A later existing-harness caller may receive a request such as “keep this statement in a 25-second Short,” call check/options/plan, inspect alternatives and explain the proposed cut. Acceptance remains separate. It must respond correctly when the budget or graph-approved alternative changes.

No hosted model provider, API key, model ID, cloud data destination or paid inference is selected by this specification. Do not initiate login, model calls or billing as part of the spec or offline test suite. If a standalone API adapter is added later, use that provider's documented SDK and explicit operator configuration; do not hide a model dependency in the core. If the demo is described as an agent, retain the actual tool-call record and clearly separate it from scripted replay.

## 9. Normative demonstration fixture

The fixture is synthetic and owned by the project. Its names and claims do not refer to a real manufacturer. A static [reference input document](src/context_cut/fixtures/power-bank.json) fixes the exact field names and text; it is specification data, not an imported application case. No recording is required to verify planner arithmetic; the eventual media demonstration must separately establish that actual timecodes match its recording.

Logical source: `power_bank_demo`, duration 46,000 ms. All spans and occurrences are marked completely reviewed for this fixture.

| ID | Interval (ms) | Original text | Context-bearing occurrences |
| --- | --- | --- | --- |
| s01 | 0–4,000 | Acme's published laboratory report makes this claim. | None declared. |
| s02 | 4,000–10,000 | Up to twice the battery life, compared with the previous model. | `battery_claim` |
| s03 | 10,000–15,000 | That comparison used low-power playback, not mixed daily use. | None declared. |
| s04 | 15,000–19,000 | We have not independently repeated that test. | None declared. |
| s05 | 19,000–26,000 | It also has two USB-C ports and a small status display. | None declared. |
| s06 | 26,000–30,000 | A separate cable test has not been repeated independently. | None declared. |
| s07 | 30,000–38,000 | Acme's battery figure comes from low-power playback; we haven't repeated it. Its warranty lasts a year. | `warranty_claim` |
| s08 | 38,000–42,000 | That warranty excludes wear and accidental damage. | None declared. |
| s09 | 42,000–46,000 | The full methods remain in the longer recording. | None declared. |

For `battery_claim`, obligations are `attribution`, `test_scope`, `verification_limit`:

- `battery_full`: `[s01, s02, s03, s04]`, covers all three.
- `battery_compact`: `[s02, s07]`, covers all three.

For `warranty_claim`, obligation is `exclusions`:

- `warranty_scope`: `[s07, s08]`.

A reviewer-approved bundle may jointly qualify the statement with its later text; this does not claim the planner inferred that semantics. The misleadingly similar cable caveat s06 is not a battery bundle. Selecting s07 activates the separate warranty constraint.

Original cut: `[s02, s05, s06]`; focus: `battery_claim`. Its duration is 17,000 ms, but it fails context constraints.

| Budget | Expected top-ranked result | Duration | Reason |
| --- | --- | --- | --- |
| 35,000 ms | `[s01, s02, s03, s04, s05, s06]` | 30,000 ms | Add three spans without removing original content. |
| 25,000 ms | `[s02, s07, s08]` | 18,000 ms | Compact battery context activates warranty context; two additions and two removals outrank other four-change options on the additions tie-breaker. |
| 17,000 ms | INFEASIBLE | Minimum context-valid focal cut is 18,000 ms | Both approved routes exceed the budget. |

There are 512 subsets in the nine-span full universe, 256 containing the focal span, and 28 satisfying focus plus all context constraints before the budget. Of these, 22 fit 35,000 ms and seven fit 25,000 ms. A standalone combinatorics check validated these specification expectations; it is not a Relate or Context Cut application test. [Arithmetic record](validation/spec-examples/fixture-arithmetic.json).

Machine-readable specification examples: [requests](src/context_cut/fixtures/power-bank-requests.json), [individual proposals](src/context_cut/fixtures/power-bank-proposals.json), [golden identities](src/context_cut/fixtures/power-bank-golden.json) and [operator decision-to-export ID mapping](validation/spec-examples/decision-example.json). The proposal examples include zero-based source-index score vectors; do not copy the human-readable ID tuple in the earlier arithmetic record as the application's score encoding. These are static examples, not persisted decisions or application outputs.

## 10. Acceptance matrix

All rows are implementation targets, not passed tests.

| Group | Required cases and oracle |
| --- | --- |
| Schema/reference integrity | Reject duplicate JSON keys, booleans as integer timecodes, non-finite values, unknown fields/IDs, reversed/overlapping intervals, duplicate/reordered spans, excess caps, wrong-snapshot references and missing inventories. |
| Review readiness | Pending span, occurrence or snapshot blocks planning with REVIEW_REQUIRED; empty explicit reviewed occurrence inventory is not the same as missing review. |
| Occurrence scope | Wrong-scope caveat fails; identical wording at another location cannot replace focus; all occurrences on a selected span activate. |
| Bundle semantics | Complete ordered block passes; missing member, interposed selected span, incomplete obligation coverage and wrong occurrence fail; overlapping legitimate blocks can pass. Two occurrences reusing the same local obligation ID must import, query and round-trip without conflation. |
| Constraint closure | Adding compact context activates the warranty occurrence and requires s08; nested dependencies do not stop at the focus. |
| Ranking | Golden 35/25/17-second cases, ties, zero-change valid original and alternative valid selections. Independently enumerate selections without calling production evaluation/ranking helpers. |
| Bounds/completeness | One-span and twelve-span cases; at most 4,096 universe subsets; cancellation/engine error never becomes INFEASIBLE. Fully reviewed focus with zero bundles returns NO_CONTEXT_VALID_SELECTION and null minimum, distinct from a finite minimum above budget. |
| Mutation | A new annotation revision removing/changing a bundle changes proposals or infeasibility; stored old decisions remain historical, not applicable to the new snapshot. |
| Identity/binding | Object-key and normalized set-collection order do not change identity; text/timecodes/source-span order/required bundle order do. A changed budget, original cut, focus, schema/planner version or snapshot invalidates proposal acceptance. |
| Persistence/atomicity | Rollback on injected pre-commit failure leaves prior records intact; identical import/decision retry is idempotent; conflicting idempotency reuse fails; uncertain commit is reconciled before retry. |
| Corruption | Inspector refuses missing/excess nodes, wrong relationship cardinality/position, altered graph text and stored-verdict-only evidence. |
| Portable handoff | After writer close, copy to a different directory, remove original input/request/proposal files, inspect with a fresh process and reproduce exact structured cut data, ranking membership and witnesses from the embedded graph and decision payload. |
| Export | No overwrite; interrupted staging is not success; accepted graph decision survives export failure; JSON exact text and numeric CSV match source; manifest detects altered exported files. |
| Tool boundary | Model-facing tools cannot approve, annotate, run arbitrary Cypher, choose filesystem destinations or execute transcript instructions. Reject traversal and symlink escapes when resolving case IDs within the approved workspace. Domain results survive adapter nonzero-exit handling. |
| Optional live harness | Actual changed-input tool calls and final explanation retained; no self-approval; no fabricated action trace; unavailable inference remains explicitly untested. |

The independent solver oracle must use a separate representation, such as fixture sets and adjacency-free bundle lists. Do not claim independence by calling the same evaluator twice through different wrappers. A seeded mutant, for example treating any caveat span as sufficient, must cause the oracle tests to fail.

## 11. Module boundaries and build order

Proposed package layout, not created scaffolding:

| Module/artifact | Responsibility |
| --- | --- |
| `schemas/` | Input, request and proposal/result schemas, with local definitions. |
| `model.py` | Validated immutable domain values and normalization. |
| `canonical.py` | Canonical bytes, digests and golden vectors. |
| `store.py` | Relate ownership, graph projection, validation, transactions and immutable snapshots. |
| `evaluate.py` | Read graph-derived constraints and evaluate a full candidate. |
| `planner.py` | Exhaustive subsets, deterministic ranking, complete-search accounting and witnesses. |
| `decisions.py` | Recomputed operator acceptance/rejection and idempotency. |
| `export.py` | Safe fresh-directory packet creation and manifest verification. |
| `cli.py` | Versioned stdout envelope, exit mapping and explicit paths. |
| `tools.py` | The three restricted application tools; no model SDK requirement. |
| `fixtures/` and `tests/` | Owned cases, independently authored oracles, integration and negative tests. |

Build in this order:

1. Input schemas, canonical identity and fixture/oracle tests.
2. Graph import, structural validation, clean reopen and owner-thread lifecycle.
3. Candidate evaluator and exhaustive planner; pass the golden and adversarial constraint cases.
4. Decisions, safe exports and relocated independent inspection.
5. Restricted tools and scripted demo; optional live harness only after its execution route is explicitly configured.
6. Documentation, clean judge-install rehearsal and a recorded working submission demonstration.

The original specification task produced design artifacts only. The user's subsequent request authorized and produced the offline MVP; it did not authorize publishing a repository, accepting contest terms, registering an entry, contacting organizers or paying for inference.

## 12. Demo and release acceptance

Target a roughly two-minute working demonstration, following the event's shorter published guidance:

- Show the original excerpt, focus and budget.
- Explain why a wrong-scope caveat does not count.
- Show the 35-second repair and then the 25-second compact route with its newly activated warranty condition.
- Show the 17-second infeasible outcome.
- Record an explicit operator decision, export and independently inspect the persisted case.
- If a live agent is shown, include actual tool selection and a changed-input response; otherwise label the demonstration deterministic.

The final entry must show Relate materially determining the permitted alternatives and witnesses. Do not replace graph operations with hard-coded verdicts. Runtime output, not a prepared screenshot, must show the state changes.

Before calling v1 complete: all core acceptance groups pass; exact output is independently reproduced from a relocated `.rl`; a clean installation on the stated supported platform is exercised; README explains meaningful Relate use; source license and sample ownership are documented; no secrets/private data enter the repository; and the current organizer requirements are rechecked. Earlier SDK probes do not satisfy these application/release gates.

Before expanding the prototype, compare it with an ordinary editing checklist on the same small owned excerpt. Count annotation/setup effort as well as checking and repair effort; inspect the resulting cuts against the same reviewer-authored obligations. Record omissions, invalid repairs and the editor's ability to use the exported intervals. A one-person exercise is formative evidence, not a benchmark or a claim about all creators. Predeclare what would justify continued work instead of selecting a favorable metric afterward.

Stop expansion if annotation plus planning is less useful than an ordinary editing checklist. Record that finding rather than adding a broad chatbot, renderer or unrelated graph feature to justify the project.

## 13. Evidence and unresolved limits

This is the same offline implementation contract with bundle-local evidence links. The original workspace research transcripts and private directory layout are not part of this release package.

- [Validation results](validation/RESULTS.md) distinguish tested application behavior, package checks and remaining limits.
- Packaged JSON fixtures and golden vectors are under `src/context_cut/fixtures/`; additional static specification examples are under `validation/spec-examples/`.
- Actual Relate [Python source](https://github.com/relatedb/relate/tree/b02f283c3620be87cba88703fb8d43cf6fb66a12/surfaces/relate-python), [limitations](https://github.com/relatedb/relate/blob/b02f283c3620be87cba88703fb8d43cf6fb66a12/docs/limitations.md) and [experimental-project disclaimer](https://github.com/relatedb/relate/blob/b02f283c3620be87cba88703fb8d43cf6fb66a12/README.md#L19-L23).
- JSON Schema validator methods were checked against [jsonschema 4.26.0 documentation](https://github.com/python-jsonschema/jsonschema/blob/v4.26.0/docs/validate.rst).
- Relevant prior art includes [Descript clipping](https://help.descript.com/repurpose/create-clips-from-your-content), [Descript skills](https://help.descript.com/ai-assistant/skills), [Frank Investigator](https://github.com/akitaonrails/frank_investigator/tree/118836ee2bb10b76876ddb6c2fccdd1729104d02) and Relate's [provenance recipe](https://relatedb.ai/cookbook/tool-call-provenance/). This project does not claim to invent clipping, quotation analysis or provenance.
- Annotation effort, real-editor usefulness, audiovisual continuity and a live model/tool loop remain unvalidated or unimplemented. No eligibility, public release or prize-probability claim follows from this bundle.
