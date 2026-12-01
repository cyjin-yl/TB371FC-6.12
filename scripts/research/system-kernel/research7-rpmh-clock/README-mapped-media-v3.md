# Fixed public input mapping for source02 / kernel02

The original runtime DT has been recovered byte for byte. The two recovered
payloads retain the existing identities:

| Payload | Bytes | SHA256 |
| --- | ---: | --- |
| Original runtime base DT | 126965 | e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1 |
| Shared-HWEN runtime DT | 127416 | 80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476 |
| Original DT receipt | 7181 | 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db |

The new mapping helper preserves all original payload pins and receipt bytes.
It makes the historical origin path and the present copied path separate,
explicit fields. The existing v1 and v2 consumers and source05/kernel02 controls
are unchanged.

## Why a new mapping contract is needed

The qualified C2 container has one writable SSD bind at
`/build-hwen-ssd-91bf` and a read-only root filesystem. The v2 consumer
still requires historical `/work` Fedora/root/bootstrap/policy paths.
Those paths are not mounted in C2. C1's old work bind is empty and its mountinfo
identifies the deleted source. Narrow checks of the old hot root, C1 upper and
lower layers, and the two known build volumes did not locate the missing
cf805 root, bootstrap or policy payloads.

The old Linux volume still contains the Fedora source tree, its exact receipt,
proot and host helper libraries. C1's separate retained HWEN output preserved
the runtime DT and both decompiled DTS files. An independent reconstruction in
the media development container used the already generated kernel02 DTC. Both
new DT outputs matched the original hashes above. This new recovery run does
not claim to be the historical DTC invocation.

## Fixed mapping

`map_native_display_inputs_v3.py plan` emits the complete 374-role mapping.
The proposed destination is exclusively
`/build-hwen-ssd-91bf/media-inputs03-1c9330`.

| Input group | Roles | Source of expected identity |
| --- | ---: | --- |
| Fedora source payloads | 354 | Unmodified reviewed initramfs whitelist |
| Fedora source receipt | 1 | Original receipt pin |
| cf805 layout JSON receipts | 5 | Original receipt pins |
| Sealed 4 GiB cf805 ext4 | 1 | Original 2332b3c0… pin |
| Bootstrap receipt, binaries and C sources | 5 | Original 7e77943c… receipt and source pins |
| SELinux policy | 1 | Original 250a1e13… pin |
| Base DT, HWEN DT and original DT receipt | 3 | Original e3e / 80e / 0769 pins |
| Explicit proot, QEMU, target ldconfig and libtalloc payloads | 4 | Fixed observed tool identities |

Every destination is an ordinary file in the new namespace. The profile does
not create compatibility links or change C2's mounts, root filesystem, tool
identities or source bindings.

The mapping receipt must bind the existing C2 container and image and the
actual kernel02 input binding
`42cbceaef1279271b61092153e05d877283a3a73897816429d0fa3614ff44987`.
For each payload, the qualifier checks the fixed origin path, exact destination,
original payload hash, unchanged source stat, independent copied inode, mode,
single link count and current bytes. The current destination must match all
nine recorded stat fields. Its stat must be captured in the final C2 namespace;
host UID/GID observations cannot be substituted for that stat.

A completed payload mapping is only one admission component. The helper
returns `tool_execution_qualified=false` and
`media_build_ready=false`. A complete host/target loader closure and an
explicit mapped media adapter still have to be reviewed before full Fedora
construction. The original C2 kernel qualifier must also run in that container.
No copied receipt can replace its live full-stat/tool/source checks.

## Historical receipts at mapped paths

Bootstrap artifact paths remain the historical
`/work/continue-91bf-linux/early-suppliers-display01/...` values.
The mapped bytes are checked against those original fields without editing the
receipt. The bootstrap recipe, policy, derived C source and waiter pins remain
mandatory.

The mapped runtime-DT check separately preserves the old base and output path
fields and the original recipe/support identities. It imports the pinned
original DT helper and reader, then repeats the full structural comparison on
the mapped base and HWEN bytes. It also checks both original completed command
records. It does not mutate the old helper's globals or pretend the relocated
files occupy the old paths.

The actual independent mapped-DT check succeeded using recovered e3e bytes,
retained 80e bytes and the unchanged 0769 receipt. Its record explicitly
excludes full media-map qualification, guest execution and kernel-container
modification.

## Bounded read-only availability probe

`probe-host` checks only the fixed known public candidates. It does not
scan whole volumes, read old initramfs archives, inspect private signing keys,
copy large images or alter the source containers.

A selected host PID must have the exact C2 ID in its cgroup before its root can
supply the QEMU file. The 8 MiB default budget applies to candidate payload
bytes. Each read is limited by the remaining budget and the observed file
size. Returned bytes are charged immediately, including reads that later fail
because the file changed. Input growth cannot make the probe read past its
budget. Metadata for the fixed recipe and whitelist is outside that payload
budget.

The report distinguishes unavailable, mismatched, exact-match and
present-but-unread inputs. Exhausting the budget never counts as a successful
hash. The reports are observations of the listed locations at their recorded
times; separately recovered later assets need explicit new candidates and the
same original pins.

## Evidence and verification

The public evidence directory is
`docs/research/2026-12-01/evidence/mapped-media-v3/`.
It contains the exact reconstruction result, actual mapped-DT check, raw
23-test log, full bounded availability report compressed without changing its
JSON bytes, and a public DT recovery archive. The archive manifest records
every member's size and SHA256. Original failed attempts and originals remain
in the independent SSD work directories.

The 23 regression tests include actual inode substitution by rename while
retaining both files, a growing input, a same-size input change, hardlinks,
compatibility links, wrong source/destination namespaces, altered pins and
foreign C2 bindings. They use small unsigned copy fixtures and make no kernel,
signature or boot claim.

Run the focused tests with:

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_mapped_native_display_inputs_v3.py -v
```

At the mapping-evidence boundary, kernel02 remains the separate actual build.
The remaining old root/bootstrap/policy requirements are not replaced with a
different generation. A minimal new-kernel diagnostic initramfs is a separate
scope and will require its own producer and actual guest records.

The retained bounded availability snapshot is run 02 from 2026-12-01T08:55:38.008107+00:00; its exact probe recipe is archived alongside it. The current helper subsequently adds only the known recovered HWEN DT and original DT receipt candidate paths. The current helper itself is the one used by the successful mapped-DT result and the 23-test regression log. No absent run is presented as evidence.
