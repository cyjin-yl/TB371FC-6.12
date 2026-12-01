# Single-record PID1 logging and the retained TB371FC reference diagnostic

## Actual result

The new diagnostic initrd completed all nine required markers with the existing
kernel02 Image, 84 signed module payloads, external 80e DT and PR111 board
emulator. The host then issued QMP `quit`, received its response and reaped the
QEMU child with exit 0 and an empty owned process group. This is a **PASS for
the record-initrd kernel and module diagnostic under the explicit PDC, LLCC
and SPMI reference models**.

It does not qualify the default board model or physical TB371FC hardware.
Platform probes did not all succeed. The retained serial log still contains
cmd-db error -22, AOSS QMP magic mismatch/error -22, uninitialized SMEM,
PSCI messages, PMIC-child IRQ translation failures and the initial console
warning. Supplier insertion succeeds independently of those platform-probe
results; it is not evidence that clocks, power, display, PMIC children or
analog behavior work.

| Stage | Actual observation | Result |
|---|---|---|
| Original SPMI reference run | Five markers; the 600-second deadline expired | Failed, retained unchanged |
| Extracted actual C transport regression | 17 cases; two AArch64 compiles and 17 QEMU-user children, all exit 0 and reaped | Passed within the explicit syscall/burst model |
| New initrd producer | New static AArch64 PID1 and four-vector SHA256 self-test; complete input readback | Passed; no kernel rebuild or signing |
| Same-profile record-initrd guest | Nine markers; QMP quit, child exit 0 and reaped | Passed within the stated reference scope |

The original run was 2026-12-01 12:26:53.122823–12:36:53.685341 UTC.
The successful QEMU child ran 13:28:24.465619–13:28:36.279228 UTC;
post-run verification completed at 13:28:38.623575 UTC. The same 600-second
guest deadline, memory/resource gate, exact CPU inventory, nine-marker
ledger and child cleanup rules apply to both generations.

## What the nine markers prove

The actual serial record and receipt contain these nine unique markers, in
order, with no duplicates. The values are checked, not just their presence.

| Phase | Value | Scope |
|---|---:|---|
| `pid1` | 1 | The diagnostic program is PID1 |
| `kernel-identity` | 1 | Expected uname release and AArch64 architecture |
| `machine-tb371fc` | 1 | The selected diagnostic machine identity matches |
| `signature-enforcement` | 1 | The actual module signature enforcement sysfs value is enabled |
| `module-sha256` | 84 | Every one of the 84 embedded signed module payloads has its fixed hash |
| `early-suppliers` | 6 | All six modules in the fixed early dependency order return success from `finit_module` |
| `unsigned-module-rejection` | -129 | The signature-stripped autofs4 negative sample is rejected with `EKEYREJECTED` |
| `signed-module-live` | 1 | The signed autofs4 module loads and its actual sysfs state is live |
| `passed-tb371fc` | 84 | The entire preceding ledger completed |

All 84 payloads were hashed. The result does **not** say all 84 modules were
inserted, or that the six suppliers' associated platform devices successfully
probed. The guest waits after its final marker; it does not power off the
machine. QMP termination remains owned by the host runner.

## The logging fault and narrow change

The original `fresh_minimal_init.c` wrote the priority prefix `<6>` and the
JSON line separately to the same `/dev/kmsg` open file description. The sealed
6.12 source gives each such description a five-second, ten-record ratelimit.
Each write consumes an admission attempt before priority parsing. A write
dropped by the ratelimit can return its original full length without creating
a log record.

The failed guest's five marker lines and five intervening empty records,
within the observed 4.744525–5.115464-second window, are consistent with that
two-write mechanism. The actual C transport harness reproduces it under an
explicit ten-record model. **Neither the old guest's internal descriptor
number, ratelimit counter, nor each individual syscall return was observed.**
The harness's unavailable-stdout and interruption models are controlled test
conditions, not a trace of those unobserved internals.

The independent `fresh_minimal_record_init.c` makes only three related
changes:

1. Each kmsg event is one complete `<6>` + JSON + newline write.
2. Only `EINTR` retries that whole record. A short write, zero or another error
   does not append a suffix or retry the record. The void emitter does not
   convert a full return length into a delivery acknowledgement; the external
   nine-marker ledger remains mandatory.
3. A newly opened kmsg descriptor in 0, 1 or 2 is duplicated to at least 3 with
   AArch64 `fcntl` syscall 25 and `F_DUPFD_CLOEXEC` 1030, and only the newly
   opened low descriptor is closed. The duplicate shares the original file
   description and ratelimit state. Duplication failure leaves kmsg unavailable;
   it does not fall back to the low descriptor. An existing descriptor at least
   3 is left alone. Closing a descriptor is not blindly retried after EINTR.

This also prevents stdout or later console reopening from aliasing or replacing
the logging descriptor. The old guest was not instrumented to establish that
such an alias actually occurred there. Stdout retains its stream partial-write
handling. The kernel ratelimit, signature policy, payload cohort, marker values
and all emulator reference selections are unchanged.

The old C file and its producer's fixed C hash remain intact. The new producer
and consumer have independent names, schemas, output namespaces and receipts.

## Validation that actually ran

The transport runner extracts contiguous emitter/descriptor fragments from
the actual old and new C sources, compiles two static AArch64 harnesses, then
runs 17 cases with the fixed QEMU-user tool. Its preserved raw reports cover
low descriptors 0/1/2, an already private descriptor, open/duplication failures,
fcntl and close interruption, unavailable stdout, stream partial writes, and
kmsg short/zero/error outcomes.

