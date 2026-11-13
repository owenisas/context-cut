# Context Cut submission checklist

Last updated: 2026-11-13

This checklist records preparation, not contest eligibility or a Submitted confirmation. The owner authorized publication of the reviewed standalone source bundle to [owenisas/context-cut](https://github.com/owenisas/context-cut), including the dedicated repository's initial commit and push. That approval does not cover a video upload, new legal acceptance, external contact or final Devpost submission.

## Implemented and packaged

- [x] Offline Python CLI backed by embedded `relate-db==1.0.0`, with source, schemas, fixtures, tests, `pyproject.toml`, `uv.lock` and MIT `LICENSE`.
- [x] Synthetic sample committed at `examples/power-bank/{case.rl,cut.json,cuts.csv,cut.md,manifest.json}`. The database contains the reviewed graph and complete fixture decision, not production data.
- [x] README explains single-file mode, operational graph use, prerequisites, exact sample path and first-result commands.
- [x] The same 83-test suite passed separately against editable and clean-wheel installations on Apple Silicon macOS with Python 3.15.2 on 2026-11-12. [Validation details](../validation/RESULTS.md) distinguish these runs from the later relocated-source check using existing locked dependencies.
- [x] A real scripted synthetic demo returned the 30-second repair at a 35-second budget, the 18-second repair at 25 seconds and infeasibility at 17 seconds with an 18-second minimum. Fresh-process inspection and physical packet verification completed.
- [x] Independent payload review checked file membership, privacy, supported claims and AI/dependency disclosures. Environments, caches, raw research, credentials and unrelated workspace files are excluded.
- [x] [Project story](PROJECT.md), [AI and third-party disclosure](AI-AND-DEPENDENCIES.md) and [112-second recording plan](DEMO-PLAN.md) are prepared. A recording plan is not a video.
- [ ] An additional fresh-install rehearsal of the judging bundle was deferred when disk space crossed the 100 GiB guard. Historical clean-wheel evidence is not relabeled as this unperformed rerun.

## Repository and current entry state

- [x] Public source destination approved: [https://github.com/owenisas/context-cut](https://github.com/owenisas/context-cut). Keep the repository public through judging and winner announcement.
- [x] Required topic confirmed as `relate-hackathon` in the revised November 12 [Official Rules](https://relate.devpost.com/rules), read November 13. Publication includes this topic; the earlier placeholder is obsolete.
- [x] An existing event registration was used to start a Devpost draft. The title `Context Cut` and tagline were saved; readback showed Draft, 2/5 steps done. No final Submit action was taken.
- [x] The actual event-specific form was inspected. Additional info requires the public repository root URL, Relate mode, in-repository store path, mode rationale and confirmation that the repository is public and Relate runs. Project details requires the story, Built with tags and a YouTube/Vimeo video URL.

Prepared form values are the repository URL above, mode `Single file`, and store path `examples/power-bank/case.rl`. The mode rationale is: "A single native Relate file keeps the reviewed spans, occurrence-specific context bundles and exact decision request together, so judges can reopen and recompute the cut in a separate process without the original input files or a database server." These are prepared values, not a claim that they have been saved in Devpost.

## Remaining entry materials and actions

- [ ] Record and review the working 1–2 minute screencast. The overview requests 1–2 minutes; revised rules permit a video up to two minutes or a working-demo link. The actual form requires a YouTube/Vimeo URL, so a video-free entry path is not established.
- [ ] Obtain approval for the video account, destination and upload. Verify playback without the uploader's login. A local recording or terminal log is not an accessible demo-video URL. See [Devpost video guidance](https://help.devpost.com/article/85-uploading-a-demo-video).
- [ ] Create and review a gallery thumbnail. Generic guidance accepts JPG, PNG or GIF up to 5 MB and recommends a 3:2 aspect ratio. None is supplied yet.
- [ ] Complete the story, actual technology tags and custom fields with verified values. Public project details can appear on the portfolio page. Do not invent a hosted app, video URL, team identity or eligibility attestation.
- [ ] Review actual AI and third-party-use fields with the prepared disclosure. Significant development assistance must not be omitted because runtime has no model API. The conditional `typing-extensions` exact-version license remains unverified locally.
- [ ] Obtain specific approval before any new legal acceptance, external contact or new account/data destination. Existing authentication is not approval.
- [ ] Perform final Submit only with explicit submission approval. Observe the confirmation and green Submitted state; distinguish them from Draft. See [Devpost submission guidance](https://help.devpost.com/article/122-how-to-enter-a-submission).

## Current requirements and unresolved questions

The recorded deadline is **12 December 2026 at 10:00 a.m. Hong Kong time** (02:00 UTC), from the [schedule](https://relate.devpost.com/details/dates). The recorded winner-announcement date is December 17. Recheck organizer changes before submission.

The complete revised rules were read November 13. They now specify the repository topic, a two-minute video limit and Neo4j-paid shipping to one lawful delivery address. Recipient taxes, duties, customs fees and paperwork remain applicable. Individual Hong Kong delivery and entrant eligibility are not certified.

Remaining source disagreements include new projects versus extensions and equal versus weighted judging criteria. No blanket hosted web app or live LLM requirement was found; CLI and embedded projects are contemplated. This is not organizer eligibility clearance, and the deterministic application must not be presented as a live agent.

Primary references are the [overview](https://relate.devpost.com/), [rules](https://relate.devpost.com/rules), [schedule](https://relate.devpost.com/details/dates), [resources](https://relate.devpost.com/resources) and [forum](https://relate.devpost.com/forum_topics). Reading them is separate from accepting terms or contacting organizers.

## Release claim boundary

Publishing source does not submit the hackathon entry. No real-editor usefulness trial, matching recorded source-video validation, audience-comprehension study, cross-platform certification, prize eligibility or prize guarantee has been established. The original November 12 judging ZIP and its validation records remain dated preparation evidence; the publication copy changes documentation and the root-Git-metadata exception in its integrity checker, not application behavior.
