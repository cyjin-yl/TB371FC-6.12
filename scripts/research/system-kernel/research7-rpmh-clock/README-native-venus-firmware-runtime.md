# Explicit Venus firmware runtime inputs

This slice connects the fixed eleven-file firmware admission to the existing
native Venus consumer build, payload checking, launch inputs and final retention.
It does not supply those eleven files, download them, run a guest, authenticate
firmware, or establish a Venus probe result. The QEMU orchestrator's fixed Linux
source map and its artifact publication policy still need a separate integration
change before an outer runtime can select this interface.

The parent is `3b03111141d9b76dc77c0cc906b36afcc169ddea`. Its independent
`native_venus_firmware_build.py` remains available. That bridge's separate
archive and sidecar layout is not a consumer runtime build record. The runtime
path below writes the selected archive into the original launch role itself.

## Explicit selection and closed default

The consumer's existing `build` and `run` parsers now accept both:

- `--native-venus-firmware-inputs`, an explicit boolean opt-in.
- `--native-venus-firmware-directory PATH`, a separate directory containing
  exactly the fixed eleven source basenames.

The selector requires the existing native Venus selection, which in turn
requires CPUFreq, UFS, USB, the native QCE/BWMON and MDSS chain, native VIDEOCC,
and the memory snapshot input/extraction selectors. Firmware additionally
requires the admitted N32 cohort. The module bundle remains the same 39-file
public input; firmware is a separate input to archive construction.

A missing selector does not infer selection from a directory, archive contents,
or record fields. Off mode rejects a supplied firmware directory and all five
firmware build/runtime fields before loading or reading the new helper. Its
archive goes through the previous packer and checker unchanged. The independent
bridge also rejects combining its selected operation with this runtime selector:
it requires a default, unextended baseline build.

`native_venus_configuration.external_firmware_input_added` is true only for
this explicit selection; its remaining probe, firmware loading, PAS9, HFI and
physical qualification fields stay false. This configuration is a selection
declaration, not proof that a build or guest completed.

## Fixed bytes and path policy

The recorded loader set is unchanged: source `venus.mdt` is copied byte for
byte to `lib/firmware/qcom/sm8250/lenovo/tb371fc/venus.mbn`; `venus.b02`
through `venus.b10` and `venus.b19` retain their basenames in that directory.
The fixed eleven identities total 937,888 bytes. The thirteen historical
captured objects also included `b00` and `b01`; those are not additional
loader inputs. No split is regenerated and no metadata parser is added.

The destination follows the fixed Round 15 DT firmware-name property. The
public metadata and DT source identities remain those recorded at
`52ace76cf705c8ecf2e24ef39c5a77c2ec8c56a1`. This is the provenance of the
declarations, not the identity of the current executing consumer.

The real admission retains the existing directory walk, exact entry inventory,
regular-file and link checks, fixed byte lengths and SHA-256 values, and final
named-directory/file observations. No public expected-identity or synthetic
policy argument is introduced. The directory must be disjoint from build/run
outputs and protected inputs, checking lexical and resolved paths; symlink
aliases and parent traversal are rejected.

Archive construction keeps the existing skeleton's complete tuple inventory.
Any already occupied destination, destination descendant, or equivalent
noncanonical name is rejected. Existing destination ancestors must be directory
entries. Other old paths, including any unrelated historical firmware tuples,
remain unchanged. Missing ancestor directories and the eleven new files use the
existing explicit archive modes; these modes are policy, not stock measurements.

## One selected archive throughout the actual path

