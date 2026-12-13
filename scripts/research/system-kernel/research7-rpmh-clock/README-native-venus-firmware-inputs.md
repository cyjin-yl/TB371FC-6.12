# Independent Venus firmware input and archive contract

This source slice adds optional fixed-identity input admission and deterministic
newc construction for the admitted N32 module cohort. It does not enable firmware
in the existing consumer, wrapper, guest, board, SCM, PAS or HFI path. The public
API defaults to off. No private firmware copy is claimed to be available, and no
firmware bytes were acquired to author this change.

The original C, consumer helper, public module bundle, all existing test methods
and all existing build/run/strict verdict paths remain unchanged. New source and
tests are in `native_venus_firmware_inputs.py` and
`test_native_venus_firmware_inputs.py`; the existing source workflow receives two
explicit normal/optimized test invocations.

## Fixed public source basis

All four dependencies belong to
[Linux 52ace76cf705c8ecf2e24ef39c5a77c2ec8c56a1](https://github.com/cyjin-yl/TB371FC-6.12/tree/52ace76cf705c8ecf2e24ef39c5a77c2ec8c56a1).
They are read through the existing consumer's bounded named-file capture and
rechecked at the end of an enabled operation.

| Public source | Bytes | SHA-256 |
|---|---:|---|
| `docs/research/2026-11-23/evidence/stock-firmware-bundle.json` | 97084 | `94661a62898cd1cc7ef75bf90d713371b0bc5bb7372215c13dc7d5d34ce27c2b` |
| `docs/research/2026-11-23/evidence/stock-firmware-staging.json` | 222527 | `844149c7127d24be684da5e8789755badb210fbef142e1bb5ba001894f1bdb14` |
| `mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts` | 9437 | `0fb3e767e6a2abd078d4cbc671c0a32a41f6e145d139c297ecbc0ad9962ee7dc` |
| `scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py` | 562249 | `096c59e920603ceba033b91f3313fd10df10e149e15632ad66c425528b94dd96` |

The bundle record's `off_device_receipt.source_manifest.files` identifies thirteen
captured Venus files. Its `off_device_receipt.mdt_layouts` entry for
`vendor/firmware_mnt/image/venus.mdt` describes twenty program headers and the ten
required split-file indices 2–10 and 19. The metadata itself is the eleventh input.
`venus.b00` and `venus.b01` are captured inputs that this loader set does not
request; this component rejects them as extra input files. It does not manufacture
b11–b18. The metadata lists 12, 14, 16 and 18 as loadable zero-file-size segments;
that is not a claim that all eight omitted indices carry zero-filled memory.

Both staging variants, `canonical-elf` and `canonical-mdt`, contain the same eleven
Venus byte identities. They record the earlier destination `qcom/vpu-1.0`.
The current project DTS at lines 422–425 instead requests
`qcom/sm8250/lenovo/tb371fc/venus.mbn`. This component uses that current destination;
it does not reuse the old destination or run a staging/squashing tool.

The source mapping is a byte-preserving rename of `venus.mdt` to `venus.mbn`.
Every split basename is unchanged. No ELF/MDT interpretation or authentication is
performed. The old public metadata, rather than newly read firmware, is the
basis for this fixed selection.

## Eleven-file input set

The supplied directory contains exactly these eleven basenames, with no
subdirectories, extra files or aliases. Destination basenames below are placed
under `lib/firmware/qcom/sm8250/lenovo/tb371fc/`.

| Source basename | Destination basename | Bytes | SHA-256 |
|---|---|---:|---|
| `venus.mdt` | `venus.mbn` | 8220 | `67f1f37279b7be7c336b9b813cbd936ff00d2ffab210cd8e1aab1531bb748155` |
| `venus.b02` | `venus.b02` | 300 | `da84bbff77270766a2f6d61bc6b42902fb59a942b950117a5b5c106ccbacbb49` |
| `venus.b03` | `venus.b03` | 20 | `5c810efcddb8df1e523c99097d5609a278f722e56b7ce575e5ba1f04726e22f4` |
| `venus.b04` | `venus.b04` | 20 | `03350ef9fd20590d448d92ea0c53456f2b8a797e0e910426b8c0d75df46ab218` |
| `venus.b05` | `venus.b05` | 20 | `7a1b9d5dff73c70276f9b18b6440f9a8d674b446ece36dc3f44dead3da04e5a8` |
| `venus.b06` | `venus.b06` | 20 | `c047e67c4b16a8630345deae029a22c3b245c35df5485e7e172b23a2380a6bd9` |
| `venus.b07` | `venus.b07` | 24 | `1881c2584c0e18865c5f1575905251e46795a98a1cbacb78a5ad4b8448cdfbbc` |
| `venus.b08` | `venus.b08` | 16 | `17b5bbea81099abafc9cf970586f97ee4d198e01dd80a7d63ef129f6407cc808` |
| `venus.b09` | `venus.b09` | 887728 | `d049c579fe219e1bbed41f34be7ef1b4635bac952d4af29e380c2cbb9d2e4f77` |
| `venus.b10` | `venus.b10` | 41488 | `10a6fec4d1c7c7d61ae71358e5986151d3348d174fe9ab9c36627df0762abe8e` |
| `venus.b19` | `venus.b19` | 32 | `43b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424` |

The total is **937888 bytes**. The production API accepts no alternative manifest,
identity table, command-line option or environment-based identity selection.
The historical records do not establish Unix permissions. Archive modes below
are a new explicit packaging policy, not measured stock modes.

## Public API and default-off behavior

The module has no CLI and is not imported by the existing production pipeline.
Its three public functions are:

```python
native_venus_firmware_contract()

build_native_venus_firmware_archive(
    original, init, modules, probe, record, plan, manifest_sha,
    *, firmware_directory=None
)  # returns (newc_bytes, receipt_or_None)

check_native_venus_firmware_archive(
    actual, original, init, modules, probe, record, plan, manifest_sha,
    *, firmware_directory=None, receipt=None
)  # returns the reobserved receipt, or None when off
```

The first seven builder arguments have the same meaning as the existing
`replace_native_venus_payloads` arguments. When `firmware_directory is None`,
the new builder returns that actual existing packer's bytes and `None`. It performs
no new source-document or firmware-directory read. The checker compares those
same original bytes; an unselected firmware receipt is rejected. `False`, strings
and other implicit selectors are not accepted as directories.

Enabled operations require an explicit `Path` and the admitted Venus module
profile with exactly 32 selected modules. The original consumer still checks the
real plan, every selected module identity, both ELF structures, original
module/init modes and complete N-module selection. This component does not
relabel N32 as MSM28 or add firmware to the 39-leaf public module bundle or
its manifest.

The caller supplies the uncompressed skeleton. This API does not fetch or
independently authenticate the historical skeleton archive, complete public
bundle, DTB, kernel or current caller. Future integration must preserve the
existing `INITRD_SHA` check, public-bundle admission, full-DT and source gates.
The four public dependency captures are not complete call-chain source or DTB
authentication. Future integration must add this new module and actual caller
identity to the existing fixed source inventory; the contract's declaration
commit cannot replace that work. There is no self-hash override API.

## Bounded input reads and retention

The directory is walked from `/` using a no-follow directory descriptor for every
path component. Parent traversal is rejected. Its lexical path is bounded to
4096 bytes and at most 64 non-root components; no symlink resolution or discovery
outside that explicit path is performed.

Each complete directory iteration must yield exactly the eleven fixed names.
Missing and extra entries fail. Each name must be a regular file with exactly
one link. Directory, symlink, FIFO and hard-link inputs fail; distinct names must
not share an inode. Each read is bounded by expected size plus one byte and
verifies exact size and SHA-256. Named and opened identity are compared before
and after the descriptor read. Inventory and directory stat are checked again
after all eleven reads.

After construction or checking, the operation independently reopens the named
directory, repeats the complete inventory and eleven-file checks, and requires
the original bytes and stat fields to match. The directory path is represented
only by byte count and SHA-256. Changes to bytes, inode, mode, link count, size,
timestamps or root directory cannot replace the earlier observation. The four
public source dependencies receive independent final named checks.

These are initial and final observations, not continuous retention of eleven
descriptors or proof against every change-and-restore interval. No descriptor is
exported or added to a guest launch. No deadline is claimed for individual
filesystem calls.

Final checks also run after a body failure. An earlier exception is preserved;
a final-retention failure is attached as a finite note. A late failure after an
otherwise successful body raises instead of releasing an archive or receipt.

## Deterministic archive and collision policy

Enabled construction calls the unchanged consumer packer for the entire same-N
base archive, then reuses `parse_newc` and `append_native_payload_entries`.
It does not add another newc parser or module-manifest interpreter.

The six ancestor paths from `lib` through the Lenovo directory may already exist
only as empty directory entries; their original fields remain unchanged.
Missing ancestors are added parent-first with mode `040755`. The eleven leaves
are added in fixed table order with mode `100644`. New inode values, uid/gid,
link count, mtime and padding use the existing append helper's deterministic
policy. Source permissions are not copied into these new modes.

The enabled path rejects:

- Any existing selected destination, even when its bytes are identical.
- Any descendant below one of those future regular-file destinations.
- A noncanonical equivalent name, such as leading `./` or repeated slash, for a
  destination or required ancestor.
- A regular file, symlink or nonempty directory record in an ancestor position.

No old entry is silently overwritten or reused as an admitted leaf. Other old
firmware paths, including the older `qcom/vpu-1.0` location, remain unchanged
tuples in original order; they are not newly admitted inputs. This does not claim
which collision cases exist in the actual historical skeleton.

The checker rebuilds the full expected newc from the same skeleton and current
fixed-identity inputs, then compares complete bytes. Module, init, mode,
firmware, omitted-entry and extra-entry changes fail this equality. The existing
128 MiB consumer archive bound is preserved for enabled construction, and the
independent finite receipt has a 128 KiB limit.

## Report and existing runtime boundary

A returned enabled receipt describes input byte verification, deterministic
construction and final named retention. It binds the input captures, four source
captures, module manifest and plan identities, and base/resulting archive
identities. It contains neither firmware contents nor the input directory's
plaintext path.

Current runtime wiring, guest start, firmware execution, firmware-format
revalidation, metadata authentication, PAS9, HFI, native probe, ICC synchronization,
seq0 association and physical hardware testing all remain false.
An archive containing firmware is not evidence of a successful firmware request,
remote boot or driver probe.

The existing runtime's `external_firmware_input_added=false` declaration is
unchanged. Its complete-archive checker will reject the extended archive.
A future mode needs separately reviewed selection, build/check/run/finally
propagation and source-pin updates. This component does not bypass that boundary
or alter full-DT, 184 checks, strict CPU–L3, timeout, descriptor or model policy.

## Authored validation and untested scope

Ten new host methods use the real existing consumer admission, plan, ELF-shape
and packing functions with an explicitly synthetic N32 module fixture and newly
constructed synthetic skeleton. The default-off comparison therefore exercises
the real packer and exact bytes without opening a historical archive or firmware.

Private generic primitives receive conspicuously synthetic bytes/identities to
test complete scans, named retention, deterministic append and whole-archive
reconstruction. These are not a public identity selector. The public fixed API
separately rejects short synthetic files and zero-filled files having the recorded
sizes; no fixed identity is substituted to obtain a false stock admission.

Cases cover missing/extra names, types/links, parent symlinks, bytes/inode/mode/root
changes, exact destinations and descendants, equivalent path spellings, ancestor
types, old firmware preservation, whole-archive changes, public-source changes
and preservation of an earlier error. Source mutations use owned copies.
No old production predicate or test method is replaced.

Normal and `-O` invocations are appended to the existing workflow, whose
`*native*venus*` filters already match these files. Tests use unittest methods,
not Python assertions removed by optimization.

At authoring time the tests have not run. No real eleven-file admission,
firmware-enabled public archive, guest or hardware result is claimed. Acquiring
an authorized copy and later integration remain separate work; this component
neither locates nor downloads firmware.
