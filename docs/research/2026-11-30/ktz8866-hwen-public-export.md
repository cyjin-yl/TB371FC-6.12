# Four-public-file HWEN export preparation

## Scope and current result

The standalone script
**scripts/research/system-kernel/research7-rpmh-clock/export_native_hwen_media.py**
is developed in the Linux Docker and is intended to execute on CT102 only after
the dedicated candidate, runtime DT and media have completed qualification.

This change prepares export; it has not exported or hashed any real media file.
Its 16 tests use tiny temporary files and actual local child processes. They
do not issue Docker commands, start a system VM or read a signing key.

| Reviewed input | SHA256 |
| --- | --- |
| Export script, 26562 bytes | 2acb93a7bcfadbf65378528323d54ff88ba3773e0f2dd0f9f73a984ac7fdfa29 |
| Tests, 14824 bytes | 5f5983f515ff7a75edc8fa0eb683c2b2b623fa6135d286bc55a316f04b2a5316 |
| Dedicated candidate recipe | 66db3cca4bd8b48f3bf9698e1b19007827b43bb9c1035c837985dd1312d2ae15 |
| Runtime DT recipe | 0e5f3d209c2429460d67ae79ab8d30a598a2430fa72a321ca6a93274b9fb0c98 |
| Dedicated media recipe | 031ff940b6f39d545cd0b6b0ae204cae2bfd61774fe928c96c4612685919ef8e |
| Shared qualification support | 9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e |

The existing R5 transfer helper was inspected first. Its contract transfers
106 files through a historical tar pipeline, so it is not used to admit this
new four-file set. Existing native03/native06 inputs used read-only binds rather
than a full-copy exporter. This script has no general directory-copy mode.

## Exact payloads and paths

The producer is Docker **tb371fc-build-ssd-20261123**. Its fixed four paths are:

| Artifact | Linux Docker source | New filename |
| --- | --- | --- |
| Image | /build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/artifacts/Image | Image |
| Initramfs | /build-hwen-91bf/native-display-hwen-media-91bf-01/initramfs-native-display.img | initramfs-native-display-hwen.img |
| Rootfs | /build-hwen-91bf/native-display-hwen-media-91bf-01/fedora45-native-display.ext4 | fedora45-native-display-hwen.ext4 |
| Runtime DTB | /build-hwen-91bf/native-display-hwen-dt-91bf-01/board-model-geni-console-rpmh-cx-hwen-v1.dtb | board-model-geni-console-rpmh-cx-hwen-v1.dtb |

The fixed CT destination is:

**/tank/docker/doescontainer/docker/volumes/qemu-tb371fc-build/_data/continue-91bf/hwen-media-inputs-01**

The consumer is Docker **qemu-tb371fc-dev**, where the directory must be:

**/work/continue-91bf/hwen-media-inputs-01**

A read-only Docker inspect during preparation confirmed the producer's /work
bind comes from /tank/hot/tb371fc-build-20261123 and does not cover /build-hwen-91bf.
It also confirmed the consumer's /work is the named qemu-tb371fc-build volume,
whose Source is the CT path above. The inspected container IDs began c1b39497
and 1e265327 respectively. These observations are not a future execution seal:
the exporter inspects both containers again, locks their immutable IDs, running
state, PIDs, StartedAt strings and actual mount records, then checks the same
records at completion. A more specific mount shadowing the consumer destination
or any mount overriding a producer payload path is rejected.

The producer's Docker root storage is not treated as the old HOT bind mount.
The host opens a fresh destination only after the actual volume mapping is
verified. Existing destinations, including failed attempts and symlink aliases,
are refused. The pre-existing parent must be canonical. The destination is
mode0700; new payloads and receipts are exclusively created mode0600.

## Qualification and three explicit receipt hashes

The command requires explicit lowercase SHA256 arguments for all three
completed receipts and for the export script itself. No latest-file selection,
filename-only admission or widened historical allowlist is used.

The producer worker loads only the pinned dedicated candidate, runtime DT and
media qualification code. It checks the full candidate contract again and the
actual runtime DT contract; the media must be complete/passed and satisfy its
13-phase exit/reap and artifact binding rules. The media's kernel/DT binding
must equal one derived from the exact supplied build and DT receipts. The four
paths must equal the fixed paths above, and their current identity and stat must
match the completed media receipt.

The only additional files copied into the destination are the original UTF-8
bytes of these small receipts:

- kernel-build.json, from the completed new candidate build-result.json.
- runtime-dt.json, from the completed dedicated dt-result.json.
- media-result.json, from the completed new media generation.

Each receipt is bounded to 512KiB and independently hash-checked. It is copied
as original bytes, including formatting and integer text. Python parses and
records all nanosecond timestamps as integers; JavaScript numeric round-trips
are not used. A fourth small file, export-result.json, records this export's
actual phases and outcomes. Successful output therefore contains precisely
four payloads plus these four JSON receipts. No out tree, source tree, module
directory, private key or unrelated file is exported.

