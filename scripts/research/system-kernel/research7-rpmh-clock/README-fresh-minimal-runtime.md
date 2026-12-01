# Fresh minimal runtime diagnostics: virt03 and explicit board boundaries

## Observed result

The sealed kernel02 Image and minimal03 initrd booted on the repaired two-core
Cortex-A77 `virt` machine on 2026-12-01. The guest completed all nine ordered
markers, including the live signature-enforcement sysfs check, hashes for all
84 module payloads, rejection of the unsigned autofs4 sample with
`-EKEYREJECTED` (`-129`), and successful insertion of the signed sample with
`/sys/module/autofs4/initstate` reporting `live`. The owner then requested QMP
quit; QEMU exited zero, was reaped, and left no member of its owned process
group. The strict sealed-artifact/current-container contract was checked again
after the guest and matched the initial observation.

The default TB371FC board profile has a separate, retained failure. Its first
attempt stopped before `cont` because the host runner incorrectly counted the
GMU Cortex-M3 as a ninth application CPU. The corrected inventory validator
accounts for eight application cores and the one fixed GMU core. With that
validator, the second attempt booted Linux and reached the PDC interrupt
controller probe. Linux's first version-register read at physical
`0x0b221000` received a synchronous external abort.

That default PDC failure is intentional in the pinned emulator: physical PDC
version identity is not available, so its zero reference-version setting rejects
the version-register access. The register lies inside the modeled MMIO window;
this is not an absent-window bug. No kernel/DT change, unconditional successful
read, disabled controller, or invented physical version is used to turn this
default failure into acceptance.

An independently named PDC-v2.0 reference diagnostic was then executed with the existing explicit emulator property. It proceeded beyond the previous PDC version access, but still failed before userspace: `qcom_llcc_probe` encountered a synchronous external abort while reading `COMMON_STATUS0`. The same log retains an earlier AOSS QMP magic mismatch and probe error `-22`. There were no PID1 or supplier markers. This result is a failed reference-model diagnostic, and it does not qualify the default board or any physical hardware identity.

| Attempt | Machine / inputs | Actual outcome |
|---|---|---|
| virt03 | QEMU PR114 A77 artifact; 2 A77; 1 GiB; original kernel02/minimal03 | All nine guest phases passed; normal QMP quit; exit 0, reaped, group empty |
| native01 | Pinned PR111 board; 8 application cores plus GMU; 80e DT; explicit HYP timer PPI 10 | Prelaunch inventory rejected by the old total-count check; no `cont`, no guest serial; retained |
| native02 | Same board/DT/8 GiB; corrected exact 8+1 inventory; default PDC identity | Linux reached `qcom_pdc_init`; version-register read aborted before userspace; retained |
| pdc-reference01 | Same board/cohort, plus explicit PDC v2.0 reference property | Linux reached LLCC `COMMON_STATUS0`, then aborted before userspace; no markers; exit/reap recorded, overall failed |

This is an increment on main
`91617adcad87aaca4d875bbad3ac0067991bb40f`, tree
`f42980e8c1cce5f9c15b13e25ae37e8379669ef2`. The Image and module cohort were
originally built under the #50 development source02/kernel02 profile.
Publishing or merging these consumer/evidence changes does not rebuild or
re-sign those artifacts.

## Immutable kernel and initrd cohort

