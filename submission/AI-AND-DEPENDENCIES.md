# AI assistance, dependencies and source ownership

Last updated: 2026-11-12

Local disclosure draft for Context Cut 0.1.0. The source license is [MIT](../LICENSE); dependencies retain their own licenses.

## Significant AI use during development

Claude Code and agent workflows assisted research, prior-art comparison, specification, code, tests, review and documentation. This was significant development assistance, not merely spelling correction. The submission description should retain that disclosure.

The development record does not provide a complete inventory of upstream model versions, service tiers or inference providers across those workflows. None is inferred here from the tool's name or a saved default. No provider key or credential belongs in the bundle or disclosure.

## Deterministic application runtime

Context Cut's implemented runtime has no model API, inference SDK, embedding service or live model/tool loop. It uses Python, Relate and local schema validation to evaluate explicit annotations and search a finite set of selections. The reference demonstration is scripted, uses owned synthetic fixtures and records a labeled fixture acceptance. It is not an autonomous editorial decision or a live AI-agent demonstration.

Initial dependency setup may download ordinary Python packages and build requirements. After setup, cut checking, planning, export and inspection operate locally without an inference account or application network dependency. The offline runtime checks do not constitute a network packet-capture or operating-system sandbox attestation.

## Locked runtime dependencies

Versions below come from the bundle's [uv.lock](../uv.lock). License findings were checked on 2026-11-12 against the exact installed distribution metadata where available. `License-Expression` is the package publisher's metadata, not a separate legal audit. The Relate wheel's included license was also inspected.

| Package | Version | Role | License and verification basis |
| --- | --- | --- | --- |
| `relate-db` | 1.0.0 | Direct dependency; native embedded graph engine | Apache-2.0. Installed `METADATA` declares the Apache Software License classifier; its included `licenses/LICENSE` states Apache License, Version 2.0. |
| `jsonschema` | 4.26.0 | Direct dependency; Draft 2020-12 validation | MIT, verified in installed `License-Expression`. |
| `attrs` | 26.1.0 | Transitive dependency of schema/reference packages | MIT, verified in installed `License-Expression`. |
| `jsonschema-specifications` | 2025.9.1 | Transitive dependency of `jsonschema` | MIT, verified in installed `License-Expression`. |
| `referencing` | 0.37.0 | Transitive dependency of `jsonschema` and its specifications package | MIT, verified in installed `License-Expression`. |
| `rpds-py` | 2026.9.1 | Transitive dependency of schema/reference packages | MIT, verified in installed `License-Expression`. |
| `typing-extensions` | 4.16.0 | Conditional transitive dependency of `referencing` for Python below 3.13 within the supported version range | License check unverified for this exact version. It is locked but was not installed in the tested Python 3.15.2 environment; exact-version license metadata was not available locally for inspection. |

The application itself is `context-cut` 0.1.0 under MIT. `setuptools==80.9.0` is a pinned build requirement in [pyproject.toml](../pyproject.toml), not a runtime dependency in `uv.lock`; its cached distribution `METADATA` has `License-Expression: MIT`. Python's standard library supplies CLI parsing, JSON, hashing, CSV, filesystem operations, search support and `unittest`. `uv` is the setup/lock tool, not an imported application dependency.

This table covers the Python dependency entries in `uv.lock`, plus the declared build backend. It is not a complete audit of native engine components, vendored build-tool components, the Python distribution or the `uv` executable. Preserve the notices supplied by their upstream distributions. No third-party license text is replaced by the project's MIT license, and this document makes no blanket license-compliance certification.

## Project source and fixtures

The Context Cut source, schemas, tests, documentation and power-bank fixtures are included under the root MIT license. The fixture is project-authored synthetic material. Its fictional manufacturer and statements do not describe a real product test, customer or reviewer. The `.rl` sample contains that synthetic text and its annotations, not private recordings or credentials.

No third-party source was copied from the comparator projects. Installed dependencies are used as packages. Prior art was researched; Context Cut does not claim to invent clipping, quotation-context analysis, provenance or constrained selection.

## Closest researched prior art

1. [Descript: Create clips from your content](https://help.descript.com/repurpose/create-clips-from-your-content). Descript documents clip generation with selection criteria and context; its [skills documentation](https://help.descript.com/ai-assistant/skills) also covers reusable editing instructions. Guided clipping and reviewer instructions alone are not a novelty claim for Context Cut.
2. [Frank Investigator, inspected source revision](https://github.com/akitaonrails/frank_investigator/tree/118836ee2bb10b76876ddb6c2fccdd1729104d02). The inspected quotation and contextual-gap services examine quotations and omissions; a headline service generates revised headlines. They are relevant precedents for context analysis.

The bounded project contribution is the implemented combination of occurrence-specific approved blocks, exhaustive timed repair, scoped infeasibility and an independently inspectable case. The researched guides and services do not establish that no comparable implementation exists elsewhere. No new general method or exhaustive novelty search is claimed.

## Copy for an AI/third-party-use field

Context Cut was developed with significant assistance from Claude Code and agent workflows across research, specification, implementation, tests, review and documentation. Its runtime is deterministic Python and invokes no model API. It uses Relate 1.0.0, jsonschema 4.26.0 and the transitive packages recorded in uv.lock, with their original licenses. The source and project-authored synthetic fixtures are MIT-licensed. Descript and Frank Investigator were researched as prior art; no comparator source was copied. Exact upstream development model versions, tiers and providers have not been fully inventoried, and no such inventory is asserted.
