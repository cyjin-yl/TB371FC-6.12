# Canonical coherent05: normal console handoff and native userspace

The Linux15 run completed three intact read-only userspace samples across
**61.68 guest seconds** on the frozen coherent05 QEMU binary. The normal kernel
bootconsole handed output to the registered GENI UART console. The strict
collector returned zero after normal stop, capture, QMP quit and child reaping.

This is a new execution receipt. The Linux11 and coherent02/Linux12 observations
remain unchanged. The failed Linux13 and Linux14 attempts are preserved below;
neither is promoted to a successful userspace qualification.

## What actually ran

The QEMU binary was 69,115,600 bytes, SHA-256
`aa38dd949c97e76a41bc84e70ba755283e723aced3163391bd801fe680ed7f7e`.
Its source commit and real build are bound by
[qemu-build-result.json](qemu-build-result.json). The separate
[qemu-normal-regression-result.json](qemu-normal-regression-result.json)
records the 46-check USB regression on that exact binary.

The kernel, configuration, signing certificate, same-build initramfs, 80 module
files, proof root and explicit debug-UART DT are unchanged from Linux14 and
the successful Linux12 media. The probe and systemd unit are the exact files
in the parent evidence directory. No media were rebuilt or repacked.
The launch used a fresh disposable block snapshot over the unchanged raw root.
It performed the existing single current 4 GiB root hash before boot.

The sole Linux14-to-Linux15 boot-argument change was removal of
`keep_bootcon`; [bootargs.diff](bootargs.diff) preserves the exact change.
`earlycon=qcom_geni,0xa90000`, `console=ttyMSM0,115200n8`, enforcement,
the public `psci-cpuidle-reference` profile and the read-only probe stayed
enabled. Neither `cpuidle.off=1` nor `clk_ignore_unused` was used.

QEMU also changed from coherent04 to coherent05. This observation therefore
does not prove that `keep_bootcon` alone caused the preceding corrupted
serial output. It establishes the actual handoff and intact samples in this
new run.

## Guest observations

| Sample | Guest uptime | Required units | Failed units |
| --- | --- | --- | --- |
| 0 | 76.22 s | All seven active; five services running with nontrivial MainPIDs | None |
| 1 | 107.09 s | All seven active; five services running with nontrivial MainPIDs | None |
| 2 | 137.90 s | All seven active; five services running with nontrivial MainPIDs | None |

All three samples came from boot ID
`cacedcc1-330e-4e18-9d32-cde257a234e5`. Each checked the actual read/write
ext4 `/dev/sda` root, label `tb371fc-r7-f45`, through the native
`/1d84000.ufshc/` block-device path. The running PID 1 was the root's AArch64
`/usr/lib/systemd/systemd`, with SELinux context
`system_u:system_r:init_t:s0`. SELinux and module-signature enforcement were
enabled. Both systemd targets and all five services named in the parent
README passed in each sample.

The guest hash-checked 177 runtime files, including 80 module files in the
unchanged same-build metadata. This is file verification, not a claim that all
80 modules were loaded. The final intact VERIFIED record followed the three
complete heartbeat records.

The serial bytes record GENI console enable at guest timestamp 4.702197 and
bootconsole disable at 4.703257. Both messages appear twice during the handoff.
The complete final serial file contains **zero NUL bytes**.
[console-handoff-observation.json](console-handoff-observation.json) binds
these exact messages, the raw serial hash, unchanged non-QEMU inputs, exact
boot-argument difference and unchanged `records()` parser AST.

## Strict collection and cleanup

[native-userspace-result.json](native-userspace-result.json) is 12,838 bytes,
SHA-256
`5c4905d9ea6f4c51046cc6417d5dc7aed66464b4ef290c8613d4de8ae56274a7`.
[collector-execution.json](collector-execution.json) records the actual
collector command, return code zero, stdout and empty stderr.

The collector still rejects Python optimization, requires all three complete
records and at least 60 guest seconds, and checks all 177/80 files and the
exact probe and QEMU identities. Its record parser is unchanged from Linux14.
Samples 1 and 2 each had one ordinary timestamp-prefixed inserted printk line;
sample 0 and VERIFIED had none. Original byte spans, hashes and removed lines
are recorded. No NUL or missing-byte reconstruction was performed.

The executed collector retains an obsolete human-readable `scope` string
saying `coherent02`. Its expected-binary assertion, input manifest, launcher
input and all actual binary hashes strictly bind coherent05. The original
collector and receipt were preserved byte-for-byte; the independent handoff
receipt explicitly explains this display-text discrepancy.

The owned diagnostic-stop request caused normal stop and bounded capture,
followed by QMP quit. Launcher and QEMU both returned zero; the child was
reaped. No terminate or kill signal was sent, no cleanup or controller error
was reported, and input fingerprints remained unchanged. The serial observer
found no fatal exception. The launcher's legacy generic userspace and
boot-completed flags remain false; the separate native receipt carries the
narrower verified observation.

## Preserved unsuccessful attempts

| Attempt | Actual outcome | Evidence |
| --- | --- | --- |
| Linux13, coherent04 | Rejected while paused before `cont`; expected old SE4 GI41 identity, observed canonical GI22; zero serial bytes; normal cleanup | [Original launcher receipt](previous-attempts/linux13-prelaunch-identity-mismatch.json) |
| Linux14, coherent04 | Boot reached the read-only probe, but heartbeat JSON contained NULs and missing bytes; original strict collector returned 1; no qualified native receipt | [Strict rejection](previous-attempts/linux14-strict-collector-execution.json), [raw-byte observation](previous-attempts/linux14-handoff-evidence.json), [independent review](previous-attempts/linux14-independent-review.json) |

The GI22 correction changed the expected immutable identity after checking the
canonical source; all base, window, interrupt, wrapper and empty-bus assertions
were retained. [gi22-source-binding.json](gi22-source-binding.json) records
that source contract. The Linux14 collector and input manifest are also
preserved in `previous-attempts/` for the parser and boot-argument comparison.

Linux14's final VERIFIED line did not substitute for its damaged heartbeat
records. Its 19 NUL bytes were not removed or reconstructed. The earlier
hypothesis about simultaneous bootconsole and normal-console output remains
a hypothesis, with the distinct Linux15 observation recorded separately.

## Exact source and durable originals

[run.py](run.py), [collect-native-userspace.py](collect-native-userspace.py),
[input-identities.json](input-identities.json), the boot arguments and the
twelve-module [runtime-source manifest](runtime-source.json) are exact copies.
[source-identities.json](source-identities.json) records every copied file's
original path, size and SHA-256. The unchanged guest probe, service, root
derivation recipe and earlier evidence remain in the parent directory.

The original SSD container directory is
`tb371fc-build-ssd-20261123:/work/r7-native-psci-init-1248-20261129-15`.
Its raw serial is 2,442,020 bytes, SHA-256
`879abb8574cb4d003a574dfc1242fee7982a00cc9f6daade26e0ac870d17fd5b`.
The complete launcher receipt is 133,372 bytes, SHA-256
`d0c919812f9913d3ea64e421c114879025f8886643637c9d797f28816468bd1b`.
Raw serial, deterministic compressed serial, full QMP diagnostics and media
remain outside Git. Historical prepared-not-launched receipts remain
historical preparation records; this completed result supplies execution status.

The scripts contain their actual run-specific absolute paths. A subsequent run
requires a new output directory, manifest, snapshot and binary binding; do not
rerun into this completed directory. The result demonstrates three actual
responses over the stated interval, not continuous service at every instant.
It does not establish rendered graphics, networking, physical tablet operation,
Android userspace or XNU userspace.