## Exact data verification order

The producer first validates each ordinary, canonical, root-owned, single-link
file and computes its full hash while comparing file descriptor and path stat
before and after reading. The stat includes device, inode, complete mode, uid,
gid, link count, size, mtime_ns and ctime_ns.

Each source file is then streamed independently through Docker exec's binary
stdout into an already exclusively opened CT destination. The producer computes
the hash again while copying and checks its original stat, size and hash. It
does not serialize a whole directory or reinterpret the initramfs archive.
Partial, oversized and short output fail and remain as incomplete artifacts.

The consumer Docker subsequently opens the four files through its own /work
namespace, hashes them in full, checks their metadata against the CT-created
inodes, verifies the three copied receipts, and rejects any unexpected filename.
This proves the real consumer path resolves to the copied bytes.

Finally, the producer compares the four payload stat records to their original
records and rechecks the small receipt bytes and stat. **The last payload pass
is stat-only.** The two producer full hashes occurred during source admission
and copying; the consumer supplied another independent full hash. The final
step is not described as another 4GiB source rehash.

## Ownership, bounds and incomplete attempts

The host uses nine required phases: inspect-before, source-admit, four individual
source-copy operations, consumer-verify, source-final, and inspect-after. Each
phase records its actual host child PID, exit code and wait/reap result.

A read-only worker first reports its PID and starttime while it waits for a GO
handshake. The host publishes ownership before sending GO. Consequently an
ENOSPC at the first post-Popen checkpoint cannot authorize a payload read.
After GO, a held stdin lease is checked while hashing or streaming; a closed
lease aborts work. Workers have a 30-second handshake bound and a 1800-second
operation alarm. Host phases and total export have their own limits.

On failure the host closes the lease, requests cleanup only for the observed
PID/starttime and matching owned process group/session, and actually waits for
its Docker client child. Cleanup errors are retained rather than converted to
success. For success the host requires the worker's matching DONE record as well
as Docker exit0 and actual child reap. Exit0 without DONE is rejected.

The host enforces six GiB initial free space and a one-GiB running floor. It caps
small command output, bounds each payload by its exact expected byte count,
retains partial files and never reopens them for overwrite. Complete/passed
remain false unless all nine phases, all payload identities, all final source
stats and the unchanged container/mount identities agree.

## Focused tests actually run

The command was python3 -B -O with test_export_native_hwen_media.py. The outer
child exited zero, was reaped, and the two source identities matched before
and after. All 16 tests passed without skips.

The cases cover wrong volume/source mount/shadow mappings, aliases and reused
destinations, bad explicit pins and forbidden payload keys, ordinary-file and
hash/stat checks, raw receipt bytes including 19-digit nanosecond values, and
the exact completed-phase contract. Actual local processes cover the GO
handshake, a mid-copy nonzero exit with retained bytes, refusal to overwrite
those bytes, short/oversized output, post-spawn checkpoint ENOSPC without GO,
lease EOF through the real worker check, timeout/reap, and exit0 without DONE.

| Evidence under /work/continue-91bf-linux/ktz-hwen-export-tests01 | Bytes | SHA256 |
| --- | --- | --- |
| result.json | 1400 | c85a7f1d84870a9f33b84983c7b816c5378fddc19025bfd39b38729b1cf5726b |
| tests.log | 2105 | 8048e7693b859decce2ef9c0fcb4934158e5603a9fae680eff4cedd48ffffbbf |

These fixtures do not establish actual multi-container copy throughput, actual
Docker exec transport completion, an exported 4GiB identity or a native boot
result. Those remain execution evidence to collect only after the candidate and
media are complete and their exact hashes have been reviewed.

## Prepared CT invocation — not executed

The script remains developed in the Linux Docker. Its /work source file maps
to the following CT path through the actual inspected HOT bind. The command
runs from CT102, not from the Linux Docker and not directly from doesvm.

~~~sh
python3 -B \
  /tank/hot/tb371fc-build-20261123/continue-91bf-linux/ktz-sync-repo/scripts/research/system-kernel/research7-rpmh-clock/export_native_hwen_media.py \
  --build-result-sha256 NEW_COMPLETED_BUILD_RECEIPT_SHA256 \
  --media-result-sha256 NEW_COMPLETED_MEDIA_RECEIPT_SHA256 \
  --dt-result-sha256 0769c7b594bcbd67a4223cf9b61030f27d00d1797ca5d0f379207d08d4f8c1db \
  --recipe-sha256 2acb93a7bcfadbf65378528323d54ff88ba3773e0f2dd0f9f73a984ac7fdfa29
~~~

No live export is part of this source/test delivery. A later native attempt must
bind the successful export receipt and its consumer-side four-file identities;
it does not inherit success from earlier native runs.
