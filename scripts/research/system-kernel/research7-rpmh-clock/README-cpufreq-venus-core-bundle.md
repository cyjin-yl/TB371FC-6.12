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

The reviewed producer implementation is
[eb71e890430bb34e6cc38617a5276dbd47c963c2](https://github.com/cyjin-yl/TB371FC-6.12/commit/eb71e890430bb34e6cc38617a5276dbd47c963c2).
Its helper is 146426 bytes with SHA256
`aa89476eec5363d8a407660199550e979f56e583e5273b12c6d24cf805704ed5`.
The recipe and operation-44 memory snapshot patch retain their existing exact
identities. Only this explicit Venus selector accepts that producer-helper
declaration; the older MSM28 memory input gate retains its original helper pin.

The new receipt's three fixed kernel-source declarations are crosslinked to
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

There is no default artifact, actual module count, firmware identity or result
pin in this implementation. A later successful producer artifact must supply
those facts. Authored fixture counts are not predictions of that artifact.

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

## Host tests and evidence boundary

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_venus_core_bundle.py
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_cpufreq_venus_core_bundle.py
```

The ten new methods use owned files and the real admission, file reader,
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