| Phase | Actual work and retained relationship |
| --- | --- |
| Build before firmware input | Existing full bundle/config/Image checks, four same-N headers, PID1/probe ELF checks, full DT comparison and pinned original skeleton reconstruction complete. |
| Baseline | `native-venus-baseline.cpio.gz` is exclusively created from that complete ordinary archive; its gzip/newc identities are separate from the launch artifact map. |
| Selected output | Fixed admission adds the eleven entries to the internally reconstructed baseline. `initramfs.cpio.gz` is exclusively written once with the extended deterministic gzip bytes. |
| Build completion | Both write-time named captures survive admission finalization and are compared before receipt publication. The full payload checker and final captures must still pass. |
| Run before launch | The original completed build, configuration, full module package, four headers, source captures, DT and complete expected archive are checked. |
| Launch | The original four launch roles are copied into the private snapshot directory. The initramfs role, its declared identity and its passed descriptor all select the extended archive. |
| After exit | The same complete payload check and original firmware captures run before obtaining the normal post-exit serial tuple. |
| Finally | Fixed inputs, complete expected archive, source and output captures are rechecked independently of the original global verdict; original failure text takes priority. |

The original launch names remain `Image`, `initramfs.cpio.gz`,
`consumer.dtb` and `round17-baseline.dtb`. The extra baseline is a retained
build product, not a fifth launch role. Firmware adds no descriptor: the QEMU
executable, four launch inputs, UFS fixture and USB model input still account
for the original seven passed descriptors.

The baseline is never first written to the selected role and later relabeled.
Exclusive creation prevents overwriting either an existing baseline or an
existing selected archive. A failed operation can leave incomplete build
outputs for diagnosis, but it does not publish a completed build or change the
verified baseline's identity to match a replacement.

## Complete expected-newc validation

`_native_venus_payload_base` is an internal extraction of the existing
validator. It keeps the full N module inventory, config and Image checks,
actual probe and PID1 ELF validation, four header bytes, base/root views,
compiled-source and command declarations, and DT relationships. It reads and
authenticates the original skeleton against the unchanged `INITRD_SHA` and
calls the existing `replace_native_venus_payloads`.

The on checker then admits the fixed eleven files, appends them to that exact
baseline, and compares the deterministic compressed bytes and the whole
uncompressed archive. Every module, PID1, probe, old tuple and added tuple is
covered. There is no filtering of unknown extra entries and no public parameter
for arbitrary expected newc bytes or admission policy.

The existing `check_cpufreq_runtime_payloads`,
`check_native_venus_payloads` and `retain_native_venus` accept the same two
firmware keyword arguments. Their off defaults retain the original behavior.
`run_guest` passes the selected values at its initial, pre-launch, post-exit and
final boundaries. The original normal serial tuple is still required for the
independent memory and Venus observations; timeout, nonzero exit and an early
input failure do not obtain that tuple from a failure-time serial fallback.

No 184-check prerequisite, strict CPU/L3 predicate, descriptor rule, full-DT
requirement, 600-second outer timeout or existing trace limit changes. A valid
firmware input-retention result can accompany an unchanged strict L3 failure;
it does not turn that failure into guest success.

## Source dependency and lifetime

There is no consumer/helper hash cycle:

| Source | Fixed dependency or observation |
| --- | --- |
| `mm8013_ktz_consumer.py` | Does not contain an expected hash for the firmware helper. Reads its exact selected bytes, loads that byte buffer, and retains named identities for both files. |
| `native_venus_firmware_inputs.py` | Hardpins the frozen consumer and the three unchanged public metadata/DT sources in one direction. |
| `native_venus_firmware_build.py` | Hardpins that consumer and firmware helper after both are frozen. |
| Existing bridge test | Hardpins the resulting bridge; its eight test bodies remain unchanged. |
| Workflow | Hardpins the new runtime test, consumer and helper, runs normal and optimized host tests, and rechecks their identities after the test commands. |
| Future outer QEMU integration | Must authenticate the current fixed Linux commit and complete selected source inventory, including this caller and helper; this slice does not modify that orchestrator. |

The helper contract is now `tb371fc-native-venus-firmware-contract-v2`.
`metadata_source_commit` and the three `metadata_source_paths` describe the
historical declarations. `consumer_source_identity` names the current pinned
caller. A historical commit label is not reused to certify current runtime code.

Internal source capture proves which bytes were loaded and that their named
files match at the final observation. It is not a replacement for external
fixed-source authentication. The public verifier accordingly reports
`source_authentication_verified=false`. The standalone helper's false
runtime/qualification flags keep their utility-only scope; the consumer records
its actual selection separately.

