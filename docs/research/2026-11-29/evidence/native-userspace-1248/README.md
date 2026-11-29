# Native root userspace and timed responsiveness

This records the actual 2026-11-29 Linux11 run on the TB371FC QEMU board.
The guest switched from its initramfs to a native UFS ext4 root, executed that
root's AArch64 systemd as PID 1, and passed three read-only service snapshots
spanning **66.57 guest seconds**. This is an observed native development-profile
result. It is not a physical tablet test or evidence of graphical rendering.

The preceding native-console build and same-build media procedure is preserved
in [r7-native-console](../r7-native-console/README.md). The current record adds an
explicit opt-in verification service to a separately derived root image. It does
not rebuild the kernel, initramfs or modules and does not modify the original
root image.

## Observed result

| Guest uptime | Sample | Required units | Failed units |
| --- | --- | --- | --- |
| 120.76 s | 0 | all seven active; five services running with real MainPIDs | none |
| 153.04 s | 1 | all seven active; five services running with real MainPIDs | none |
| 187.33 s | 2 | all seven active; five services running with real MainPIDs | none |

The guest emitted `TB371FC_NATIVE_USERSPACE_VERIFIED` at kernel timestamp
187.440253. Its boot ID remained unchanged across the samples. The probe
verified all of the following inside the running guest:

- The actual `/` mount was ext4, read/write, on `/dev/sda`, labelled
  `tb371fc-r7-f45`. Its sysfs block path traversed
  `/1d84000.ufshc/host0/target0:0:0/0:0:0:0/block/sda`.
- `/proc/1/exe` resolved to `/usr/lib/systemd/systemd`; its ELF header was
  AArch64 and PID 1's live SELinux context was `system_u:system_r:init_t:s0`.
- SELinux enforcement and module-signature enforcement were both enabled.
- `multi-user.target` and `graphical.target` were active.
  `systemd-udevd.service`, `dbus-broker.service`,
  `NetworkManager.service`, `systemd-logind.service`, and
  `serial-getty@ttyMSM0.service` were active/running with nontrivial MainPIDs.
- All 177 runtime files named by the existing root metadata matched their SHA-256
  hashes. That same-build metadata names 80 module files. This verifies files on
  the root image; it does not claim that all 80 modules were loaded.
- Each successive guest uptime advanced by more than 29 seconds. The total
  observed interval was 66.57 seconds, measured by the guest rather than by host
  process lifetime.

The probe does not relabel files, stop services, power off, contact a network,
or alter systemd targets. Its service requires the explicit kernel token
`tb371fc.native-verify=1`. Neither `cpuidle.off=1` nor
`clk_ignore_unused` was present, and the probe rejects those diagnostic bypasses.

Reaching `graphical.target` establishes systemd state. No display output or
interactive desktop was tested. NetworkManager running does not establish
network connectivity. The additional probe service is a diagnostic service,
not a claim of a new production SELinux policy.

## Frozen inputs

The manifest [input-identities.json](input-identities.json) gives complete paths,
byte sizes, SHA-256 hashes, boot arguments and evidence bindings.

| Input | SHA-256 |
| --- | --- |
| Native ICC/PSCI kernel Image | `932b52845cd593cce0dd5835f43176df074cb10e1224634c63f326368f9eac69` |
| Kernel config | `58e6fe28260aba83236eb5865963fad6f51dfa321414291adae75335f102cbb5` |
| Same-build initramfs | `51a76d026b9270dc232177418266b4a7765e06dd29f26920b9e97abf0c9a3a22` |
| Explicit debug-UART DT02 | `c0df167f539e3f68d7aed019a27ac323109c276c016cf5db6ba67326c0e11e49` |
| Frozen full08 QEMU | `a50b7c93a47f860eb3b311bbdbf095df40404f10bf1bfaef52a93db5ec8f4120` |
| Separately derived proof root | `56df475d293effb8d1acadc9b3ce007757cf3fd01b2b6914fafae1e94ede3b7f` |

The unchanged base root was
`/work/r7-uart-icc-media-1248-20261129-02/fedora45-r7-uart-icc-same-build.ext4`,
SHA-256 `9cf1b26647e8821e30cac42fbf5c31d645416dc3debe4adeebf6024d1212f311`.
The derived 4 GiB image only adds the Python probe, its systemd unit, and a
multi-user wants symlink. File data, ownership, mode, SELinux xattrs and the
symlink were read back through debugfs. `e2fsck -f -n` returned zero.
The preexisting runtime metadata remained unchanged. The derivation receipt is
[root-derivation-result.json](root-derivation-result.json).

