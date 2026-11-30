# Dedicated native-display HWEN media construction

## Current status

The new media recipe is prepared and has passed 16 focused tests. It has not
constructed an initramfs or ext4 image, and it has not booted a VM. The full HWEN
kernel build is a separate launched operation. Its completed receipt and new
public certificate are prerequisites for media construction.

The exact runtime DT derivative has been constructed. Its recipe preserved the
1058 original runtime nodes, all old phandles and all unapproved property bytes.
It added only the shared logical HWEN gate and its pinctrl node, removed GPIO54
from the panel group, and supplied the same gate to both KTZ8866 nodes. GPIO54's
only direct GPIO owner and active pinctrl owner are that gate. The boot CPU,
reservation map and FDT version are unchanged.

| Input or evidence | SHA256 |
| --- | --- |
| New media recipe | 031ff940b6f39d545cd0b6b0ae204cae2bfd61774fe928c96c4612685919ef8e |
| New focused tests | 6004fc84bdb24c5aab5aa4c99cfebf14d2b29714972a2306dd17935d2387f816 |
| Dedicated candidate recipe | 66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15 |
| Shared child/identity support | 9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e |
| Runtime DT recipe | 0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98 |
| Actual DT result, 7181 bytes | 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db |
| Actual DTB, 127416 bytes | 80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476 |
| Unchanged source/clone algorithms | 53354a2ceb186308c4ae4596f90e6ab8a47e6d8621c2916ba57bc1ea6ec90efa |
| Unchanged independent source whitelist | 05ba45b3633167f7f02b760587123cb6550a472ab79801effe12cd48b59d0352 |
| Unchanged independent bootstrap result | 7e77943cf5593954552b0c694b1e6cb6197634bbe15c11d74aecc96aa8ad0bb5 |
| Sealed 4294967296-byte ext4 base | 2332b3c0702c3c66fe01a4b5feb2fe31db2a3825e137697ae043b119c31b5a21 |

Paths here refer to CT102 Docker **tb371fc-build-ssd-20261123** unless explicitly
stated otherwise. **/build-hwen-91bf is Docker overlay storage.** It is not the
old /work to /tank/hot/tb371fc-build-20261123 mapping.

## Separate admission contract

The new entry point is
**scripts/research/system-kernel/research7-rpmh-clock/build_native_display_hwen_media.py**.
Its schema is **tb371fc-native-display-hwen-media-v1**, and its input profile is
**r7-native-display-hwen-v1**.

The dedicated candidate's qualify_candidate() checks exact ancestry, the
three-file HWEN change, unchanged configuration and release, all required
successful phases, the complete 84-module cohort, public signatures and ABI,
the new public certificate in Image and the regulator import. The dedicated
DT recipe's qualify_runtime_dtb() checks its completed result and compares the
actual DT semantics again. This media revision additionally requires the exact
independently reviewed DT result and 127416-byte DTB above.

The historical rootfs constructor is not used to admit the new build. No old
allowlist or profile is expanded. The pinned existing media helper is imported
only for source reconstruction, archive-map, depmod, copy and ext4 readback
functions. Its build() and historical qualify_kernel() entry point are not
called. The candidate's diagnostic artifacts/board.dtb stays diagnostic; it is
not substituted for the runtime DT derived from retained e3e23375.

## Initramfs and module closure

The unchanged whitelist rebuilds ordinary files from independent Fedora files,
tracked sources, explicit literal text, the pinned policy and the independently
compiled bootstrap. No existing initramfs archive or opaque retained staging
tree is opened. Target ldconfig regenerates its cache and checks the expected
bytes. ARM userspace ldconfig and depmod run through the pinned qemu-aarch64
tool; that is target-tool execution, not a system VM boot.

The exact bootstrap sources and artifacts are independently checked. The old
kernel's signing key and module tree are not reused. All 84 qualified modules
go into the fresh root overlay; the reviewed 24-module subset goes into the
new initramfs. Fresh depmod runs regenerate indexes in both trees. Each release
tree must contain exactly its module set plus the 14 metadata names. Additional
files and symlinks are rejected. Signed modules and the three Kbuild metadata
inputs are rechecked against the new candidate after depmod.

Only the freshly packed archive is passed to the parser. Each path is checked
directly, without following a symlink to obtain an expected regular file. The
required archive has exactly 574 paths and 409 regular files, with exact types,
full modes, uid/gid, link targets, sizes and hashes. Module directories are
mode0755 and module/index payloads mode0600. Regular members cannot masquerade
as cpio hardlinks with empty stored payloads.

A 24-module inventory does not mean 24 modules have loaded. The candidate's 84
offline signature checks do not establish runtime signature enforcement.

## Sealed ext4 copy and SELinux metadata

The base remains the original sealed 2332b3c0 image, not the later 367d2fee
media02 output. The helper inspects it read-only, then creates a fresh ordinary
file in a private output directory with no-clobber copying. Before any
debugfs write, the complete new 4GiB copy must hash to the sealed base identity.
The source stat must be unchanged and the new inode distinct from the source.

The whole active-release namespace is checked before and after replacement.
The 113 existing file paths comprise 84 modules, 14 indexes, new kernel/public
build artifacts, the new initramfs and runtime metadata. Each replacement
inode receives the corresponding old canonical path's mode, uid, gid and raw
security.selinux value, including its terminating NUL. Readback must match both
the expected new payload and the original raw label. A filesystem check and
the actual tb371fc-r7-f45 label check follow. The final modified root hash does
not replace the required pre-write base hash.