File lifetime statements are also limited: initial and final named stat/byte
comparisons are not continuous descriptor retention. The firmware directory
and eleven source leaves remain inside the fixed helper's retained-input
scope. Baseline and selected archive captures begin immediately after their
writes and remain the comparison target through context exit and build
completion. The public checker/verifier captures before its complete check and
compares afterward, so a same-byte inode replacement during admission cannot
become a new accepted first capture. Launch artifact descriptor lifetime
continues to be checked by the existing snapshot machinery.

## Record and verifier interface

Build adds exactly three independent fields:

- `native_venus_firmware_inputs`: fixed admission/construction receipt,
  including the eleven input and four public-source named observations.
- `native_venus_firmware_baseline`: fixed name plus baseline gzip/newc identities.
- `native_venus_firmware_sources`: actual consumer/helper byte identities.

Launch/run copy those build declarations and add
`native_venus_firmware_input_capture`, containing the two actual runtime
source captures and the baseline/selected archive captures. The run finally
path adds `native_venus_firmware_retention`. Build-stage validation rejects
runtime-only capture/retention fields.

`verify_native_venus_firmware_runtime_inputs(artifacts, build_record,
expected_sha, ...)` is the single public read-only integration seam for a
future outer orchestrator. It calls the complete production checker and returns
bounded selected gzip/newc and baseline identities, the canonical receipt
identity, actual source identities and the initial/final input capture. Off
returns `None` only after rejecting orphan fields and a supplied directory.

Its `verification_completed` describes this input check. It does not
independently observe the runtime pass_fds or closed runtime descriptor inodes,
and does not assert firmware loading, authentication, HFI initialization,
probe completion, physical behavior or overall guest success.

The new receipt, public verifier result and final retention object each have a
128 KiB limit on their actual pretty JSON encoding, including their field-name
wrapper and trailing newline. Compact canonical JSON is used only for the
receipt's byte identity, not to estimate pretty-output size. These are bounds
on the added firmware objects, not a new claim that the complete pre-existing
build/run report is at most 128 KiB. The existing archive/gunzip bound remains
`CPUFREQ_BUNDLE_MAX_BYTES` (128 MiB); original 64 MiB trace and other selected
runtime limits are unchanged.

## Authored validation and remaining work

The new eight-method host suite exercises the actual consumer build/check/run
and retention functions. Its positive acquisition continuation uses visibly
synthetic bytes and the real private directory lifetime primitive; it never
changes the fixed production identity table or replaces a validation predicate.

The cases cover default/off byte equality and no new input reads; public fixed
admission rejecting the synthetic directory; N32/full-DT/isolation ordering;
one selected write and complete newc reconstruction; orphan/typed receipt,
source and added/changed archive refusals; same-byte inode replacement during
admission exit for build and public checks; selected descriptor bytes and seven
closed descriptors; original strict failure versus authored success; timeout,
nonzero and pre-tuple input failure; and late source/input/output changes with
original error priority.

The inherited compiler, DT decoding, QEMU boundary and global strict verdict
are explicitly authored external seams. Module bundle/header/newc checkers,
named-input retention, the three existing protocol parsers, the fixed memory
decoder and run control flow remain actual production code. No firmware parser,
firmware execution or new guest is part of these tests. The existing full
AArch64 source compilation remains in the workflow; this change does not alter
the C source.

The suite reads the already pinned historical R17 skeleton through the existing
build/check path and preserves all its tuples. It does not retrieve the fixed
eleven new firmware inputs or claim that the historical skeleton has no other
firmware entries.

At source authoring time these new tests have not run. Normal PR CI must supply
their execution evidence. A future outer integration must pin the new Linux
sources, propagate both selectors and real phase fields, and explicitly handle
the extended archive in artifact publication. Real fixed-input admission, a
guest run, the original strict L3 verdict, and any firmware/PAS9/HFI/probe
qualification remain separate evidence requirements.
