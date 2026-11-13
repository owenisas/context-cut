# Included judging sample

Last updated: 2026-11-13

`power-bank/` is a fresh application-generated packet containing exactly `case.rl`, `cut.json`, `cuts.csv`, `cut.md` and `manifest.json`. The native Relate store is deliberately included in this repository and bundle and is exempted from the project's general database ignore rule.

All text and annotations are project-authored synthetic examples. No real manufacturer's performance, warranty or independent testing is asserted. The actor label `fixture_operator` denotes a scripted reference decision, not authenticated human approval.

The accepted fixture proposal is an 18-second cut under a 25-second budget. It retains the battery statement's reviewed context and the warranty exclusion activated by the compact context option. The `.rl` file also retains the original graph constraints and complete decision request/proposal, so it can be independently inspected after its producing process exits.

From the project root after dependency setup:

```bash
.venv/bin/python -I -m context_cut inspect --case examples/power-bank/case.rl --decision-id demo_compact
```

```bash
.venv/bin/python -I -m context_cut verify-packet --packet examples/power-bank
```

Expected statuses are `DECISION_VALID` and `PACKET_VALID`. Physical hash consistency is not authenticity; semantic constraint compliance is not factual or publication clearance.
