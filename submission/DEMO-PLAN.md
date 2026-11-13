# Context Cut recording plan

Last updated: 2026-11-13

Status: recording plan only. No video has been recorded or uploaded, and no thumbnail exists. Target duration is 112 seconds, within the public 1–2 minute guidance. The timings below are presentation allocations, not measured application runtimes.

Use a terminal screen recording with spoken narration. A video-generation application, generated footage, music and a model call are unnecessary. Keep the terminal readable and show commands and their resulting output. The case is synthetic and the controller is deterministic; label the recording accordingly.

## Before recording

Work from a fresh clone or extracted bundle root in a resolved, nonsymlink directory. Follow [README.md](../README.md) for installation. If dependencies are not installed yet, the documented setup is:

```bash
UV_CACHE_DIR=.uv-cache uv sync --locked --python python3
```

That setup may download ordinary packages and is outside the recorded demo. The executed reference environment was Apple Silicon macOS with Python 3.15.2; other platforms are not certified. Do not claim that installation itself is offline on a new machine.

Create the runtime parent and request files before starting the screen recording:

```bash
mkdir -p .runtime/tmp
```

```bash
.venv/bin/python -I -c 'import json; from importlib.resources import files; from pathlib import Path; requests=json.loads(files("context_cut").joinpath("fixtures", "power-bank-requests.json").read_text()); [Path(".runtime/recording-"+str(r["budget_ms"])+".json").write_text(json.dumps(r), encoding="utf-8") for r in requests]'
```

The demo destination `.runtime/recording-demo` must not exist. For another take, choose a new destination and replace that path consistently in the commands below; do not overwrite or delete an earlier take. Use a clean terminal without account names, secrets or unrelated tabs. Disable notifications before capture.

All display commands below project fields from actual command output. They do not fabricate a verdict or supply a preselected answer. Keep the original JSON files with the recording work so an edited presentation remains traceable to the run.

## 0–10 seconds: the job and boundary

Show the project title and tagline in the root README, then the terminal. The visible label should read `Scripted offline demo · synthetic fixture · no model`.

Narration:

> Context Cut checks a proposed excerpt against reviewer-authored context constraints. This is a synthetic case and a deterministic cut-list planner.

## 10–22 seconds: run the complete offline demonstration

Run this on camera:

```bash
.venv/bin/python -I -m context_cut demo --fixture power-bank --out .runtime/recording-demo > .runtime/recording-result.json
```

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; x=json.loads(Path(".runtime/recording-result.json").read_text()); print(x["status"]); print({k:x["data"][k] for k in ("mode", "model_used", "network_used")})'
```

Expected fields are `DEMO_COMPLETED`, `mode: scripted-offline`, `model_used: False` and `network_used: False`. The demo imports a real Relate case, checks it, searches all three budgets, records a fixture decision, exports and inspects it. The flags describe this code path; they are not a network-isolation attestation.

Narration:

> This command imports a native Relate graph, runs the checks and searches, then exports and independently inspects a saved decision. It uses no model.

## 22–38 seconds: why the wrong-scope caveat fails

Display the original check and the relevant graph-derived options:

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; s=json.loads(Path(".runtime/recording-result.json").read_text())["data"]["steps"]; c=s["check_original"]; print(c["status"], c["data"]["selected_span_ids"], c["data"]["duration_ms"]); print(c["data"]["failures"]); d=s["options"]["data"]; [print(p["span_id"], p["text"]) for p in d["spans"] if p["span_id"] in ("s02", "s06")]; [print(o["occurrence_id"], [(b["bundle_id"], b["span_ids"]) for b in o["alternatives"]]) for o in d["occurrences"]]'
```

Expected: `CONSTRAINTS_UNMET`, `[s02, s05, s06]`, `17000`, and missing battery obligations `attribution`, `test_scope`, `verification_limit`. The battery alternatives are `battery_compact: [s02, s07]` and `battery_full: [s01, s02, s03, s04]`; `s06` is not a battery-context bundle member.

Narration:

> The original cut is seventeen seconds. Its caveat concerns a separate cable test, so the battery claim still lacks attribution, test scope and a verification limit. Relate stores which complete context blocks apply to that exact occurrence.

