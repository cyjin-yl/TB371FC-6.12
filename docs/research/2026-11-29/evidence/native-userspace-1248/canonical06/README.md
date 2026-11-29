# Canonical coherent06 native userspace in an isolated runtime

The actual Linux16 run completed three read-only observations of the native UFS
root's PID 1 and required services across **61.59 guest seconds**. The frozen
strict collector returned zero, and the owned run completed normal stop,
state capture, QMP quit and child reaping. The original result is
[native-userspace-result.json](native-userspace-result.json); the independent
runtime and cleanup records are [runtime-environment.json](runtime-environment.json)
and [runtime-final.json](runtime-final.json).

## Observed userspace

| Guest uptime | Sample | Required units | Failed units |
| --- | --- | --- | --- |
| 133.17 s | 0 | all seven active; five services running | none |
| 163.94 s | 1 | all seven active; five services running | none |
| 194.76 s | 2 | all seven active; five services running | none |

The guest used the real UFS block path to `/dev/sda`, mounted ext4 read/write
with label `tb371fc-r7-f45`. `/proc/1/exe` resolved to the root's AArch64
`/usr/lib/systemd/systemd`, with live context `system_u:system_r:init_t:s0`.
SELinux and module-signature enforcement remained enabled. The unchanged guest
probe verified 177 runtime files, including 80 modules from the same build as
the kernel. This is a file-integrity count, not a claim that all 80 modules were
loaded. The complete three snapshots and final proof retain their raw serial
spans and hashes in the original native receipt.

The required units were `multi-user.target`, `graphical.target`,
`systemd-udevd.service`, `dbus-broker.service`, `NetworkManager.service`,
`systemd-logind.service`, and `serial-getty@ttyMSM0.service`. Graphical target
activation does not establish rendering, and NetworkManager running does not
establish network connectivity. This is a bounded native QEMU development
observation with an explicitly derived debug-UART DT. It does not qualify
physical-tablet boot, Android userspace or XNU userspace.

## Frozen binary, media and acceptance

The binary was coherent06, built from QEMU commit
`38d75bb99e1be8f2a7f0c809881dfc67c0eb933d`:

- 69,125,088 bytes, SHA-256
  `b9a67d8be85aaac728a6dccccd67ed36b4cea419783e45282ceb1530141816b3`.
- [qemu-build-result.json](qemu-build-result.json) binds the four changed C
  files: LLCC, GPU CX, SPMI and USB. CPU/GIC/PSCI and the board layout were
  preserved.
- [qemu-normal-regression-result.json](qemu-normal-regression-result.json)
  records 185 passing checks: CPU polling 7, LLCC 32, GPU CX 26, SPMI 26,
  USB 46 and USB debug 48. The CPU polling test executed 1,795 operations.
  These results precede this Linux run; they are not substituted for its
  actual userspace observations.

The kernel, config, signing certificate, initramfs, proof root, derived DT and
guest probe are identical to [Linux15](../canonical05/README.md).
[input-identities.json](input-identities.json) binds their complete paths,
sizes and hashes. The existing runner performed one current full 4 GiB rootfs
hash before launching QEMU. No media was copied or repacked, and the base root
was consumed with a disposable snapshot. Input identities remained unchanged
after execution.

The normal console handoff bootargs also match Linux15. Neither `keep_bootcon`
nor the diagnostic bypasses `cpuidle.off=1` and `clk_ignore_unused` were present.
The GENI console enabled at 5.175803 guest seconds; the bootconsole disabled at
5.176890. The raw serial contains no NUL bytes.

The actual [runner](run.py) changes only its two output-directory strings from
Linux15. The actual [collector](collect-native-userspace.py) changes its run
directory, expected QEMU hash and display scope to coherent06. Its `records()`
AST and strict acceptance logic remain unchanged: three complete samples,
at least 60 guest seconds, all seven units, 177/80 integrity counts, the same
probe hash, and assertions enabled. The frozen Linux15 collector's historical
coherent02 display string is preserved in that older record.

