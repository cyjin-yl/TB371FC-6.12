# Explicit L3 memory snapshot extraction

This change connects the separately reviewed PID1 extractor and host decoder to
the existing consumer build and run paths. It is an optional diagnostic
transport. The original full-profile checks, including the 184 observations and
strict CPU-to-L3 request validation, still decide the overall result.

The sole source parent for this wiring change is
[dd45c4b298212575b02ff32850c40eb6fdac307b](https://github.com/cyjin-yl/TB371FC-6.12/commit/dd45c4b298212575b02ff32850c40eb6fdac307b).
That parent supplies the independent memory-profile input admission. This
three-file change does not modify PID1, the transport decoder, earlier fixtures,
DT sources, generated headers or workflows. Before its new tests or selected
build can run, it must be combined with the three reviewed extractor files from
[9c707919fa641b8ebcd3764af2d2c3225f427526](https://github.com/cyjin-yl/TB371FC-6.12/commit/9c707919fa641b8ebcd3764af2d2c3225f427526).
The source identities below are mandatory; an unknown first-seen file cannot
supply a replacement identity.

## Selection and default behavior

The new build and run option is:

    --l3-icc-memory-snapshot-extract

Its Python counterpart is the strictly boolean
`l3_icc_memory_snapshot_extract`, defaulting to `False`. A selected build or run
also requires all of the following existing selections:

- `--l3-icc-memory-snapshot-inputs`, with the separately admitted memory-profile
  public bundle;
- the CPUFreq profile and its ADC5 multi compile path;
- `--native-mdss`, with its existing native QCE/BWMON, USB, UFS and synthetic
  USB-input prerequisites.

The memory-profile input flag is still mutually exclusive with the old
`--l3-icc-diagnostic-inputs` printk profile. Presence of a transport marker,
decoder file or build field cannot enable extraction. A selected build must be
run with the same explicit selection. Disabling the selector while leaving any
of its four reserved record fields fails before launch.

When the selector is false, the helper does not read the decoder or the new C
source pins, capture extraction inputs, create a recovered snapshot, add
extraction fields, or pass a new argument to QEMU. The existing input-only mode
continues to admit and retain public input bytes without extracting anything.
Existing compile and QEMU command generation retain their ordinary behavior.
The new macro name is reserved: direct definition or revocation through
`--cc-arg` is rejected whether or not extraction is selected.

This change adds no inherited runtime descriptor. The existing seven-FD
contract, full DT, 600-second outer deadline, 64 MiB trace limit, USB/UFS
acceptance, native children and strict total-profile predicates remain in
place. The new output file is opened briefly by the host for retention; it is
not passed to QEMU.

## Fixed source and build binding

Both files are in
`scripts/research/system-kernel/research7-rpmh-clock/`.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `mm8013_ktz_consumer_init.c` | 135067 | `22cf4fcffa40940a3e99db94c289ded11fb736366c438deb29778119d11c524c` |
| `l3_icc_memory_transport.py` | 10107 | `edde08bf67f7d979ae93e2c576a80444cb77e535d6bec133848287142de3e158` |

These are the exact C and decoder bytes in the cited extractor source
checkpoint. They do not identify a future compiler output, kernel artifact,
runtime serial or recovered snapshot.

The selected build records a configuration with schema
`tb371fc-l3-icc-memory-extract-configuration-v1`. It binds the memory diagnostic
profile, the exact compile definition
`CONSUMER_L3_ICC_MEMORY_EXTRACT=1`, both source identities, the transport
namespace and a maximum recovered file size of 73823 bytes. It explicitly
denies live-seq0 association, complete capture, ICC causality and physical or
guest qualification.

The existing init compile receives exactly one dedicated
`-DCONSUMER_L3_ICC_MEMORY_EXTRACT=1`. No such definition is added to the
independent AF_ALG probe or DT commands. The new binder requires one declared
successful `compile-init` entry, an integer zero exit, the current fixed C path,
that one macro token and the exact output path. The existing
`inputs.init_source` identity must match the fixed C bytes. This checks the
retained build association; it is not independent attestation of compiler
execution.

The selected build's actual init file must be a bounded AArch64 ELF with the
existing native ELF checks. Its bytes and SHA-256 are recorded in both the
existing artifact identity and the extraction-specific init field. Existing
newc verification independently requires the one `init` payload to match that
identity. The original signed-module cohort, Image/config checks, three plan
headers and AF_ALG payload remain under their existing gates.

The new build also captures the two current source files and checks their
content and inode identity again before setting `build_completed`. A later
selected run rechecks the build configuration, source declaration, compile
entry, actual init and original payload. It captures the two sources, init and
retained `build.json` and checks the same current files before launch.

## Runtime records and source authentication

Only selected records contain these keys:

| Key | Build | Launch | Final run |
| --- | --- | --- | --- |
| `l3_icc_memory_snapshot_extract_configuration` | Exact selection and fixed source declarations | Same configuration | Same configuration |
| `l3_icc_memory_snapshot_extract_init` | Actual bounded init ELF identity | Same build identity | Same build identity |
| `l3_icc_memory_snapshot_extract_capture` | Absent | Current source/init/build named-file capture | Same capture, subsequently rechecked |
| `l3_icc_memory_snapshot_extract_result` | Absent | Absent | Independent finite diagnostic result |

A build record cannot claim runtime capture or results. Configuration
comparison uses serialized typed values, so an integer is not accepted in
place of a boolean. The actual source captures contain current regular-file
identity and inode metadata. They are observations of named files at those
checks, not a claim to reobserve runtime FDs after those FDs have closed.

Only the fixed, bounded decoder bytes are passed to the existing `load_guard`
loader under `consumer_l3_icc_memory_transport`. The helper verifies their
identity before loading. Neither bundle data nor bytes reconstructed from the
guest are executed. The decoder's own
`source_or_binary_identity_authenticated=False` remains unchanged; the outer
consumer separately reports its input-retention checks.

## One original serial observation

The extraction input is the exact immutable byte string obtained by the
existing normal-path serial snapshot after QEMU returns. Its identity must
match that snapshot. The new path does not reopen serial in order to obtain an
alternative input and does not decode a second observation.

This distinction matters on timeout. Existing failure handling may reread
serial for bounded failure artifacts. That later read does not establish the
normal-path snapshot and cannot populate the extraction input. If the normal
snapshot was never reached, the independent result is unavailable with
`original-runtime-serial-snapshot-unavailable`. No decoder is loaded and no
recovered file is created for this case, even if `serial.log` now exists.

The decoder receives the original bytes through
`decode_transport(raw) -> (report, snapshot)`. It independently validates the
single `TB371FC_L3_ICC_MEMORY_HEX_V1` envelope and the bounded snapshot file
format. It does not call the original L3 validator or interpret the payload
into requests, callback pairs, clocks or causes.

A valid transported prefix with `capture_failed=1` remains available as a
prefix. Its format can be valid while its capture is incomplete. A zero
capture-failure flag also does not prove that every relevant kernel call was
captured.

## Recovered file and final retention

After successful decoding, the exact recovered bytes are written once to
`l3-icc-memory-snapshot.bin` in the run output, with an exclusive no-follow
creation and mode `0600`. Existing files are rejected rather than overwritten.
The result contains the snapshot filename, bytes and SHA-256, and the bounded
decoder report; it does not inline the recovered bytes or full serial.

Before setting `diagnostic_available=True`, the helper checks all of these:

1. The original serial still matches its retained named file.
2. The bundle's retained public bytes still match the original input snapshot.
3. The two fixed sources, actual init and retained build record still match
   their current named-file captures.
4. The recovered snapshot still matches the first post-write content and inode
   capture.

The finite result is limited to 16 KiB. Decoder errors keep their closed
error labels and finite identities. Other input or retention errors receive a
bounded message. A partial or rejected recovered file does not receive a
verified receipt and cannot replace an earlier input.

The independent result has schema
`tb371fc-l3-icc-memory-extract-result-v1`. It can report
`diagnostic_available`, `retained_inputs_verified`, `retained_serial_verified`
and `retained_snapshot_verified`. Its `qualified`, `runtime_qualified`,
`physical_qualified`, `live_seq0_associated`, `complete_capture_proven`,
`icc_causality_proven` and `synchronous_console_cause_proven` remain false.

Extraction runs during final retention without replacing a prior strict
failure. If the original full validator rejects CPU/L3, that exact error
remains primary even if extraction subsequently fails. If the original gates
succeeded but final extraction retention fails, the run records
`guest_checks_completed=False`, writes its result and exits nonzero. Successful
transport never promotes the original overall verdict.

## Time and causality limits

The kernel captures a bounded committed prefix, and each debugfs open returns
one fixed snapshot. PID1 transports that file after its ordinary complete
records, before poweroff. The emitted serial LF positions are transport
positions, not the times of the earlier ICC calls. The snapshot supplies no
capture timestamp.

Consequently this change does not feed recovered payload lines into the live
seq0 analyzer, associate them with a CPU transition, prove the effective L3
clock, explain ICC synchronization, or identify synchronous console output as
the cause of an earlier timeout. Any later analysis needs its own explicit
evidence and ambiguity rules.

## Source verification and test boundaries

The new `test_l3_icc_memory_snapshot_extract.py` defines fourteen independent
ordinary unittest methods. It composes existing owned setup helpers without
inheriting or rediscovering their test methods.

The fixtures use real public input admission, Image/config matching,
dependency plans, header generation, newc construction, source snapshots and
named-file retention. They load and call the actual fixed decoder. Positive
and negative cases cover strict selection, default isolation, macro
definition/revocation, configuration and init identity changes, malformed or
unavailable transport, real source replacement, late recovered-file changes,
the original strict error, timeout's absent normal serial snapshot and the
seven inherited FDs closing on failure.

Build and run control-flow fixtures deliberately substitute compiler, DT,
QEMU/source-qualification and final strict-validator boundaries. Their inert
ELF bytes and authored serial are not kernel or guest qualification. Late
source and snapshot tests alter actual owned file bytes or replace actual
inodes; they do not mock away the retention predicate or real decoder.

The separate twelve-method transport suite from the extractor checkpoint
performs the C-fragment checks and AArch64 compile-only comparison, with the
required compilers present. Root integration must run both new suites in
ordinary and `-O` modes after the existing compiler-install step, while
preserving the existing source regression and compile gates. This source
candidate itself was not executed, compiled, published as a ref or used to
launch a guest. No future runtime/artifact identity is fabricated here.