The kernel, initramfs and all 80 modules came from the same build. The DT remains
an explicit development variant that enables the existing debug UART and sets
its alias/chosen output; it is not represented as the original captured
Android DT.

The machine used the native board, eight CPUs, 8 GiB RAM, real GENI UART
clock/reset wiring, and the explicitly enabled native SE4 I2C instance. It did
not use a virt machine. The full command is in the original launcher result and
can be reconstructed from the frozen runner and input manifest.

## Executed source and receipts

| File | Role |
| --- | --- |
| [tb371fc-native-userspace.py](tb371fc-native-userspace.py) | Exact probe executed by guest Python |
| [tb371fc-native-userspace.service](tb371fc-native-userspace.service) | Exact opt-in service installed into the derived root |
| [derive_root.py](derive_root.py) | Actual isolated root derivation, readback and filesystem-check recipe |
| [run.py](run.py) | Actual Linux11 development-profile launch entry point |
| [runtime-source.json](runtime-source.json) | The twelve launcher modules exported exactly from `ecf3257baddceef534521f011bb0d184d128f54a` |
| [collect-native-userspace.py](collect-native-userspace.py) | Collector used on the completed run; leaves launcher receipts unchanged |
| [native-userspace-result.json](native-userspace-result.json) | Parsed guest observations, input and source bindings, and normal cleanup |
| [source-identities.json](source-identities.json) | Byte-for-byte copy identities and original SSD paths |

These are the actual executed recipes, including their run-specific absolute
paths. For a subsequent run, prepare a new output directory and new input
manifest; do not reuse or overwrite the completed directory. Export the bound
launcher closure from its Git commit, use a new disposable block snapshot, and
preserve a distinct binary identity. The frozen full08 runner uses its legacy
`psci-extended-state=on` interface; a later canonical binary must use its
explicit `psci-cpuidle-reference` contract and receive a new execution receipt.
This result does not qualify an unexecuted replacement binary.

The old launcher deliberately leaves its generic
`userspace_verified` and `boot_completed_verified` flags false for this
development-input path. Those values were not edited. The separate native
receipt makes the narrower, directly checked claim
`native_userspace_verified=true`.

## Raw evidence and cleanup

The durable original run is in the SSD container
`tb371fc-build-ssd-20261123` at
`/work/r7-native-psci-init-1248-20261129-11`.

- `board-run-01/serial.log`: 4,877,332 bytes, SHA-256
  `67fc9bae592ef6f0b754d2d0f5877c34bfd9e6ddeb36a93a45b57c1111de5646`.
- `board-run-01/result.json`: complete launcher receipt, command, bounded
  stopped-VM diagnostics and cleanup.
- `native-userspace-result.json`: 13,032 bytes, SHA-256
  `63f99f5d6964bf315ad169eccf2cef02a19c06e6b6e0e74431f059378d547215`.
- `serial.log.gz`: deterministic compressed copy of the original bytes.
  Large logs and VM media remain outside Git; their identities are recorded here.

Two journal-forwarded heartbeat JSON lines were split by timestamp-prefixed
printk messages on the shared UART. The collector removes exactly those
inserted messages while recovering each JSON value. It records the original
byte ranges, their hashes, and the removed text. Sample 0 and the final
verification marker required no repair. The raw serial file is unchanged.

After verification, the owned diagnostic-stop request caused normal
stop, bounded capture, QMP quit and child reaping. The QEMU exit code was zero;
no termination or kill signal was sent, and cleanup reported no errors.
Input fingerprints were unchanged after execution. The complete serial scan
found no panic or fatal exception; one earlier WARN call trace remained recorded.

The result demonstrates this bounded userspace interval. Longer workloads,
physical hardware and rendering require their own observations. The distinct
[coherent02 follow-up](canonical02/README.md) subsequently repeated the same
probe and media with the canonical public PSCI contract, producing three real
responses across 64.85 guest seconds. The historical Linux11 receipt above is
unchanged.

The later [coherent05 console-handoff observation](canonical05/README.md)
records three intact responses across 61.68 guest seconds after normal
bootconsole-to-GENI handoff. It also preserves the intervening Linux13
prelaunch rejection and Linux14 strict serial-proof rejection.

The [coherent06 isolated-runtime observation](canonical06/README.md) records
three strict responses across 61.59 guest seconds, preserving the same media
and acceptance rules. This follow-up also brings the original coherent05
documentation onto main unchanged; PR40 had previously merged only into the
already-integrated feature branch. The earlier receipts remain separate.