[collector-execution.json](collector-execution.json) records the new collector's
actual return code zero, empty stderr and unchanged source hash. The original
timestamp-insertion rule removed 0/1/1/0 messages from HB0/HB1/HB2/VERIFIED.
Original bytes and their spans are preserved; no missing or corrupted proof
bytes were reconstructed. The raw serial and deterministic gzip remain at the
original SSD path rather than being duplicated in Git.

## Independent runtime and normal cleanup

An external long-running guest remained in the SSD build container. Linux16
used a separate, owned `tb371fc-linux-runtime-1248` container, without changing
that other guest:

| Boundary | Observed value |
| --- | --- |
| Fixed image | `sha256:fb12f4c02e029303b49c18dd617ee965b9506ec85a0da93f023fe0ee97970f0f` |
| Memory limit | 8 GiB |
| CPU quota | 2 CPUs |
| Additional swap | 0 |
| Network | `none` |
| SSD `/work` mount | read-only |
| Writable SSD mount | only `/work/r7-native-psci-init-1248-20261129-16` |
| Runtime Python | 3.13.5 |
| Observed peak memory | 2,053,500,928 bytes |
| OOM / OOM kills | 0 / 0 |

The preflight records actual mountinfo, cgroup limits, loader/import checks and
matching device/inode/size/mtime/ctime for the source media in both namespaces.
The final record verifies those media identities remained unchanged. The new
host runtime is part of this execution's identity; the two runs' different
uptimes are not a performance comparison.

The real tmux controller used `agent-heavy --wait 180`. After all four complete
proof records, the existing owned diagnostic-stop request caused confirmed
pause, bounded state capture, QMP quit and child reaping. QEMU, the launcher,
the host controller and the strict collector all returned zero. No kill or
terminate signal was sent, no fatal exception was reported, and no QEMU
process remained. The completed tmux pane was absent at final observation;
the original controller exit receipt and process absence are preserved rather
than assigning an invented pane exit status.

The launcher's generic `userspace_verified` and `boot_completed_verified`
flags remain unchanged for this development-input path. The separate native
receipt makes the explicitly checked, narrower userspace claim.

## Git archive provenance and earlier observations

PR40 was merged on 2026-11-29 into
`feat/native-board-reference-90de-20261129`, after that feature's PR27 had
already merged into its parent. The later `main` commit
`a9a6530f6a60489fb29a05038ce04207b7aa12b3` therefore did not yet contain
`canonical05`. This docs-only follow-up first carries the exact PR40 documentation
commit `c2dcf9b80f8a62627e1e6b55a75eb11fd3b55e9d` onto that real `main` base,
then adds this separate coherent06 record. PR40's merged status alone was not
evidence that its files were already present on `main`.

Linux11 and Linux12 retain their original receipts and source. All canonical05
files, including Linux13/14's failed attempts and Linux15's 61.68-second
success, are byte-identical to the original PR40 commit. This new observation
does not repair or replace those historical records.

[source-identities.json](source-identities.json) binds the 23 original Linux16
inputs, recipes and receipts copied from the completed run and frozen binary
directory. [staging-README.md](staging-README.md) and
[copy-result.json](copy-result.json) preserve the exact staging explanation and
copy receipt; the latter's `readme_sha256` refers to that staging README, not
this Git archive narrative. No guest, fixture or build was executed to create
this documentation-only archive.

Durable execution directory:
`/work/r7-native-psci-init-1248-20261129-16` on the existing SSD bind mount.
The original native receipt is 12,818 bytes, SHA-256
`dfc3886097e7c2764823b246f9fe01cd62fbce7d71fc845f3114782caeb8e316`.
The original runtime preflight is 5,278 bytes, SHA-256
`f0469cd095c27b75a9ad4e0d11979a838178bb8dcd7590bb1670b9ba68ba4c9c`.
