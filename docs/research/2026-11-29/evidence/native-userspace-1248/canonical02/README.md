# Canonical coherent02: native root and timed userspace responses

The 2026-11-29 Linux12 run repeated the native userspace acceptance on the
coherent02 QEMU binary. The kernel, same-build initramfs, 80 module files, proof
root, derived debug-UART DT, verification service and boot arguments are exactly
the Linux11 inputs recorded in the parent directory. No media were repacked.

The new binary is 69,110,192 bytes with SHA-256
`7b423554aaaaf0cd0503b067edbfd48be3bf32f87af42598fb85c7f7e658987c`.
Its build receipt is [qemu-build-result.json](qemu-build-result.json).
The runner uses the public
`run_prepared(..., psci_cpuidle_reference=True)` API. The paused-machine gate
read back `psci-cpuidle-reference=true`; the old
`psci-extended-state` option is absent.

## Actual guest observations

The serial log records the switch to the real root at guest timestamp
84.170366. The same read-only guest probe subsequently produced these samples:

| Sample | Guest uptime | Required services and targets | Failed units |
| --- | --- | --- | --- |
| 0 | 173.79 s | All seven active; five services running with nontrivial MainPIDs | None |
| 1 | 206.27 s | All seven active; five services running with nontrivial MainPIDs | None |
| 2 | 238.64 s | All seven active; five services running with nontrivial MainPIDs | None |

The measured interval was **64.85 guest seconds**. The intact
`TB371FC_NATIVE_USERSPACE_VERIFIED` record follows all three samples. Each
sample checked the actual read/write ext4 `/dev/sda` root through the native
UFS path, the root's AArch64 systemd PID 1 with `init_t` context, enabled SELinux
and module-signature enforcement, and the seven units listed in the parent
README. The guest SHA-256 checked 177 runtime files, including the 80 module
files named by the unchanged same-build metadata.

This demonstrates three successful responses across the measured interval;
it does not establish every instant between samples or a longer workload.
An active `graphical.target` is systemd state, not rendered display output.
Network connectivity and physical tablet operation were not tested. Neither
`cpuidle.off=1` nor `clk_ignore_unused` was used. The DT remains the explicit
development variant.

## Receipt and collection

[native-userspace-result.json](native-userspace-result.json) is 13,016 bytes,
SHA-256
`26c5151d582cf56fa6533f8cfac2d04cd9e8ed20b95ebcb33182780ff7e7fa01`.
It records `native_userspace_verified=true` and the canonical binary
revalidation. The exact binary identity is asserted against both the input
manifest and the launcher result. The original launcher's generic
`userspace_verified` and `boot_completed_verified` flags remain false and
were not rewritten.

The new collector additionally refuses Python optimization, requires at least
60 guest seconds, and checks the public PSCI property's paused readback.
It preserves the original UART bytes. Samples 1 and 2 each contained two
timestamp-prefixed inserted log lines; recovery records their exact byte
spans, hashes and removed text. Sample 0 and the final verification marker
were intact.

The owned diagnostic-stop request caused normal stop, bounded capture, QMP
quit and child reaping. Both launcher and QEMU returned zero. No terminate or
kill signal was sent; cleanup reported no errors. Input fingerprints remained
unchanged, and the complete serial observation found no fatal exception.

The immutable original directory is
`tb371fc-build-ssd-20261123:/work/r7-native-psci-init-1248-20261129-12`.
Its raw serial file is 6,527,295 bytes, SHA-256
`70d4232ad323032676f22c86a40e6a3da136b3551d2903662735548c13d3948e`.
Large media, raw logs and the complete launcher diagnostics remain outside Git.

The executed [run.py](run.py), [collector](collect-native-userspace.py),
[input manifest](input-identities.json), [boot arguments](bootargs-diagnostic.json)
and [launcher-source manifest](runtime-source.json) are copied byte-for-byte.
[source-identities.json](source-identities.json) records the original paths and
copy hashes. The unchanged probe, systemd unit and root derivation recipe are
in the parent directory.

For another run, use a new output directory and a new disposable block snapshot,
bind the actual candidate binary, and preserve a separate execution receipt.
The original Linux11 receipt and its pending-canonical field remain historical
facts; this directory supplies the distinct observation for coherent02.
