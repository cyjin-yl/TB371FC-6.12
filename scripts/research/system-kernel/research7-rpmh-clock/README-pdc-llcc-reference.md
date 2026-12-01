# PDC and LLCC reference diagnostic: retained SPMI boundary

## Actual outcome

The independently named PDC+LLCC reference diagnostic ran the unchanged
kernel02 Image, 84-module cohort, minimal03 initrd, external 80e DT and PR111
board emulator. It proceeded beyond the preceding LLCC `COMMON_STATUS0`
failure and reached the SPMI PMIC-arbiter probe. The first read of
`PMIC_ARB_VERSION` at physical `0x0c440000` caused a synchronous external
abort. The guest did not reach the diagnostic PID1 or any of its nine markers.

The result is **failed**. The earlier successful virt03 signature test remains
a separate result in [the preceding runtime evidence](README-fresh-minimal-runtime.md).
This run provides neither board supplier-module acceptance nor a new signature
positive/negative result.

| Observation | Recorded value |
|---|---|
| Diagnostic profile | `tb371fc-pdc-llcc-reference` |
| QEMU interval | 2026-12-01 12:02:58.389033 to 12:03:07.757426 UTC |
| Realized processor inventory | Eight application processors plus the fixed GMU Cortex-M3; exact inventory gate passed |
| QMP sequence | Capabilities, paused status, all CPU entries, then `cont` |
| Guest markers | Zero |
| Failure | `spmi_pmic_arb_probe+0x9c/0x228`; synchronous external abort |
| Direct QEMU child | PID 137, exit 0, actually reaped, owned process group empty |
| Host runner / admission shell | Failed; outer exit 1 |
| Normal success-only QMP quit and post-guest qualification | Not reached |

The zero child exit is not diagnostic success. The kernel stopped before the
required ledger, and the host runner retained
`ValueError('QEMU exited before its complete guest ledger')`. There was no
QMP `quit` request. The complete serial log, stderr, command/cleanup receipt
and outer status remain available, including the preceding AOSS QMP magic
mismatch and probe error `-22`.

## Explicit reference scope

The only additional emulator selection relative to the PDC-only reference
attempt is its already implemented LLCC reference property:

```text
-M tb371fc,ufs-enabled=off,hyp-timer-ppi=10
-global qcom-pdc.reference-version=0x20000
-global qcom-sm8250-llcc.enabled-reference=on
```

The unchanged diagnostic runs under TCG with multiple threads, eight application
CPUs, 8192 MiB of logical guest RAM, no disk/NIC, and a 600-second guest
deadline. It uses the fixed portable ELF loader and runtime-library copies.
The owner retains its foreground SSH/admission/Docker/QEMU chain. No RAM
preallocation, resource increase, retry with a different CPU, driver disable,
DT patch or emulator rebuild was used.

The PDC value is the pre-existing v2.0 digital reference. The LLCC switch
selects the existing four-bank digital reference, whose reset HW_INFO value is
zero; this is not physical version capture. The pinned model still documents
unknown MC identity and excludes a cache/coherence data path and performance
qualification. Source and documentation at the exact emulator commit are:

- [LLCC implementation](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/hw/misc/qcom-sm8250-llcc.c):
  27,536 bytes, SHA-256
  `fd788ac0b00d6b6ca0ae9d6300ffb0092571bbe656d2fa26f0b5548131a5d002`.
- [LLCC model contract](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/tb371fc/docs/llcc-sm8250.md):
  15,308 bytes, SHA-256
  `99e0850bc3917cd609a0cd598916855696e7e34b996348355249820a8160c0db`.

The new runner uses its own schema, source and output namespace. It always
records `llcc_reference_enabled=true`,
`llcc_hardware_version_observed=false`,
`cache_coherence_verified=false`,
`pdc_version_observed_on_physical_device=false`,
`emulated_pdc_reference_version=131072` and
`default_board_profile_qualified=false`.
It refuses both the default-board and previous PDC-only output namespaces.
The original marker, inventory, signature, current-container, source,
loader, resource and process-lifecycle checks are retained.

## Exact SPMI first access

