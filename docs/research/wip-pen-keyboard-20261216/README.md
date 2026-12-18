# WIP: pen + keyboard preparation (stopped mid-work, 2026-12-16)

Salvaged from an interrupted source-only task. **Unreviewed, untested, not
compiled as far as is known, never run on hardware.** No report was produced,
so the reasoning behind each patch is not recorded.

- `0031`–`0034-input-nt36523-*.patch`: draft pen fixes. The numbers collide
  with the audio patches 0031/0032 already in `mainline-port/backports/` and
  must be renumbered before use.
- `icc-producer-nt36523-pen.mbox`: draft producer commit; its tree id was not
  computed and the producer tests were not confirmed to pass.
- `tracked-changes.diff`: uncommitted edits to the platform diag DTS
  (keyboard node work) and the cohort roots.

Review everything against `docs/research/2026-11-23/input-and-pen.md` before
building.
