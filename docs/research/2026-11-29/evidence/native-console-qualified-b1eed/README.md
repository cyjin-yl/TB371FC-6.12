# Qualified native console observation on the TB371FC QEMU board

On November 29, 2026, the fresh R7 native console kernel and its matching
Fedora root completed a bounded run on the `tb371fc` QEMU machine. The separate
[userspace collector](native-userspace-receipt.json) verified the raw guest
proof against the source, loaded payloads, input contract and immutable root.
This establishes the observed `r7-native-console-v1` console profile. Physical
tablet operation, graphical output, network data transfer and complete
peripheral support remain unverified.

## What the run established

The [launcher](launcher-result.json) observed the board for **600 host seconds**
and stopped at its observation deadline. The three guest samples were taken at
**70.39, 101.02 and 131.51 seconds of guest uptime**, spanning **61.12 seconds**.
Those samples establish timed responsiveness over that span; they are not
continuous service sampling for the full 600-second observation.

| Check | Observed result |
| --- | --- |
| Kernel | `6.12.114-tb371fc-research7-rpmh-clock`, fresh native console build |
| CPUs | CPUs 0–7 online in every sample |
| Runtime inventory | 179 files checked by SHA-256: 80 modules, 69 firmware files and 30 support files |
| Root filesystem | `/dev/sda`, ext4, read/write, with its actual UFS sysfs ancestor |
| PID 1 and security | AArch64 systemd; SELinux Enforcing and module-signature enforcement in every sample |
| Services | Required services and targets active; each sample reported an empty failed-unit list |
| Process cleanup | Normal QMP quit, QEMU exit 0, child reaped, no TERM/KILL and no remaining owned process |

The same boot ID binds all three samples. The proof is read-only and was
installed before generic VM qualification; no account or probe was added to the
qualified root afterward. Active `graphical.target` and NetworkManager are
service observations, not display or network data-plane tests. See the exact
[five raw proof spans](native-console001-diagnostics-public.json), the unchanged
[serial log](serial.log) and the [input contract](input-contract.json).

The original launcher fields `boot_completed_verified`, `userspace_verified`
and `physical_boot_verified` remain **false**, and its broader native
readiness remains blocked. The new result is the collector's separately scoped
`native_userspace_verified: true`. Neither the launcher receipt nor earlier
build/generic receipts were rewritten to claim a broader qualification.

## Source and input provenance

The runtime source is
`c3ea70c1796f91cd49eb04d02c7a6f66c3efbc2f`. The fresh full kernel build used the
immutable `927b5d9c8d43ba9840c146331cd3171445d111ba` source snapshot; the builder
bytes are identical in both revisions. Four ICC providers are built into the
Image, leaving exactly 80 installed modules. Old objects and private signing
keys were not copied. The separate historical 84-module contract remains
unchanged.

The [build, construction and generic VM summary](linux-review-build-root-generic-public-summary001.json)
records the completed phases, input identities, runtime inventory, process
cleanup and retained failure. Its original scope intentionally stops before
native userspace acceptance; the native receipt above supplies that evidence.

| Receipt | SHA-256 |
| --- | --- |
| Fresh build | `157c9ae0d07ac0e4b86f95fb4f23b0c5401d03c7a66860df6d68f06fbfb240e7` |
| Root construction | `d1431d63d32ded0fb95dfeb8f18d0387073449e7447cfad57bd32fe5832acd97` |
| Generic VM | `0c53854826e031abb84930d4caab420dadeb875ff4ec582197b2f8ecad241cf7` |
| Native input contract | `ac550adeb422528c8b133c6007c780ae8f8904ce653057cd797f61855bf92934` |

The closed bundles contain 98 kernel files and 21 construction/generic evidence
files. The final 4 GiB root retains SHA-256
`f644fb2d1bda90c4660171bf49420fda6ccc520dac9bdbe6cc25baa6662af8e5`.
The bound collector rehashed the complete image; the independent reviewer
checked the evidence and other inputs without repeating that full image hash.