The actual kernel source is retained in the archive as
`kernel-source/spmi-pmic-arb.c`: 51,817 bytes, SHA-256
`00627b9e861efcd6e9e5d2e99066910add9ab0edc8cadffdfe7f501f461a6efb`.

Its `PMIC_ARB_VERSION` offset is `0x0000`. The probe gets the DT resource named
`core`, maps it, then reads `core + PMIC_ARB_VERSION` at source line 1818.
The exact 80e DT node `/soc@0/spmi@c440000` names its first resource `core`,
at `0x0c440000 + 0x1100`, with `qcom,ee=0` and `qcom,channel=0`.
The mapping rounds out to a page boundary; the DT resource is not a 0x2000-byte
window. The exception's load instruction `b9400015`, the current mapped
base in x0, the physical resource base and the call stack agree with this
first 32-bit version read.

At fixed QEMU commit `3afcce0759c13ce3147e24e47b701d9059a3c365`,
the [board implementation](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/hw/arm/lenovo-tb371fc.c)
defaults to `spmi-profile=off` and returns without instantiating the SPMI
device. Thus this first SPMI read has no device response. This differs from
the earlier default PDC and LLCC cases, whose mapped devices deliberately
returned transaction errors.

The [SPMI implementation](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/hw/misc/qcom-spmi-pmic-arb.c)
and [model contract](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/tb371fc/docs/spmi-pmic-arb.md)
describe a separate, existing `spmi-profile=reference` board selection.
That selection was **not used in this run**. Its v5 version/APID/owner/PMIC
identity data must not be mistaken for captured native hardware identity,
and arbiter behavior alone would not establish PMIC-child or analog behavior.
The present archive does not claim that any later reference experiment ran.

## Input and result identities

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Runner actually copied into C2 | 21,505 | `b37a24fc5aafe8e08b551b10564e631050dce6ccad7e8c8e63c0746913fbd6c0` |
| Original guest result | 89,298 | `3705e00cf309ed94f51e362d9d7ae1cd6eb7ede18088047a41cfa28fd379c4da` |
| Original serial log | 43,732 | `7f497a7f4e8a6a3cb4c2de79a776e32057a1338fb79b8fa9ed6dcc2b2d7de533` |
| C2 source-copy receipt | 2,204 | `fd1790dbcc9f282762bd4970fad13de65ace2e13d4b3e4c9d5e3227d5897bf0a` |
| Original 24-test log | 3,167 | `8292134d0245f1e80cfe062291a2f74e8b51c73e2af461ebaaf2f73ee0134694` |

The payload cohort remains Image
`b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490`,
initrd
`8f4a2816ca6129095229191af160a3ded9f6e6df81137567fdcdfc55c45fc06c`,
DT
`80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476`
and board QEMU
`e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8`.
Its original construction provenance remains #50 development source02/kernel02.
The fixed restart helper remains
`4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88`.
The historical live-qualification failure is retained; no old receipt or
metadata was rewritten, and no artifact was re-signed. The prelaunch sealed
cohort/current-epoch checks passed; this failed guest did not reach the
success-only post-guest validation.

## Tests and publication

The original media-container test execution passed all 24 cases in 0.006
seconds. It retains the ledger and exact actual-QMP inventory negatives and
adds a refusal to reuse the PDC-only reference output namespace. The fixture
remains the actual native01 and virt03 QMP data already published with #56.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B \
  scripts/research/system-kernel/research7-rpmh-clock/test_fresh_minimal_guest_pdc_llcc_reference.py -v
```

CI repeats only these parser/scope tests and archive/source identity checks;
it does not launch a guest. The deterministic
[archive and manifest](../../../../docs/research/2026-12-01/evidence/pdc-llcc-reference/manifest.json)
contain 13 ordinary members: eight independently copied original inputs,
their exact-integer copy receipt, the source summary/test log/minimal diff,
and the actual read-only driver/DT observation. Every original failure is
retained. The archive is an increment on main
`922471cc3645bb6e5cae3e79a19b9b86e81b3ff1`, tree
`3b6584cade3b72b44752b50994656d671d036830`.

Physical-device, default-board, supplier insertion, platform-probe,
clock/power/display, cache/coherence, full Fedora and SELinux runtime
qualification remain false. These diagnostic/publication consumers did not
read or copy the private signing key.
