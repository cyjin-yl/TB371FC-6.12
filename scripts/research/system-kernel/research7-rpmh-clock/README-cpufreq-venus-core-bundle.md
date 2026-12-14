# Venus-core public bundle input audit

This is an explicit input-only extension for
`usb-qce-hash-bwmon-msm-venus-core-v1`.
It accepts an externally pinned public manifest and validates its retained
payload bytes and bounded producer declarations. It does not generate a guest
loading header, build an initramfs, run QEMU, load a module, or qualify a Venus
probe, firmware/PAS/HFI operation or video session.

## Explicit entry and isolation

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py \
  check-venus-core-bundle \
  --l3-icc-memory-snapshot-inputs \
  --icc-kernel-bundle "$BUNDLE_DIR" \
  --icc-bundle-sha256 "$MANIFEST_SHA256"
```

The caller supplies the manifest SHA from independently authenticated producer
artifact evidence. The manifest and the identity declarations inside it are one
source, not two independent attestations. This command does not download an
artifact, query CI, infer a source run or install tools.

The Python entry is `read_cpufreq_bundle(..., venus_core_inputs=True, l3_icc_memory_snapshot_inputs=True)`.
The new selector defaults to `False` and requires a real boolean.
USB21, hash22, BWMON23, MSM28 and the legacy fifteen-module selector remain
separate. Their existing accepted inputs and receipts retain their behavior.
They reject the Venus receipt and do not infer opt-in from a profile string.
The old printk diagnostic selector cannot be combined with this mode.

The build, CPUFreq build and guest entry points reject the new selector before
their normal work. Existing USB/QCE/BWMON/MSM plans and C-header generators still
require their original profile and cohort contracts. A returned declaration
plan is not usable as one of those guest headers. No C, kernel configuration,
full DT, strict L3 oracle, old 184 checks, descriptor list, command line,
600-second guest timeout or 64 MiB observation limit is changed.

## Producer source contract

Two complete Venus producer source groups are accepted. The existing group is
the V2 memory-snapshot producer admitted at consumer
[352a1478c7d5c772cb9a1ffe4b738bbff9d8dd64](https://github.com/cyjin-yl/TB371FC-6.12/commit/352a1478c7d5c772cb9a1ffe4b738bbff9d8dd64).
The tracing group is the source contract at
[bae97294b99883a2ba4640ebe32867d4a421815d](https://github.com/cyjin-yl/TB371FC-6.12/commit/bae97294b99883a2ba4640ebe32867d4a421815d).
These are public manifest declarations; the consumer does not fetch producer
sources while inspecting a bundle.

| Source | Existing Venus bytes / SHA256 | Tracing Venus bytes / SHA256 |
| --- | --- | --- |
| scripts/research/build/icc_kernel_bundle.py | 146426 / ea896d251f78f63d15c5d0b9bec797e2d27ebb03cd1fe419bfb5bc58263d091f | 166391 / 0efa8ea573d8576a30d5149a5a6f858ef25df5081d7ac28f6dde23ac627ff2f7 |
| scripts/research/build/icc_kernel_bundle.json | 40118 / cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499 | 56517 / c269ebf12d4ff4a28258212770270e1124a0f109bad655bcbef76b730716181a |
| mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch | 7937 / 2a1610734b905e5392bbc272d0490c87fb8f632869b708a41bad8e52eab09707 | 7937 / 2a1610734b905e5392bbc272d0490c87fb8f632869b708a41bad8e52eab09707 |

All three modes are `0644`. Selection compares the entire three-entry tuple;
a per-file mixture is rejected. The historical V1 helper
`146426/aa89476e...` is not a third accepted group. The separate MSM28 memory
contract retains its original `118640/65daa9da...` producer,
`40118/cd148659...` recipe and `7754/a5e309a7...` operation-44 patch.

The existing Venus receipt's three fixed kernel-source declarations are crosslinked to
`config_dependency_sources.fixed_sources`:

| Source at fixed upstream 85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e | Bytes | SHA256 |
| --- | ---: | --- |
| drivers/media/platform/qcom/venus/Kconfig | 518 | 5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b |
| drivers/media/platform/qcom/venus/Makefile | 511 | 819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66 |
| drivers/media/platform/qcom/venus/core.c | 25461 | cf0dfba57615501ffd43e51367a6bc203402263b370fbc0ef9411b9701c69699 |

These remain producer declarations in the public manifest. The consumer does
not reread private baseline configuration, assembled kernel source, complete
operation receipts, installed-tree modules.dep, or the modinfo executable.
The existing source_commit/release, clean producer identity, fixed memory
preflight declarations and generated-certificate relationships remain required.

There is no default artifact, firmware input or result pin in this implementation.
A qualified producer artifact must supply the actual manifest, Image, config and
module identities. The tracing source policy requires N32; that requirement does
not establish any actual built payload identity or execution result.

## Dynamic inventory and graph checks

The new profile contains the original ordered MSM28 prefix plus only modules
reached from `kernel/drivers/media/platform/qcom/venus/venus-core.ko`.
N is derived from the authenticated selection: more than 28 and at most 64.
The public inventory is exactly N modules plus the six existing common
payloads, giving N+7 regular leaves including bundle.json.

All new selection and receipt fields have exact inventories and typed counts.
Installed paths are canonical bounded relative kernel module paths. Filenames,
normalized module names and paths cannot collide. Each discovery row is bound
to its actual public module row and bytes identity, including the original
installed identity and its mode-preserving relationship to the public copy.

The two declared graphs must cover all selected nodes, reject unknown or
duplicate edges, and stay within 512 edges in total and depth 32. Their
Venus-root reachable sets must be equal; their direct edge lists may differ.
The union must be acyclic for every selected node and must reproduce the
producer's declared dependency-first order. It may include base-module
dependencies already present through the Venus closure; it cannot expand the
inventory beyond the original 28 plus that closure.

The consumer checks discovery metadata-field identities, 2N declared
name/depends commands, byte accounting, modules.dep identity crosslinks and
the final installed-retention declaration of N+1 files. These are checks of
authenticated declarations, not repeated commands or installed-tree reads.

QCE, BWMON and MSM subreceipts must all name the new outer profile and the same
ordered N modules. Their original internal configuration, built-in, baseline,
source and signed-module predicates are reused. The additional Venus receipt
requires unchanged explicit `CONFIG_VIDEO_QCOM_VENUS=m`,
absence of venus-core from modules.builtin, exact root-row and public
config/builtin identities, and false firmware/native scope fields.

## Public bytes, plan and report

The shared reader still checks the exact regular-file inventory, sizes, modes
and hashes; AArch64 Image/config IKCONFIG equality; one generated certificate
in Image; AArch64 ET_REL module ABI and vermagic; PKCS#7 trailer shape and
detached signature identity; and refusal of the historical fifteen module
binaries. The new mode does not replace these with manifest assertions.

The producer contract requires actual CMS and modinfo/depmod qualification. This
consumer does not repeat either operation. It checks the declared graph
consistency while `consumer_cryptographic_reverification` and
`consumer_dependency_graph_reverification` remain false.
The latter refers to tool-backed graph re-verification; the separate declared
graph consistency field records the bounded data check actually performed.

The output includes an all-selected declaration plan and module identities.
It contains no generated C loader header and does not execute that plan.
The source and final installed-retention declarations are labeled accordingly.
The selection's reported JSON identity is explicitly the reconstructed,
sorted, indented JSON representation, not a separately supplied file identity.
All module-load, firmware, PAS9, HFI, native-probe and physical/guest scope
fields remain false.

Before output, the same selected public files are reread with the existing
no-follow regular-file reader and exact leaf/mode/byte retention checks. Each
individual read checks stable fstat fields. The cross-open retention contract
is byte/mode/inventory equality; it does not attest an uninterrupted inode
lifetime. Same-byte replacement between opens is not silently described as
inode continuity.

The CLI emits one compact JSON object only after successful final retention,
with a fixed 128 KiB output ceiling for this new report. It fails
rather than truncate the report or turn an incomplete check into success.

## Independent tracing producer receipt

There is no new consumer or runtime selector. The caller still explicitly selects
Venus plus the existing memory-snapshot inputs and supplies the external manifest
SHA. The source tuple determines which declaration contract must be present:

- The existing group forbids both `trace_events_profile` and
  `l3_icc_trace_events_inputs`.
- The tracing group requires both keys and the build receipt
  `tb371fc-icc-trace-events-build-inputs-v1`. A source-only preflight receipt is
  insufficient for a public built bundle.
- Non-Venus entry points reject either tracing key. No marker alone selects a
  source cohort or a runtime mode.

The original memory and Venus receipts keep their exact fields. The new receipt
is a separate top-level manifest member. Its fixed profile is canonical sorted,
indented JSON plus LF, 15605 bytes with SHA256
`eb4fc280c1d047619e381a244377ab0d2a9c06176ac5e99579744a6a37905f60`.
The reviewed policy is embedded as data; the consumer does not import or execute
the producer, and there is no caller-supplied expected-policy override.

### Metadata before payload reads

The original manifest hash/JSON checks precede admission. The tracing validator
checks exact keys and types, profile and baseline identities, operations 43/44,
and all 34 dependency declarations against both the receipt and
`config_dependency_sources.fixed_sources`. BEFORE has explicit
`{present, value}` pairs: absence differs from explicit `n`, and integers
cannot stand in for booleans. Only the fixed bool/tristate context is allowed.
Active KUnit/sanitizer combinations remain outside this finite source policy.

The fixed conditions determine expected presence/value, requested changes and
the trace delta. In particular, `CONFIG_IWLWIFI=m/y` requires the explicit fourth
request disabling `CONFIG_IWLWIFI_DEVICE_TRACING`; otherwise the original three
requests apply. Reviewed context values are retained except for the existing
OSM_L3 request and the specified tracing closure. The projection of the
manifest's config delta onto the reviewed keys must match exactly. This checks
authenticated declarations; it neither executes Kconfig nor reads the private
baseline.

The tracing group requires the existing ordered MSM28 prefix plus
`videobuf2-common.ko`, `videobuf2-v4l2.ko`, `v4l2-mem2mem.ko` and
`venus-core.ko`. Additional ordering comes from the admitted selection, not the
profile's name list. Existing signature, installed-path, two-graph reachability
and union-order checks remain. The old source group retains its 29..64 bound.

### Actual public bytes

The reader opens the same declared public payloads once. Existing Image IKCONFIG
decompression must equal the already read config bytes exactly. Only after that
gate does the new validator use the existing config parser to compare every
reviewed symbol's value and presence. There is no second Image read or parallel
IKCONFIG parser.

The new summary member separates `producer_inputs` from consumer facts. Actual
config validation and the completed same-Image equality gate set the two consumer
re-verification booleans. Baseline bytes, requested config bytes and dependency
source bytes are not public payloads here; their consumer re-verification
booleans stay false. The producer's `configuration_closure_verified` remains a
declaration. Tracefs registration, event availability, function instrumentation
and physical/guest qualification remain false.

The independent receipt is checked as complete sorted, indented JSON plus LF
under 128 KiB. The existing CLI still bounds its actual final compact JSON under
128 KiB after retention. Neither check truncates data. Retention covers the
complete original N+7 public leaf set, including the manifest with this new
member; tracing adds no public payload leaf.

### Source identity updates and remaining integration

The consumer change updates its fixed caller identity in
`native_venus_firmware_inputs.py`, then the consumer/helper identities in
`native_venus_firmware_build.py`, then the bridge's independent test pin and the
workflow source gates. This is a one-way chain. The eleven firmware identities,
C, transport decoders, runtime flags, selected-archive policy, full-DT/184-check/
strict-L3 rules and limits are unchanged.

The outer QEMU runtime retains separate artifact and public config pins. This
source change does not update them or admit a guessed runtime artifact. A
successful producer build and independently authenticated manifest must establish
actual payload identities before a new outer cohort can select them.

## Host tests and evidence boundary

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_venus_core_bundle.py
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_venus_core_bundle.py
```

The ten existing methods retain their original bodies and use owned files and the real admission, file reader,
declared-plan construction, CLI and final retention. They include dynamic
fixture cohorts through the 64-node bound, differing direct edges with equal
root reachability, union-only cycles, graph/type/source/receipt mutations,
actual ABI/signature-envelope/config rejection, runtime-entry isolation, and
late byte/replacement/symlink/inventory failures.

The fixture CMS-shaped signatures and producer/tool/source claims are
explicitly authored. No positive validator is mocked into success. External
execution functions are observed only to prove that the input audit does not
call them. Neither these fixture declarations nor source review qualify an
actual kernel/module bundle. Tests are authored for normal and optimized
Python execution; execution results belong to the later normal source CI.

Five additional methods use a separate synthetic fixed-name N32 fixture. They
exercise both finite BEFORE contexts, all 34 source crosslinks, complete groups
and hybrid/orphan rejection before payload reads, strict types and absence,
independent Image/config mismatch, and the real CLI/retention/output-budget path.
Signatures remain authored format envelopes; graph/source/tool receipts are
declarations. No real tracing bundle, private baseline, requested config or guest
is read. Normal and `-O` use the existing workflow commands for this same file.