The old emitter generates 18 write attempts, ten stored records and only five
accepted markers in the model. The new ordinary burst produces nine complete
records. A single modeled interruption after admission still fits the ten
attempt budget; two such interruptions yield only eight markers and a failed
ledger. Successful syscall-length returns after bucket exhaustion are therefore
not treated as diagnostic success. These 17 cases are transport evidence,
not full-system signature or supplier acceptance.

The separate contract suite has **46 test methods**: 25 retained methods
(eight ledger, thirteen CPU inventory and four namespace cases) plus 21 new
methods (two positive/identity sanity checks and nineteen rejection methods,
some with subcases). Its synthetic fixtures validate rejection logic; they do
not replace the real sealed inputs or live guest. The dedicated CI job repeats
these pure contract tests and validates the public archive. It does not claim
to repeat the sealed local AArch64 harness or full-system guest.

The actual initrd build used the unchanged restart consumer `4116ca0d…`
and original minimal03 receipt `de7b6850…` as explicit anchors. The old live
qualification remains failed and historical process continuity remains false.
The fixed restart contract permits only the previously observed device-number
transition 171 to 236; container identity/image/mounts, every other required
stat field, contents, current tools, current epoch and 13 mapped Python ELF
objects remain bound before and after execution. It does not rescan the full
source tree or pretend the original kernel producer ran again.

Both raw cpio and gzip are read back and included in the producer's 116 tracked
inputs. The consumer rechecks the producer's full public-input set and its own
142 inputs. Independent readback found that the new and old newc archives have
163 records: only `init` and `etc/tb371fc-fresh-minimal.json` changed; the
other 161 headers and payloads are byte-for-byte identical. All 84 signed
modules, the original six-module dependency order, the 95,992-byte unsigned
negative sample and the compiled payload header remain identical.

## Fixed emulator scope

The unchanged board selection is:

```text
-M tb371fc,ufs-enabled=off,hyp-timer-ppi=10,spmi-profile=reference
-global qcom-pdc.reference-version=0x20000
-global qcom-sm8250-llcc.enabled-reference=on
-accel tcg,thread=multi -m 8192 -smp 8
```

The exact inventory contains four Cortex-A55 and four Cortex-A77 application
processors plus the fixed auxiliary GMU Cortex-M3. The QMP `target=aarch64`
label is the emulator target label, not the M3 instruction-set architecture.
No `-cpu` override, disk, UFS, RAM preallocation, optional SPMI USB/I/O/test
peripheral, or new hardware constant was introduced.

PDC v2.0, the four-bank LLCC reference and SPMI v5/APID/owner/PMIC revision
tables are emulator reference data. Their corresponding physical values were
not captured. Default-board, physical-hardware, platform-probe, clock/power,
display, cache/coherence, PMIC-child/analog, full Fedora and SELinux runtime
qualification all remain false.

## Reproducible identities and evidence

The original kernel was built from the #50 development source02/kernel02
generation, before these later source/evidence commits. Publication on a newer
main branch does not change that provenance.

| Object | Bytes | SHA256 |
|---|---:|---|
| New PID1 C | 13,368 | `ae116c57adc524b9af6e2a0ccc40a3b6993f970085698a96b5e3527ffc2e3781` |
| Actual transport receipt | 95,829 | `b627ed1b4e27db7d2dac577af8dedeb8ac2ce373faa3e4db8a23f607c666f6f9` |
| Original failed guest receipt | 90,262 | `ed311675a14bbcdeacb8c3492de98de61fe8d25b67ba4ad226f877996b58f395` |
| New initrd build receipt | 249,371 | `0e7f1edc4d793b532c8eb336b5df9beb0e084b228ebdf78721e8210c51c9d82b` |
| New compressed initrd | 2,808,927 | `55d9dee967569a8ba376b16114d1b5507f7ff2c016fa489a045ef5aab22f5692` |
| Successful guest receipt | 170,509 | `b4fabed23eef8fbd74d650d93ce33365a210e7b9b1d60083c2cc26488bed3fe6` |
| Successful serial log | 50,054 | `04dfde3dc33c2c5d1c34c4bcceb5d37262bf9fd060cc7afdfbbf57792571bd07` |
| Unchanged kernel Image | 41,236,488 | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Unchanged runtime DT | 127,416 | `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Unchanged PR111 board QEMU | 68,988,816 | `e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8` |

The [manifest](../../../../docs/research/2026-12-01/evidence/minimal-record-logging/manifest.json)
lists each archived member's exact original path, length and SHA256. The
[public archive](../../../../docs/research/2026-12-01/evidence/minimal-record-logging/public-evidence.tar.gz)
contains 91 original text files copied without rewriting, plus the new
integer-preserving copy receipt. It includes the old failure, source generations,
sealed printk/ratelimit/syscall headers, generated C harnesses, all transport
and build stdout/stderr, contract logs, and the successful raw serial/QMP-bearing
receipt. Tar members are ordinary files with normalized mode 0600, uid/gid 0
and timestamp 0; normalization applies to archive headers, not recorded source
metadata or receipt bytes.

No kernel Image, module, initrd, executable ELF, signing private key or
credential is included in this public archive. The signing key was not read
by these transport, initrd, guest or publication consumers; the earlier kernel
build did generate and use its key. This publication does not imply otherwise.