Runtime metadata binds the new build receipt, new public certificate, new DT
receipt and actual new DTB. It preserves the path-to-64-hex-digest schema.
The old embedded generic DT hash is explicitly moved to the
historical_embedded_board_dtb_sha256 field. The external new DT has a separate
runtime_board_dtb_sha256 field. Old autofs-key and staging-acceptance claims are
removed. Historical other-release files stay outside the new active contract.

## Child ownership and failure handling

The new MediaRunner uses private file-backed input and separately bounded
stdout/stderr, including the larger fresh cpio output. Ownership begins as soon
as Popen succeeds: PID publication, checkpoints and deadline setup all belong
to the same cleanup region. On checkpoint failure, cancellation, timeout,
space floor or output overflow, it terminates the owned group, waits, kills
remaining group members, and actually reaps the direct child. Output limits
are also checked after a quickly exiting child.

The exact 13-phase sequence is:

1. Target ldconfig.
2. Root depmod.
3. Initramfs depmod.
4. Empty early cpio.
5. Main cpio.
6. Gzip of the new main archive.
7. Read-only source inode inspection.
8. Read-only source SELinux context extraction.
9. Copy and bind the fresh ext4.
10. Write only the owned new image.
11. Read back labels, payloads and the full active module namespace.
12. Read-only filesystem check.
13. Actual filesystem label check.

Every phase records its actual PID, exit/reap result, bounded output identities
and any error. Complete/passed become true only after all phases exited zero
and were reaped, the new kernel and DT qualified again, public input bytes and
integer nanosecond metadata stayed unchanged, and all four final media
identities were recorded. Failed attempts retain incomplete receipts and their
artifacts; their directories are not reused.

The original eight-GiB admission gate and five-GiB command floor remain. A
4GiB physically allocated copy can require more than nine GiB initially to
maintain that floor. The independently checked /build-hwen-91bf storage has
ample capacity; a future shortfall must fail rather than relax the checks.

## Focused test evidence

The test command was python3 -B -O followed by
**test_native_display_hwen_media.py**. It passed all 16 tests without skips.
Unittest assertions and production require() predicates remain effective with
Python optimization.

The tests reject wrong source/DT profiles, output roots and aliases, module
namespace/hash/mode substitutions, archive type/uid/link mismatches, incorrect
metadata reuse, failed or unreaped phases, wrong base/media bindings and
unsupported acceptance claims. Small real children verify binary file-backed
input/output, nonzero exit preservation, timeout cleanup and fast-exit output
overflow. A real child starts a grandchild before an injected post-spawn
checkpoint ENOSPC; the child is reaped and the descendant pipe reaches EOF.

Raw test evidence:

| File under /work/continue-91bf-linux/ktz-hwen-media-tests01 | Bytes | SHA256 |
| --- | --- | --- |
| result.json | 2905 | b2debef6c87c5383441546ec951a4053b223975309af3de3b7f0aba6be8c8710 |
| tests.log | 2215 | 25cc4ff277107a032a30a6f7281f829de78cd68b3b176b034dd145515613acd4 |

The outer child exited zero and was reaped; all seven recipe/helper/whitelist
identities matched before and after. No kernel, archive or filesystem image was
constructed by these tests. Actual media identities and native HWEN ordering
remain pending.

## Prepared invocation

The exact completed new build receipt SHA256 must replace the named value
below. This is a prepared command, not a claim that construction was run.

~~~sh
python3 -B \
  /work/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/build_native_display_hwen_media.py \
  --repo /work/continue-91bf-linux/ktz-sync-repo \
  --kernel-work /build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01 \
  --build-result-sha256 NEW_COMPLETED_BUILD_RECEIPT_SHA256 \
  --dt-work /build-hwen-91bf/native-display-hwen-dt-91bf-01 \
  --dt-result-sha256 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db \
  --work /build-hwen-91bf/native-display-hwen-media-91bf-01
~~~

The output must be a fresh canonical direct child of /work or
/build-hwen-91bf. The old /work inputs stay in place. Root must review the
completed candidate and exact media inputs before launching this operation.

## Four-file export plan — not executed

QEMU cannot consume Linux Docker overlay artifacts by assuming the old
/tank/hot mapping. After candidate and media qualification succeed, export only
the following public files, all sourced under /build-hwen-91bf:

| Artifact | Relative source | New QEMU input filename |
| --- | --- | --- |
| Image | r7-rpmh-clock-display-hwen-91bf-01/artifacts/Image | Image |
| New initramfs | native-display-hwen-media-91bf-01/initramfs-native-display.img | initramfs-native-display-hwen.img |
| New rootfs | native-display-hwen-media-91bf-01/fedora45-native-display.ext4 | fedora45-native-display-hwen.ext4 |
| Runtime DTB | native-display-hwen-dt-91bf-01/board-model-geni-console-rpmh-cx-hwen-v1.dtb | board-model-geni-console-rpmh-cx-hwen-v1.dtb |

The proposed CT destination is
**/tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data/continue-91bf/hwen-media-inputs-01**.
Its actual mount into QEMU Docker must be checked before choosing container-side
paths. Path spelling is not evidence of a mount.

The export must bind the completed candidate, runtime DT and media receipts;
verify each ordinary source file against its recorded size and complete hash;
and preserve source stat values as Python integers. Copies must use a fresh
private destination and must not overwrite or hardlink any existing file.
Afterward, check each destination's type, full size and hash from the QEMU
consumer namespace and verify source stat/hash again. Record actual copy child
exit/reap results. A partial export remains incomplete and cannot be a native
input set.

Only small receipts accompany the four files: compact identities and
source/destination stat evidence, the completed media result, pinned candidate
and DT receipt identities, and actual export outcomes. The 17MB source inventory
need not be exported or printed. No out tree, private key, source tree, whole
work directory, old initramfs or unrelated media is exported. A later native
run binds its own exact inputs and inherits no prior native acceptance.
