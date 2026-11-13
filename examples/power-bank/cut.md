# Context Cut

Case: `power_bank_case`. Decision: `demo_compact` (accept).

Actor label: `fixture_operator`. Recorded UTC: `2026-11-12T11:22:49.728945Z`.

Snapshot: `sha256:6272f895342115a6301f771c1b92deed87fdd76f2d7a37d31b54f9026b81b141`.

Request: `sha256:c359eac672ef90494c5f6c6fef6591e53332c3ec8ffbbc13c8e84cecf659d9f7`.

Plan: `sha256:832828ca98d097f4ef60ce57a95432ba7e8ac5227b49194097a9f244684fdc5e`.

## Selection

Source: `power_bank_demo`. Duration: 18000 ms. Budget: 25000 ms.

Keep in source order: `s02`, `s07`, `s08`.

Add: `s07`, `s08`. Remove: `s05`, `s06`.

Intervals are half-open integer milliseconds; CSV positions are zero-based.

## Original selected text

```
Up to twice the battery life, compared with the previous model.
Acme's battery figure comes from low-power playback; we haven't repeated it. Its warranty lasts a year.
That warranty excludes wear and accidental damage.
```

## Approved context witnesses

Occurrence `battery_claim` on `s02` uses `battery_compact`.

```
The reported battery comparison needs its source and scope.
```

Complete context block: `s02`, `s07`.

Obligation `attribution`:

```
Keep manufacturer attribution.
```

Obligation `test_scope`:

```
Keep the low-power-playback scope.
```

Obligation `verification_limit`:

```
Keep the independent-testing caveat.
```

Occurrence `warranty_claim` on `s07` uses `warranty_scope`.

```
The warranty duration needs its exclusions.
```

Complete context block: `s07`, `s08`.

Obligation `exclusions`:

```
Keep the warranty exclusions.
```

## Operator reason

```
Scripted synthetic fixture acceptance; no model.
```

## Limits

This selection satisfies the supplied, version-bound reviewer constraints. It does not certify truth, annotation completeness, audience understanding, audiovisual continuity, legal compliance or permission to publish.

No speech was rewritten or generated. This is a cut list, not a video render or frame-accurate editor interchange.

The manifest checks consistency, not authenticity. Actor labels are not authentication; hashes are not signatures.
