# Native Venus firmware build and launch-input bridge

This slice adds two callable host APIs. They retain a complete, unchanged native
Venus baseline build and can construct a separate firmware-bearing initramfs.
They can subsequently re-admit that pair as launch **inputs**. They do not launch
QEMU, create a launch descriptor tuple, or make the existing consumer run/child
validators accept the extended archive.

The sole source baseline is
[3c363db01b0aa38b80dac00077c6c05ad0f09b75](https://github.com/cyjin-yl/TB371FC-6.12/tree/3c363db01b0aa38b80dac00077c6c05ad0f09b75).
The existing consumer, PID1 C, standalone firmware module, module manifests,
kernel, DT policy and all old test bodies remain unchanged.

## Source and input authentication

The bridge pins and loads these two actual public sources:

| Source in this directory | Bytes | SHA-256 |
|---|---:|---|
| mm8013_ktz_consumer.py | 638041 | 481ca05f7224057b3c0b9d9fe7a7b9ac83715908495759225fe3e2d80e2264b6 |
| native_venus_firmware_inputs.py | 19334 | 62e41c38e58ec7ac681011e3921117384b00c59aa97cf98bb5be4c38766da3e5d |

The new bridge itself is independently pinned by its test and the added workflow
step before the test imports its bytes. An application integrating these APIs
must likewise authenticate the actual new caller source. There is no public
expected-self-hash override, and the old consumer/firmware declaration commit
does not authenticate this new module.

Each selected call captures and finally rechecks the bridge, both pinned modules,
the existing native compile sources, and the fixed memory-extraction C/decoder
sources. Their named identities include inode, mode, link count, size and times.
The standalone firmware module separately retains its four fixed public
metadata/DT/consumer dependencies. These observations do not authenticate a
compiler executable, every imported library, an entire checkout, or a guest.

The fixed eleven-file firmware admission is unchanged. It accepts the recorded
937888-byte set only: venus.mdt plus b02–b10 and b19, mapping the metadata bytes
unchanged to lib/firmware/qcom/sm8250/lenovo/tb371fc/venus.mbn. The thirteen-file
historical capture also contains b00/b01, which are not loader inputs and are
rejected as extras. The public input module's
[contract documentation](README-native-venus-firmware-inputs.md) records the
exact identities, current DTS path, split-file selection and archive policy.

No firmware body was read to author this bridge. No private copy is claimed to
be available. There is no download, firmware decoder, authentication backend or
variable production identity table.

## Public APIs

The module is native_venus_firmware_build.py. It adds no existing CLI selector
and changes no existing consumer dispatch.

~~~python
build_native_venus_firmware(args, *, firmware_directory=None)

check_native_venus_firmware_launch_inputs(
    output, expected_receipt, manifest_sha,
    *, firmware_directory, native_qfprom_word_reference=None
)
~~~

args is the unchanged consumer build namespace. In the default None case, the
first API returns consumer.build(args) directly, before any new source,
directory or firmware operation. The original output location, stdout, return
value and archive construction are preserved.

An explicit Path selects the extension. The original namespace is not mutated.
Its output must name a new directory, whose parent already exists directly.
The firmware directory, new output, module bundle, Linux source and repository/
evidence trees must be disjoint. Existing protected inputs are checked through
both their lexical and resolved paths, so a Linux-source symlink cannot hide an
output located inside that input tree. The firmware reader still independently
rejects symlinks in every supplied path component.

The selected builder creates output/baseline and invokes the real original
consumer.build with that location. It then runs the existing native payload
validator and full-DT comparison before reading the firmware directory.
Consequently it preserves:

- The actual admitted N32 module manifest and complete 39-leaf bundle.
- The same-N root plan, four generated headers and real init/probe identity gates.
- Kernel/config/builtin, extraction and native VIDEOCC prerequisites.
- The hard INITRD_SHA gate and whole baseline newc reconstruction.
- Every old skeleton tuple, original module/init mode and all 32 module payloads.
- The original full-DT and TSENS checks, rather than an independently invented DT subset.

The bridge does not label N32 as MSM28 or append firmware to the public module
bundle/manifest. It verifies the original module directory again when the build
scope exits.

## Separate outputs and full reconstruction

The selected output root contains exactly:

| Relative path | Role |
|---|---|
| baseline/ | Original consumer outputs, including its unchanged build.json |
| firmware-initramfs.cpio.gz | Independent deterministic extension |
| firmware-build.json | Bound declaration used by the new input checker |

All existing consumer outputs are retained. Firmware files/directories are
appended through the already reviewed firmware primitives, inside their actual
fixed-input context. No new newc parser, manifest interpreter or firmware reader
is added. Occupied destination/descendant, alias and ancestor-type rejection
remain the standalone module's policy.

The extension checker reconstructs every byte from the verified baseline plus
the selected input bytes, then compares the entire uncompressed archive. It also
requires the compressed file to equal gzip.compress(expected, mtime=0).
Baseline module/init/unknown nonmodule entries cannot disappear or change through
a subset check.

New extension files are created exclusively. An existing file is never
overwritten or adopted. A failure can leave a partial new output for inspection,
but cannot repair or rewrite the baseline or issue a successful public return.

The public checker requires an independently supplied bytes/SHA-256 identity for
firmware-build.json, normally the identity returned by the successful build call.
It does not accept a self-asserted sidecar merely because its own JSON looks
consistent. JSON rejects duplicate keys and non-finite values; comparisons retain
the boolean/integer distinction.

The returned artifact mapping contains the original baseline Image, init,
consumer.dtb and round17-baseline.dtb and the independent extended initramfs.
It is an input description only. No new descriptor is opened for guest use,
and none is transferred to an executable.

## Final checks and truthful completion

The on path holds the existing fixed firmware-input context across output
construction/checking. Before scope exit it reobserves the exact directory,
eleven byte identities/inodes and fixed public source records. It also rechecks
all baseline outputs and all newly written outputs. The launch-input API repeats
these checks with fresh observations and the same original baseline.

The disk sidecar is deliberately a pre-completion declaration. Its nested
firmware_input_declaration has a distinct
tb371fc-native-venus-firmware-build-inputs-v1 schema.
final_named_inputs_reverified and enclosing_final_checks_completed remain false
in that file, even when a later public call succeeds. They mean that the sidecar
itself does not attest the enclosing final checks; they are not a firmware error.

Only after the public call has exited all input/source/output retention contexts
does its return object set launch_input_validation_completed,
final_named_inputs_reverified, final_sources_reverified and
final_outputs_reverified true. A late failure returns no such object. In
particular, a final input/source failure cannot leave a persisted claim that this
final check completed.

An earlier exception remains primary. Independent final failures add finite
notes; an otherwise successful operation fails when its final recheck fails.
Initial/final named observations are not continuous FD retention, an atomic
filesystem snapshot or a deadline for individual filesystem calls.

The existing 128 MiB per-file/archive bound remains. New output accounting is
bounded to 256 entries, directory depth 8 and 512 MiB aggregate bytes, enough to
represent repeated baseline Image/bundle/archive outputs without an unbounded
walk. The sidecar has a hard 128 KiB serialized limit. These are explicit bridge
host budgets, not hardware limits. The entire inventory includes build logs and
copied overlays; an added, missing or replaced output is detected.

## Runtime boundary

The old baseline record correctly retains external_firmware_input_added=false.
The new declaration describes a different archive. The unchanged old runtime
checker still rejects that extended archive through its full-archive equality.

Both APIs keep old_run_accepts_extended_archive, guest_started,
native_runtime_wired, firmware_executed, metadata_authenticated, pas9_qualified,
hfi_initialization_qualified, native_probe_qualified, icc_sync_qualified,
live_seq0_associated and physical_hardware_tested false. Transporting the input
bytes cannot supply a firmware-load, PAS authentication or Venus probe result.

Future integration must separately propagate the new selected archive and source
identities through launch, all existing child checks, normal post-exit capture
and final retention. It must preserve the seven-descriptor boundary, full DT,
184 checks, strict CPU–L3 result, limits and original-error precedence. This
source slice neither implements that runtime change nor uses a synthetic archive
to claim it happened.

## Authored tests and remaining evidence

Eight independent methods in test_native_venus_firmware_build.py use the real
consumer build/control flow, N32 admission, four-header generator, original
whole-archive checker and named retention. The compiler and DT source/parser
operations use the existing explicit authored boundaries; inert ELF bytes are
never executed. No previous test class is inherited/re-run as extra coverage.

The public default-off test compares all five actual build artifacts against a
direct call of the original build. Public on performs a real baseline build and
rejects the synthetic firmware under the unchanged fixed production identity
table. N30, full-DT rejection, selector and resolved-path overlap cases fail
before any firmware read.

Positive continuation tests explicitly enter the existing private synthetic
input primitive. They exercise the same bridge publish/check code with visibly
authored bytes, without modifying the public fixed policy or a production
validator. They check whole-archive preservation, independent receipt binding,
typed/duplicate JSON rejection, bounded output inventory, and byte/inode/source
changes. Late failures leave the disk declaration's completion claims false.
The original runtime checker is also tested rejecting the extended archive.
An earlier rejection plus independent final failures retains the original error.

These private tests are algorithm/wiring evidence only, not admission of the
recorded eleven production files. A successful public on build and a successful
public on launch-input check require authorized actual inputs; neither is claimed
here. No new guest, SCM/PAS/HFI or device experiment is part of these tests.

The workflow preserves its complete prior content and appends a fixed source
identity check plus normal and -O test invocations. At authoring time these
methods have not executed. Normal CI and any later input acquisition remain
separate actions owned by the integrating reviewer.