The [QEMU qualification summary](qemu-ci-pr80-qualified-summary.json) binds the
actual 64,362,752-byte binary to SHA-256
`56899f0c2d7c2569d7537d115b7f1181b23f25468f8ddb949b49a684c627c572`.
It comes from PR80's original complete
[CI run 46219324078](https://github.com/cyjin-yl/qemu-tb371fc/actions/runs/46219324078),
including 111 component cases and five Linux cases. The reviewed head, original
CI checkout and merged revision share tree
`296279c405994290b5077147ffee3991b064cf9d`. The A77 job has its own separately
identified binary; it is not substituted for this native runtime binary.

This run uses the explicit `linux-native-reference-v2` synthetic firmware
profile, reference PSCI idle behavior and HYP timer PPI 10. Its derived DT
permits only the reviewed memory ranges and three debug-UART selection changes
before the reference-firmware preparation step. These inputs describe the
QEMU reference environment, not physical firmware equivalence. The exact
construction and launch recipe is in
[the profile documentation](../../native-console-qualification.md).

## Diagnostics and remaining device work

The complete [independent diagnostic report](native-console001-diagnostics-public.json)
retains **three WARNING headers and three Call trace headers**. They comprise
two timestamp/message classes: one `gpu_cx_gdsc` warning and a USB sleep-clock
warning/trace appearing twice with identical timestamp and text. GPU/IOMMU
probes subsequently succeeded; the USB controller's `-16` failure has no later
successful probe in the captured log.

The captured serial contains **no visible AVC**. It also records three distinct
`kauditd` suppression notices reporting **13, 3 and 2 callbacks**, each printed
twice. The suppressed contents are unknown, so this is not proof that the guest
produced no SELinux denials. PR39's later optional policy and diagnostic tools
were not applied to this root or its acceptance policy.

SLPI, CDSP and ADSP each failed to start with `-110`. Display/framebuffer and
the primary synchronized backlight also failed. The report preserves PMIC
GPIO/IRQ, SPI, fuel-gauge, additional-UART, ETR, I2C-HID and other diagnostics.
The last visible probes of cpufreq, gpio-keys, `33c0000.pinctrl`, `aux_bridge`
and `3370000.codec` remained deferred. These are observations of this log,
not a claim of permanent hardware failure. STM, GPU/IOMMU, USB/UFS PHY and UFS
subsequently returned successful probes; their early deferrals are not treated
as final failures. UFS supplied the verified root despite recorded reference
clock/supply assumptions. Firmware-file integrity does not establish that
every firmware function or remote processor operates.

## Retained failure and publication integrity

Construction attempt 001 failed before any generic VM because the Git archive
materialized the two correctly pinned probe files as mode 0664 while the copy
helper had been given the destination mode 0644 as a source requirement. Both
baseline tree digests matched. The original failure and partial root remain
preserved. Commit `c3ea70c1` verifies the actual source identity and fixed byte
pins, passes that same identity to the unchanged strict copy helper, then sets
only the destination to 0644 and rechecks it. Real 0664/0600 and changed-payload
regressions accompany the fix; the affected container gates passed 217 tests.
The successful chain used new `source-runtime002`, root `-02` and
`root-chain002` namespaces, retaining the same already completed kernel build.

[index.json](index.json) lists every dossier file's byte length and SHA-256,
excluding itself. [export-index.json](export-index.json) is the unchanged
original export record for the 12 native evidence/collector files. The serial,
receipts, collector, fixtures and supplied summaries are copied byte for byte;
no raw line is repaired, joined, trimmed or normalized. Scoped Git attributes
preserve log line endings without hiding their diffs. The collector's 11
fixtures validate its parser and acceptance rules; they are not guest evidence.
Preparing this publication does not execute a guest or change runtime inputs.
