# Explicit native QCE and BWMON consumer

This default-off source path uses the complete CPUFreq DT and the externally
pinned `usb-qce-hash-bwmon23-v1` bundle. It observes native driver bindings and
runs the existing standalone exact-driver AF_ALG program.

## Inputs and admission

Both `build` and `run` require `--native-qce-bwmon`, the existing
CPUFreq/USB/UFS/synthetic-USB options and `--native-qce-smmu-sid`. There is
no default SID: the explicit integer must match a retained DT stream/mask.
This is a software-model routing policy, not a measured physical route.

The external manifest digest stays mandatory. The reader checks 23 ordered
modules, 29 public files and 30 leaves including the manifest, actual config,
built-in inventory and selected module metadata. All existing producer
signature/vermagic/dependency-closure assertions and byte checks remain
required. The consumer does not perform or claim a new CMS verification.

BAM must be built-in with its exact `modules.builtin` entry. QCE and BWMON
remain modules of this same Image/signing cohort; none is downloaded separately.
Native mode appends exactly three machine properties:

- `qce-native-hash-reference=on`
- `qce-sha256-reference-sid=<explicit integer>`
- `bwmon-control-plane=on`

The canonical model-only guard still runs before descriptor substitution. The
models retain their own SID and mutual-exclusion admission. The QTest reference
count-injection profiles stay off.

## Module plan and observed joins

The existing five USB roots run first using their authenticated dependency DAG.
No fixed load count is assumed. The complete 23-row graph rejects cycles,
unknown dependencies and normalized duplicates. QCE/BWMON roots are then
ordered after that USB segment, excluding modules already loaded. Generated
headers bind the manifest, both plans, actual standalone ELF, module identities
and dependency bitmasks. Each added module uses actual open,
`finit_module(..., flags=0)` and close results. Failed dependencies suppress
only their dependent loads. The original KTZ module cannot be preloaded.

The bounded PID1 poll re-reads complete joins each round:

| Role | OF node | Driver | Ownership |
| --- | --- | --- | --- |
| BAM | `/soc@0/dma-controller@1dc4000` | `bam-dma-engine` | actual built-in inventory and absent driver module link |
| QCE | `/soc@0/crypto@1dfa000` | `qcrypto` | `/sys/module/qcrypto`, initstate live |
| LLCC BWMON | `/soc@0/pmu@9091000` | `qcom-bwmon` | `/sys/module/icc_bwmon`, initstate live |
| CPU BWMON | `/soc@0/pmu@90b6400` | `qcom-bwmon` | `/sys/module/icc_bwmon`, initstate live |

The BAM absence rule is specific to this fixed built-in driver, which has
neither a module owner nor a built-in mod_name in Linux v6.12.114. It does not
generalize to every built-in driver.

Bindings alone do not prove MMIO, DMA translation, delivered IRQs, traffic,
ICC request completion or a governor loop. No counts, MAX values, IRQs or
sync_state completion are injected. Unaccounted traffic remains unaccounted.

## Standalone execution and process boundaries

The unchanged `qce_native_hash_probe.c` is compiled separately and installed
as `/qce-native-hash-probe` (0755) in the original initramfs. Its actual source,
ELF, generated header and archive bytes are retained. There is no eighth
descriptor: QEMU, four launch inputs, mutable UFS disk and USB seed still use
the existing seven owned descriptors.

PID1 observes USB and UFS first, then the native dependencies/providers. It
uses raw clone/execve only when the QCE/BAM joins and QCE dependencies succeeded.
There is no shell or software hash fallback. PID1 records its actual wait4
return and raw exit status, separately from the program's own worker wait4.

The existing standalone parser checks its 61 success records, 23 syscall pairs
and three known digest vectors with exact hardware-driver names. Its eight
original unproven fields stay false. The outer parser joins the reported
worker parent PID to the process actually reaped by PID1. A final textual
marker is not treated as process-exit evidence. The existing AF parser's
1 MiB input budget remains; larger serial observations are rejected, never
truncated and promoted.

AF_ALG can wait in the kernel. The source does not claim a new local deadline
can interrupt that wait. The original outer QEMU deadline stays exactly
600 seconds.

## Independent results and retention

`qce_native_hash` and `bwmon_native` are separate child results. QCE needs
its native bindings/dependencies, three exact-driver vectors and actual outer
process exit. BWMON success records its two driver/module/OF bindings only.
One child's failure does not turn the other into a success or suppress its
independent observations.

Both children remain false until original serial, bundle and current
source/input retention complete. A strict CPU-to-L3 failure stays unchanged
even when a child passes. Full DT, all CPUFreq transition/feedback and
trace/range/IRQ checks, 64 MiB UFS verification and global flags stay intact.

Current named-file captures recheck content and inode identity. They do not
claim to re-observe a closed runtime descriptor. The standalone ELF is carried
by the already retained initramfs descriptor. Build/launch records retain the
explicit SID, configuration, source/ELF identities, module plans, headers and
DT joins; the run adds actual observations and final retention.

## Source validation boundary

New ordinary fixtures cover typed admission, dependency graphs, headers,
archive contents, provider/process correlation, independent failure and file
retention. These authored fixtures perform no module, AF_ALG or guest run
and do not prove cryptographic signatures.

Source CI preserves every old suite and the standalone compile gate. A new
compile-only step uses that actual standalone ELF and an expressly authored
23-module format fixture to cross-compile the new PID1 branch with the original
flags. It also checks the real CPUFreq DT joins and retains compiled identities.
Compilation is not native guest qualification.

This source candidate contains no runtime artifact pins. An actual same-run
23-module bundle and qualified QN01/control-plane QEMU cohort must be selected
externally for a later normal runtime job.