## 38–49 seconds: the 35-second repair

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; r=json.loads(Path(".runtime/recording-result.json").read_text())["data"]["steps"]["plan_35000"]; p=r["data"]["proposals"][0]; print(r["status"], "permitted:", r["data"]["search"]["feasible_count"]); print({k:p[k] for k in ("selected_span_ids", "duration_ms", "added_span_ids", "removed_span_ids")})'
```

Expected: `FEASIBLE`, 22 permitted selections, `[s01, s02, s03, s04, s05, s06]`, `30000` ms, three additions and no removals.

Narration:

> With thirty-five seconds available, the top repair adds battery context without removing original spans. It lasts thirty seconds; minimum change ranks before duration.

## 49–72 seconds: change to 25 seconds and follow the new claim

Run the planner again against the persisted graph with the 25-second request:

```bash
.venv/bin/python -I -m context_cut plan --case .runtime/recording-demo/workspace/power_bank_case.rl --request .runtime/recording-25000.json > .runtime/recording-plan-25.json
```

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; r=json.loads(Path(".runtime/recording-plan-25.json").read_text()); p=r["data"]["proposals"][0]; print(r["status"], "permitted:", r["data"]["search"]["feasible_count"]); print({k:p[k] for k in ("selected_span_ids", "duration_ms", "added_span_ids", "removed_span_ids")}); print(p["assembled_text"]); print(p["witnesses"])'
```

Expected: `FEASIBLE`, 7 permitted selections, `[s02, s07, s08]`, `18000` ms; add `s07/s08`, remove `s05/s06`. The displayed witnesses bind `battery_claim` to `battery_compact` and `warranty_claim` to `warranty_scope`.

Narration:

> At twenty-five seconds, the top repair uses eighteen seconds: the battery statement, compact context and warranty exclusion. The compact span introduces a one-year warranty claim. That activates its own obligation, so the exclusion must stay too. The planner preserves the original wording.

## 72–85 seconds: a 17-second budget cannot fit

```bash
.venv/bin/python -I -m context_cut plan --case .runtime/recording-demo/workspace/power_bank_case.rl --request .runtime/recording-17000.json > .runtime/recording-plan-17.json
```

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; r=json.loads(Path(".runtime/recording-plan-17.json").read_text()); print(r["status"], r["data"]["infeasibility_reason"]); print(r["data"]["search"]); print("proposals:", r["data"]["proposals"])'
```

The first command intentionally exits 3, an evaluated domain result. Run the display command afterward; do not chain it with `&&` or use a shell that stops on this expected nonzero exit.

Expected: `INFEASIBLE`, `BUDGET_TOO_SMALL`, `complete: True`, 256 focal candidates evaluated, zero feasible selections, `minimum_context_valid_duration_ms: 18000`, and no proposals.

Narration:

> At seventeen seconds, no permitted repair fits. The complete search proves an eighteen-second minimum for this reviewed section and focal statement.

## 85–103 seconds: inspect the persisted handoff

```bash
.venv/bin/python -I -m context_cut inspect --case .runtime/recording-demo/packet/case.rl --decision-id demo_compact > .runtime/recording-inspection.json
```

```bash
.venv/bin/python -I -m context_cut verify-packet --packet .runtime/recording-demo/packet > .runtime/recording-verification.json
```

```bash
.venv/bin/python -I -c 'import json; from pathlib import Path; i=json.loads(Path(".runtime/recording-inspection.json").read_text()); v=json.loads(Path(".runtime/recording-verification.json").read_text()); print(i["status"], i["data"]["decision_id"], i["data"]["proposal"]["selected_span_ids"]); print("actor label:", i["data"]["actor_label"]); print(v["status"], "semantic_inspection:", v["data"]["semantic_inspection"]); print(sorted(p.name for p in Path(".runtime/recording-demo/packet").iterdir()))'
```

Expected: `DECISION_VALID`, `demo_compact`, `[s02, s07, s08]`, synthetic actor label `fixture_operator`, then `PACKET_VALID` with `semantic_inspection: False`. The packet contains `case.rl`, `cut.json`, `cuts.csv`, `cut.md` and `manifest.json`.

Narration:

> The demo recorded an explicit fixture acceptance, not a human identity check. A new process recomputes that decision from the exported Relate case. A separate packet check verifies file consistency. The sample bundle includes the case and readable cut list for inspection.

## 103–112 seconds: close on the supported claim

Show the sample's readable cut list and the root README's limitations. Do not show private account or submission pages.

Narration:

> Passing means satisfying supplied annotations, not certifying truth or audiovisual continuity. Editor usefulness still needs a real-case trial.

## Recording acceptance

Review the finished screen recording before any upload. Confirm the actual duration is 90–120 seconds, text is legible, speech matches the run, and the 17-second domain result is not presented as a crash. Keep the synthetic/offline label and the limits. Do not replace runtime outcomes with staged screenshots or call the scripted fixture acceptance a live-agent approval.

If a command fails, stop and diagnose it rather than narrating the expected result as observed. A successful earlier run does not establish that this take succeeded. A terminal recording is sufficient; rendering a video, creating a thumbnail and uploading it remain separate unfinished steps. Any public upload requires operator approval for the chosen account and destination.