| Input | Bytes | SHA-256 |
|---|---:|---|
| Image | 41,236,488 | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Minimal03 gzip initrd | 2,808,624 | `8f4a2816ca6129095229191af160a3ded9f6e6df81137567fdcdfc55c45fc06c` |
| Public signing certificate | 1,324 | `cd8a0190a2bbb8f8ca6a7721d97a97be6650ae1b8875a4571b83ef792cc6a68b` |
| External HWEN runtime DT | 127,416 | `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Kernel02 producer receipt | 95,061 | `ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68` |
| Minimal03 producer receipt | 145,827 | `de7b6850084c5643be192823ce587751e80dcaffe456f5221134bd4724d3fb61` |

The complete 84-member payload/signature/ABI cohort, both source inventories,
producer and bounded outer receipts, and original restart qualification remain
in the earlier [fresh-kernel-minimal evidence](../../../../docs/research/2026-12-01/evidence/fresh-kernel-minimal/manifest.json)
and [construction/consumer documentation](README-fresh-minimal-diagnostic.md).
The private signing key was not read or copied by these diagnostic and
publication consumers. Kbuild had generated and used that key for the original
signed build.

The exact restart helper remains SHA-256
`4116ca0db386c5f6da4b5ce091e77fd9e5945249b667e11f09b5862b11ce6d88`.
It retains the original live-qualification failure, permits only the observed
tool-device transition `171 -> 236`, and requires all other metadata, bytes,
symlink targets, container/image/mount/epoch fields and current interpreter
bindings to match. No receipt was rewritten to make historical process
continuity appear current.

## Separate QEMU runtime bindings

| Role | QEMU binary | Portable package | C2 preparation receipt |
|---|---|---|---|
| virt03 | `c57704914d6188472d099f9340a6771e0542df7d80b81abd105968b87d2918f3` (65,742,000 bytes) | `3be03f202485da940d0ab8bee78be85757af29da823a8c61d3fdfe791d656556` (73,277,440 bytes) | `84a05f69d3d28979f0016387344f11d24f47887e8c29fe87e3d71cc42f3528b3` |
| TB371FC board | `e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8` (68,988,816 bytes) | `a92c8bcba0c6585e17618988161c5defe178b31fdf46c4bfc4afcb5e3434a91f` | `98731817b7c4caef20bde58a4cc6bd61ff66b23077c26b7fd8a3aadb43cd5930` |

The virt artifact is from QEMU
[PR114](https://github.com/cyjin-yl/qemu-tb371fc/pull/114), tested head
`1132951e641c64f13ca90d720dcf58a97194830d`, CI merge
`fd294d9e2124e83e2bb661b6272c2ad773ec8c9d`, source tree
`e230a9019da238941400f3d2447cd8e99c9df7f0`, artifact `15478277893`.
The original PR111 A77 binary and virt02 rejection remain preserved in #55.
Only the explicit virt runtime namespace, manifest, binary and preparation
identities changed. CPU selection remained Cortex-A77 and the timeout remained
600 seconds.

`prepare_qemu114_c2_a77_runtime.py` admits exactly 29 ordinary tar members,
including the fixed manifest, binary, 10 runtime ELF files and the public
upstream evidence. It rejects unexpected names, symlinks and payload changes.
Its actual C2 loader, version, machine-help and CPU-help commands each exited
zero and were reaped; all tracked inputs were stable. The loader uses an
explicit ordinary-file copy and library path. No host/system loader fallback,
package change, container mount change or compatibility symlink was added.

Actual machine/CPU realization is proved by the upstream CI/local QMP records
and virt03, separately from the help commands. A globally listed CPU model by
itself was insufficient in virt02.

## Board timer and CPU inventory contracts

The exact 80e DT has eight CPU nodes with MPIDRs `0x000` through `0x700`,
step `0x100`, PSCI via SMC, and timer PPIs 13/14/11/10.
The pinned board source supports the explicitly selected
`hyp-timer-ppi=10`; its default HYP timer PPI is 12.
The new timer10 source makes that single machine-property choice without
changing the DT, Image or emulator binary. The read-only DT/source comparison
is retained as `native-contract/board80e-timer-review001.json`.

QMP reports all realized processors, including the GMU. The inventory entry
point requires exactly:

- Native indices 0–3: `cortex-a55-arm-cpu` at `/machine/cpu0` through
  `/machine/cpu3`.
- Native indices 4–7: `cortex-a77-arm-cpu` at `/machine/cpu4` through
  `/machine/cpu7`.
- Native index 8: the one `cortex-m3-arm-cpu` at
  `/machine/gmu/armv7m/cpu`, with empty topology properties.
- Virt indices 0–1: the two fixed Cortex-A77 QOM objects, with exact topology.

It validates every index, QOM path/type, topology property, response field and
positive distinct host thread ID. It rejects missing or extra processors,
duplicate indices/threads, type swaps and Boolean substitutes for integers.
No unknown processor is filtered out. The `target=aarch64` field is the QEMU
emulator target tag; it does not make the Cortex-M3 an AArch64 processor.
The guest is continued only after the complete inventory passes.

The original native01 QMP return and successful virt03 return are retained
byte-derived fixtures. The original default-board failure, and the older
count predicate that produced it, remain available for review.

## Default PDC boundary and reference scope

The pinned Linux `drivers/irqchip/qcom-pdc.c` reads `PDC_VERSION_REG=0x1000`
immediately after mapping its first DT resource. The exact resource is
`0x0b220000 + 0x30000`; the first access is therefore `0x0b221000`.
Native02's instruction, mapped offset, stack and `qcom_pdc_init` panic agree
with that access.

The pinned [PDC implementation](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/hw/intc/qcom-pdc.c) deliberately returns a transaction error for that
register while `reference-version=0`. Its existing reference profile
`-global qcom-pdc.reference-version=0x20000` models the legacy v2.0 register
layout and is already used by its [qtest](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/tests/qtest/tb371fc-pdc-test.c) and [migration tests](https://github.com/cyjin-yl/qemu-tb371fc/blob/3afcce0759c13ce3147e24e47b701d9059a3c365/tb371fc/tests/test_pdc_migration.py). That value is an
explicit emulator reference, not a measured native-silicon identity.

`run_fresh_minimal_guest_pdc_v2_reference.py` uses its own schema, source, output namespace and `diagnostic_profile=tb371fc-pdc-v2-reference`. It records `emulated_pdc_reference_version=131072`, `pdc_version_observed_on_physical_device=false`, and `default_board_profile_qualified=false`. Its entry point rejects the virt machine and default-board output namespace. The original nine guest markers, exact CPU inventory, runtime/loader bindings, resource predicate, and lifecycle checks remain mandatory.

The PDC-only reference run did **not** complete those markers. The next fault was the first-bank LLCC status read: the exact DT node `/soc@0/system-cache-controller@9200000` supplies four bank windows starting at `0x09200000`, `0x09280000`, `0x09300000`, `0x09380000`, and the broadcast window at `0x09600000`, each `0x50000` bytes. In the sealed driver, `COMMON_STATUS0` is offset `0x3000c`; `qcom_llcc_probe` reads it and extracts bits 31:28 for the bank count. The faulting physical address is therefore `0x0923000c`. The original driver bytes and read-only DT/source observation are included in the archive. No LLCC reference property was added to this recorded run.

Even a complete reference-model supplier ledger establishes only successful
`finit_module` insertion of the dependency closure plus the stated signature
checks. It does not establish platform-device probe, correct clocks or power,
display, panel/backlight, UFS, Fedora, SELinux runtime, or physical-tablet boot.
No disk is attached; UFS is explicitly disabled in these minimal board runs.

## Process ownership and acceptance

Every actual guest ran in a fresh owned output namespace through the existing
C2 container and `agent-heavy` admission, with foreground SSH held by an owned
tmux window. C2 remained read-only at its root, with the existing single work
bind, a 12 GiB memory limit and no extra swap. The resource predicate checks
current host availability and nonreclaimable C2 use before admitting logical
guest RAM. RAM is not preallocated.

The original v2 `MediaRunner` retains process ownership, bounded serial/stderr,
timeouts and reaping. The CPU-inventory and reference-profile changes do not
replace its lifecycle logic. A complete ordered guest ledger, live QMP status
before host-requested quit, exit zero, actual reap, empty owned group, post-run
sealed/current binding equality and stable tracked public inputs are all
required for success. QEMU exit zero alone is insufficient: both failed native
attempts remain overall failures.

## Source and evidence layout

The new source names preserve the intermediate actual recipes:

- `run_fresh_minimal_guest_after_restart_pr114.py`: actual virt03 runtime update.
- `run_fresh_minimal_guest_after_restart_timer10.py`: actual native01 timer mapping.
- `run_fresh_minimal_guest_after_restart_inventory.py`: exact CPU roles used by native02.
- `run_fresh_minimal_guest_pdc_v2_reference.py`: the separately scoped, failed PDC-only reference diagnostic.

Their test files retain the original ledger cases and add the actual QMP
fixtures and inventory rejection cases. The four actual suites executed 8, 8, 21 and 23 tests respectively (60 test invocations across the preserved generations). The later suites retain earlier cases; this total does not mean 60 distinct new behaviors.
CI checks these host contracts and the public archive identities; it does not
claim to execute the recorded system guests again.

The [runtime manifest](../../../../docs/research/2026-12-01/evidence/fresh-minimal-runtime/manifest.json)
lists every ordinary public archive member with its exact size and SHA-256.
The archive includes C2 runtime preparation, upstream QMP evidence, actual
guest receipts/serial/stderr/outer exits, copy provenance, source deltas and
the original test logs. The failed default runs remain separate from successful
virt and any explicitly named reference scope.

All original construction artifacts remain at the exact paths documented in
#55. Each rerun must use a new output name and its explicitly pinned preparation
receipt. This publication does not delete, overwrite or reinterpret an earlier
receipt.
