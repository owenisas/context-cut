# Context Cut

Last updated: 2026-11-13

Tagline: Repair a timed excerpt against reviewed context constraints, or show why it cannot fit.

Draft submission copy for the offline MVP, version 0.1.0. This document is not confirmation of a submitted Devpost entry. Start with the repository's [root README](../README.md) to run the project.

## The editing job

Context Cut is a Python CLI for a factual-video creator handing a reviewed transcript section to an editor. The creator supplies original spans, timecodes and explicit context annotations. Given a proposed excerpt, an exact focal statement occurrence and a duration budget, Context Cut checks the selection and searches for a permitted repair. Its output is an ordered cut list with original text, source intervals and explanations tied to the annotations.

A passing cut satisfies those supplied constraints. It does not establish factual truth or prove that the annotations are adequate. The application does not transcribe audio, generate replacement wording, play or render video, or publish anything.

## What connects to what, and why Relate

The embedded Python integration uses the real Relate 1.0.0 engine. A case contains immutable transcript snapshots. Each snapshot has ordered spans; spans express claim occurrences; occurrences require obligations such as attribution or test scope. Reviewer-approved bundles apply to a particular occurrence, cover its complete obligations and require an ordered block of spans. A saved decision links the accepted selection and its bundle witnesses to the exact snapshot and request.

These relationships drive the check and repair. The application reads the normalized graph, reconstructs and validates its contents, then evaluates candidates against its approved bundles. It does not retrieve a preselected answer from a JSON blob. Adding a span can activate another occurrence and require another context block.

Relate's single-file native case makes that relationship model portable: the `.rl` contains the source text, annotations, snapshot history and complete saved decision. A fresh process can reopen it and recompute the accepted selection without the original import or request files. No database server or cloud account is required. Relate is useful here for inspecting the paths from a retained statement to its obligations and permitted context; the bounded selection search itself is Python code. A relational implementation would also be possible.

The repository's sample packet is at `examples/power-bank/`, with `case.rl`, `cut.json`, `cuts.csv`, `cut.md` and `manifest.json`. That directory is tracked source material, not just an ignored runtime output.

## Before and after on the synthetic case

The project-authored power-bank example has nine spans, two context-bearing occurrences and three approved bundles. Acme is a fictional manufacturer in this fixture; these are not product test results.

The original 17-second selection is `[s02, s05, s06]`. It keeps the battery statement in `s02`, port commentary and an independent-testing caveat about a separate cable test. The check returns `CONSTRAINTS_UNMET`: that cable caveat does not satisfy the battery occurrence's attribution, test-scope and verification-limit obligations.

| Requested budget | Executed result | Top-ranked selection | Duration |
| --- | --- | --- | --- |
| 35 seconds | `FEASIBLE`; 22 permitted selections | `[s01, s02, s03, s04, s05, s06]` | 30 seconds |
| 25 seconds | `FEASIBLE`; 7 permitted selections | `[s02, s07, s08]` | 18 seconds |
| 17 seconds | `INFEASIBLE`; `BUDGET_TOO_SMALL` | No selection fits; the minimum permitted duration is 18 seconds | None |

The 35-second result adds the full approved battery context without removing the original spans. The 25-second result adds `s07` and `s08`, and removes `s05` and `s06`. Its unchanged source text is:

> Up to twice the battery life, compared with the previous model.
>
> Acme's battery figure comes from low-power playback; we haven't repeated it. Its warranty lasts a year.
>
> That warranty excludes wear and accidental damage.

The compact battery context in `s07` introduces a warranty claim. Selecting it also requires `s08`, the warranty exclusion. The planner checks every activated occurrence, not only the requested focus.

## Implementation and evidence

The MVP handles one source section with at most twelve whole spans. It exhaustively searches source-ordered selections containing the focal occurrence and returns up to three proposals. Ranking minimizes changed span IDs, then additions, duration and the source-index tuple. This is a declared minimum-change objective, not a claim to choose the best editorial or shortest cut.

An approved bundle must be contiguous in the selected sequence. A source gap may be omitted, but another selected span cannot interrupt the approved block. Pending review blocks a feasibility verdict. Interrupted searches and engine failures do not become infeasibility claims.

The implementation includes strict JSON Schema validation, content-bound snapshot and proposal digests, explicit Relate transactions and connection closure, immutable revisions, recomputed operator decisions, and fresh-directory packet export. `inspect` opens the graph and recomputes a decision; `verify-packet` checks physical hashes and cross-file consistency without opening Relate. Hashes are not signatures, and an actor label is not authenticated identity.

On 2026-11-12, the same 83-test suite passed separately against editable and clean wheel installations on Apple Silicon macOS with Python 3.15.2. The clean installed wheel ran the demo outside the source directory. A relocated packet passed fresh semantic inspection and physical verification after the original producer path was renamed. These are local implementation checks, not a real-editor trial or cross-platform certification.

## What the build established, and what remains open

The fixture demonstrates why a qualification must belong to a specific statement occurrence and why a repair must check claims it introduces. The handoff also needs the complete request and decision bindings; a saved verdict alone is insufficient for independent inspection.

The main unresolved product question is whether annotation plus planning is more useful than an ordinary editing checklist. No editor usefulness trial, customer validation, audience-comprehension study or audiovisual continuity review has been completed. The synthetic timecodes are not evidence of a matching recorded source video. Other Python/platform combinations, large corpora and production durability remain unverified; Relate is an experimental Neo4j Labs project.

Development used significant AI assistance, described in [AI and dependencies](AI-AND-DEPENDENCIES.md). Runtime is deterministic and has no model API. There is no implemented live model-driven agent, hosted web application, recorded demo video or thumbnail. No global novelty, eligibility clearance, Hong Kong prize delivery or winning probability is claimed.

## Technology tags

Python, Relate, Cypher, JSON Schema, uv.

These describe the implemented project. They are not a verified list of private-form tag options. The project does not run a Neo4j server, a web frontend or a live LLM.

## Submission-description copy

We built Context Cut to check a proposed factual excerpt against reviewer-authored context constraints and return an ordered, timecoded repair. It preserves the exact focal statement and original wording, or reports that no permitted selection fits the requested budget.

We use embedded Relate to connect transcript spans, claim occurrences, required qualifications, approved context blocks and saved decisions in one inspectable `.rl` file. Python searches the bounded selections using the graph-derived constraints. In the synthetic power-bank case, a cable-test caveat cannot qualify a battery claim. A 35-second budget produces a 30-second repair; a 25-second budget selects an 18-second compact route whose new warranty claim also needs its exclusion. At 17 seconds, the complete search reports an 18-second minimum and no feasible repair.

We implemented a CLI, independent decision inspection and JSON, CSV and Markdown cut-list export. The 83-test suite passed in editable and clean wheel installations on the stated macOS/Python setup. We used Claude Code and agent workflows during research, specification, implementation, testing, review and documentation; the application itself calls no model. The current evidence is an offline synthetic demonstration. It does not establish factual accuracy, editorial usefulness or audiovisual continuity, and it does not include rendered video or a live-agent loop.
