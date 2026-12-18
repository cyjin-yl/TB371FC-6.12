# TB371FC input and isolated ADSP: one signed diagnostic build

2026-12-16 UTC · integration of #158 (`692b70d3`), #159
(`87a122ed`), #160 (`76df2237`) on #155 (`1b1b619`). Source and
DTB qualification only unless a separate CI receipt says otherwise.
This draft does not modify or deploy r37, and leaves the original
platform workflow and default recipe untouched.

## One source tree and one signing key

- Recreate the existing charger producer first (operations 1–45), then
  its pinned speaker extension (46–47), then the new passive-generation
  pen operation (48). The producer verifies both modified input driver
  preimages and postimages. Do **not** stack the 0026–0028 or #155 WIP
  pen patch series. Generation remains `-1` in the signed candidate.
- The keyboard variant reuses the existing SE13/0x60 wiring and operation
  10. The sealer adds `i2c_hid_of` and `gpi` on the reviewed config
  and requires the exact installed module tree from the single Image.
- Both DTBs are compiled from the source-check's retained board DTS and
  the same pinned Linux 6.12.114 archive. The compiled input-safe variant
  enables SE13 and retains the digitizer. The isolated ADSP variant is
  identical except for the ADSP status. **Both disable the charger,
  the ASoC card, SE15 and all four amplifier nodes.** The input-safe DTB
  also disables ADSP.
- The dedicated sealing path verifies signed module identities and their
  dependencies before moving the charger and TFA98xx codec out of
  `lib/modules` into `manual-only/`. It regenerates and verifies
  depmod indexes without them. Neither is a load instruction. No
  firmware, amplifier container, recovery image or initramfs is included.
  Never mix components with an older artifact or reuse its module indexes.

## Source-only replay

Use the pinned archive and historical Git objects documented in
[the speaker recipe](speaker-cohort-20261216.md). Perform its producer
preparation through `speaker_cohort.py prepare`, then:

```sh
python3 -B "$S/input_audio_cohort.py" prepare --producer "$P"
python3 -B "$B" source-check --l3-icc-memory-snapshot --pm8150b-charger \
  --speaker-diagnostic --input-audio-diagnostic --kernel-archive "$KERNEL" \
  --output "$W/source-check"
R="$W/source-check/prepared/prepared-source.json"
python3 -B "$S/input_audio_cohort.py" dtbs --producer "$P" \
  --kernel-archive "$KERNEL" --source-check-receipt "$R" --output "$W/dtbs"
python3 -B "$S/test_input_audio_cohort.py" "$P" "$R" "$W/dtbs"
```

Expected producer tree: `5693894a425758f14628159248d8e3f334cf3a5e`.
Local source target-inventory SHA-256:
`d932eb6784fe7449f504af2674ccf5084bcad7191a68dc4b1db32278879a4f3d`.
Both DTB SHA-256 values below were produced by the hosted gate, whose
`device-tree-compiler` is Ubuntu noble apt's `1.7.0-2build1`; the workflow
installs that package without pinning a version, so a local replay needs
the same `cpp -nostdinc -undef -D__DTS__` preprocessing and the same dtc
before a byte mismatch may be read as source drift. input-safe SHA-256
`19177ed24fec8b95cdcfa698fe1a8d45798e5deb643fc1c87e6b75087f494009`
(173367 bytes) and ADSP-only SHA-256
`acc3a07e88f253577dc5e04071a203b96ff90493af088fe6b496639ca7df041d`
(173363 bytes); each is recorded with its byte count and status policy
in the code-only artifact's `dtb/dtbs.json`, which the seal step
re-verifies against the compilation output.
Decompiled diff: a single status value. The source, keyboard, pen and
integration checks run both ordinary Python and `-O`; quarantine test
fixtures are synthetic, not actual signed modules.

## Hosted gate

[The isolated workflow](../../.github/workflows/tb371fc-input-audio-cohort.yml)
takes the source gate and both DT checks first, builds one Image (job
parallelism 2), then checks actual signatures, module indexes and closure
and emits a code-only artifact. A branch-and-path-scoped marker gates
the first run; other PR pushes do not run the heavy build. Check
`input-audio-source-check.json`, `speaker-icc-receipt.json`,
`input-audio-diagnostic.json` and `dtb/dtbs.json` together.

A green CI build does not mean real inking, cover keys or speaker output
work. Later, with separate hardware approval, use input-safe first and
verify inking/cover events. Use ADSP-only for isolated remoteproc/APR
bring-up. Four-channel playback is still out of scope: the exact stock
firmware and amp variant, stream routing/calibration and register safety
require separate device-local verification. The MTP guard is partial.
