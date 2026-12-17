# TB371FC speaker diagnostic: source and signing path

2026-12-16 UTC · based on #155 at `1b1b619`. **Source checked, not built,
booted, or heard.** The ordinary platform workflow, its trigger, the platform
DTB and the r37 image are unchanged. This is a separate diagnostic profile,
not a module update for the already-signed r37 kernel.

The [earlier preparation notes](audio-speaker-prep-20261216.md) say the audio
roots were added to `EXTRA_ROOTS`; they were not in the committed platform
sealer. Adding those roots alone would leave a machine driver with no primary
TDM setup and a baseline TFA98xx codec that could attempt persistent writes.
Instead the new producer enforces both patches after the stock 43 steps,
memory snapshot (44), and charger (45):

| Step | Patch | Checked target |
| --- | --- | --- |
| 46 | 0031: primary RX, 48 kHz, four 32-bit slots | `sound/soc/qcom/sm8250.c` |
| 47 | 0032: refuse KEY2 unlock, set_mtp and mtp_set | `sound/soc/codecs/tfa98xx-downstream/tfa_dsp.c` after steps 8 and 27 |

Both patch hashes and before/after target hashes are fixed. The build demands
a matching source-only receipt. The dedicated sealer requires fourteen audio
roots plus the existing codec, uses the original signed dependency checks,
then checks all three guard markers in the codec payload. It emits
`speaker-diagnostic.json` and `speaker-icc-receipt.json`, not a Wi-Fi boot
manifest or module load plan. Never pass this build to the ordinary sealer
or copy its module tree wholesale into a running system.

## Reproduce the source gate

Use a fresh detached checkout of the historical producer with its historical
source objects available, the platform branch and the Wi-Fi helper pinned by
[the platform workflow](../../.github/workflows/r34-signed-platform.yml).
Supply a disposable directory `W`, a pre-verified Linux 6.12.114 archive
`KERNEL` and a local Git identity for disposable commits. Run from the
platform checkout:

```sh
set -eu
P="$W/producer"
S="$PWD/scripts/research/r34"
WIFI="$W/seal-r34-wifi-cohort.py"
git worktree add --detach "$P" bf6038b13a3483406a99a3eee9647f9ae67e392d
git -C "$P" am -q "$S/icc-producer-pm8150b.mbox"
git show 37b45dfc8078ebc9a9ca386a320f0ed7dc12dd65:scripts/seal-r34-wifi-cohort.py > "$WIFI"
python3 -B "$S/speaker_cohort.py" prepare --producer "$P"
B="$P/scripts/research/build/icc_kernel_bundle.py"
R="$W/source-check/prepared/prepared-source.json"
python3 -B "$B" source-check --l3-icc-memory-snapshot --pm8150b-charger \
  --speaker-diagnostic --kernel-archive "$KERNEL" --output "$W/source-check"
python3 -B "$S/test_speaker_cohort.py" "$P" "$R"
python3 -B -O "$S/test_speaker_cohort.py" "$P" "$R"
```

The required Git objects include source commit
`920e1db2525283d98831803c4be2ee217c396aa6`; a single-branch shallow checkout
is not sufficient. Preparation refuses a dirty checkout or a branch and
requires the charger tree `072a726910bdee5d985b7a709750cd2f630f8a52`.
The resulting producer tree is `d228e25d730f83560b2fb58848f344554517c5c7`.

## Later, only on a separately scheduled build worker

Use the pinned toolchain and binutils archives and host dependencies from
the platform workflow. Keep the same producer checkout and source-check
directory throughout. The normal and optimized ICC producer contract tests
must pass before compilation. This example does not run on push.

```sh
python3 -B "$P/scripts/research/build/test_icc_kernel_bundle.py"
python3 -B -O "$P/scripts/research/build/test_icc_kernel_bundle.py"
python3 -B "$B" build --l3-icc-memory-snapshot --pm8150b-charger \
  --speaker-diagnostic --venus-core-modules --kernel-archive "$KERNEL" \
  --toolchain-archive "$TOOLCHAIN" --binutils-archive "$BINUTILS" \
  --source-check-receipt "$R" --jobs 2 --output "$W/build"
python3 -B "$S/speaker_cohort.py" seal --producer "$P" --wifi-seal "$WIFI" \
  --source-check-receipt "$R" --build "$W/build" --output "$W/speaker-public"
```

## Boundaries

- The two actual 47-step source checks (ordinary and Python `-O`) on Linux
  6.12.114 yielded the same target inventory:
  `6e1d0aa58837cb76dbf6e945a2659be7503ddfc8a7f954741032d644cf2ff379`.
  Baseline IKCONFIG has all 14 providers and TFA98xx as modules. The manifest
  unit test uses synthetic bytes; it is **not** a real CMS verification.
- No change here enables remoteproc, I²C15, the codec or amplifier reset.
  Stock records place four TFA98xx clients at 0x34–0x37 on I²C15. Their
  revision and physical channel mapping remain unconfirmed. The proposed
  path is MultiMedia1 → Q6 routing → primary TDM RX → four codecs.
- No ADSP image or QS container is bundled. The MTP patch does not prevent
  arbitrary container writes; marker checks are not an assurance of amplifier
  safety. Do not load a codec or attempt playback on this evidence. Next
  steps are a paired signed build and a separate, supervised DSP-only test
  with amplifiers excluded; see the original safety notes.
