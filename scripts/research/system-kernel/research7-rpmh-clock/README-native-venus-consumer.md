# Native Venus module and identity observations: unwired source slice

This slice supplies a bounded root plan, its C header, a default-off PID1
observer, an independent serial parser and retention checks. It does not connect
the Venus profile to build, run, QEMU or runtime finish. The existing
`check-venus-core-bundle` command remains input-only. Existing native plans and
build/run still reject that profile. The native runtime path remains unwired.
The ordinary source CI integration invokes these host tests after explicit
compiler installation; it does not launch a guest.

The production changes were authored against Linux repository commit
`b102e56fc46d967dd7c25b82e9d91f877d002723`.
The integration parent is `708172c4f2c50abd7b3f0f58a5e785e4e9f5e6da`,
the externally completed #134 feature merge, whose tree is the previously
validated `84c3b0ba459d810cf6895be00075d031d5cf152a`; its two reader files are retained.
The source was authored and reviewed without executing tests,
compiling a program, loading a module,
launching a guest, reading a device or opening a runtime artifact. The host
tests described below must still run in the normal source CI.

## Plan from the actual public declaration

`native_venus_root_plan(record, manifest_sha256)` first calls the existing
Venus admission and dual-graph validator. It retains the real module profile,
selected N, manifest identity and selection identity. It does not relabel
an N-module manifest as the old MSM28 profile.

The root set must be equal in the modinfo and modules.dep declarations.
Its execution order is the validated union-topological `load_order` filtered
to that common reachable set. Direct edges may differ between the two graphs;
their union must remain acyclic. The generated plan contains the union edges,
derived dependency bit masks and the same byte identities as the admitted
module rows. No historical count or fixed list is treated as a load receipt.

For the future runtime integration, the plan also describes three predecessor
segments: the original USB roots, the QCE/BWMON roots and the MSM root. Each
segment is filtered from the same validated order and removes already selected
paths. It stays within its existing module scope. There are at most 28
predecessor modules and 64 distinct slots across predecessors and the Venus
root. KTZ is not preloaded. The Venus root is last and cannot already be in a
predecessor segment.

`native_venus_root_header(record, plan, manifest_sha256)` reconstructs the
complete plan before emitting the two C row arrays. Changed row order,
identities, dependency masks, types, profile or scope flags are rejected even
if a caller recomputes the plan hash.

The previously reviewed public cohort had N=32 and a five-module Venus root
with shared `mdt_loader`. Those are cohort facts, not constants in this
validator. Its manifest identity was 134664 bytes /
`6db76e646f62c202f03bf708c8418413bdccef721bc33cb12092abb3fb1e7a5a`.
This slice does not read that artifact or claim to execute those five modules.
The tests use independently authored module bytes and declarations, including
different root sizes.

## Default-off C and real return values

The new macro is `CONSUMER_NATIVE_VENUS`, with default 0. Only 0 and 1 are
accepted. The explicit-on C branch requires CPUFreq, native MDSS and the
existing extraction primitives, plus the newly generated Venus header.
There is no new CLI selector or compiler macro injection in the helper.

The observation call is after the existing MDSS block and before the PDC and
CPUFreq observations. The final provider census stays at its original single
post-extraction location. There is no additional mount, firmware request,
bind/unbind write, PM write, DT edit, QEMU option, host FD or timeout change.

The explicit-on branch shares one small `native_attempt_module` helper with
the existing MDSS loader. Its operation is the same bounded pathname open,
`finit_module(fd, "", 0)` and close sequence. The default-off MDSS branch
retains the exact original body. New results start at the -125 not-attempted
sentinel. A failed open leaves load and close at -125; a returned load failure
still closes the opened FD. Readiness requires all three returned values to
be zero and all declared dependency bits to be ready. EEXIST is a failure,
not a substitute for a successful load.

Shared root rows use the original predecessor arrays. `action=reuse` means
that this row refers to an existing receipt, including a failed receipt. It
does not mean reuse succeeded. The compiled name, filename and SHA must match
the same plan row, and readiness still requires the actual open/load/close
triple and dependency bits. QBW and MDSS definitions also contain an actual
dependency-mask field which is compared with the new header. USB definitions
have no such field: their mask comes from the validated new header, the
original USB order and actual receipts. No independent old USB mask comparison
is claimed.

The parser also binds each predecessor to its earlier module record in the
same serial bytes, including name, filename, SHA and all three return values.
A missing, duplicate or mismatching predecessor record is rejected. It does
not import receipts from another serial or infer success from BSS zero values.

## What begin, end and sysfs observations mean

The namespace is `TB371FC_NATIVE_VENUS_V1`. A suite begin precedes all new
observation work. Each `module_begin` precedes even the pathname open.
`module_end` appears only after that module block returns.

A begin without end proves only that the module block started. It does not
prove that open succeeded, that finit_module was called, or that any specific
syscall blocked. The parser keeps all three values null until the complete
end record arrives. The field `returned` refers to this complete module-end
record, not to finit_module alone. With a complete record, action and the
three values describe the actual sequence and its not-attempted sentinels.
Neither a -125 sentinel nor a readlink errno is a Venus probe errno.

The C makes bounded, read-only observations before and after the root loop:

- A scan of `/sys/bus/platform/devices`, at most 4096 entries, associates
  devices with the exact OF identity
  `/sys/firmware/devicetree/base/soc@0/video-codec@aa00000`.
- Only a single matching device in a complete, error-free and successfully
  closed scan permits its OF and driver readlinks to be observed.
- The module initstate is read from `/sys/module/venus_core/initstate`.
- The owner readlink is independently read from the fixed
  `/sys/bus/platform/drivers/qcom-venus/module` path. It is not the owner of
  an arbitrary device driver found during the scan.

Open, read, close, entry/error/match counts, EOF, module initstate and each
readlink result remain distinct. Duplicate OF matches, an exhausted directory
budget, missing paths and close errors do not become a unique-device claim.
The first match may be recorded while the scan is incomplete, but the
device-specific OF and driver lookups remain unattempted. These observations
do not gate or certify a probe. A module can have initstate live while its
device driver link is absent; a link can be present in one sample and absent
in the other.

The observations at the two sampling points are not atomic and do not cover
the interval between them. They are independent of the final existing census,
which has its own phases, limits and relationship observations.

## Probe and dependency semantics

The source basis is fixed Linux
[`85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e`](https://github.com/gregkh/linux/tree/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e):

- [drivers/base/dd.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/base/dd.c):
  `really_probe` creates driver sysfs links before PM-domain activation and
  the driver callback. `driver_bound` follows successful probe; failure
  removes the links. `__driver_attach` does not return an individual
  device's failed probe as module-registration failure.
- [drivers/base/platform.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/base/platform.c):
  the platform callback performs clock defaults and PM-domain attachment
  before calling the Venus-specific callback.
- [drivers/base/core.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/base/core.c):
  AVAILABLE can arise through multiple device-link transitions. It does not
  identify a unique failure cause or errno.
- [drivers/media/platform/qcom/venus/core.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/core.c):
  `venus_probe` has firmware/HFI and runtime-PM work before its successful
  return. The driver has no sync_state callback.

Consequently neither finit_module=0, module initstate, either driver symlink
nor the fixed driver's owner link proves callback entry or successful probe.
This first slice has no probe-return interface. Its result always keeps
`probe_result_available=false`, `probe_errno=null`, inferred driver success
false, and native probe, firmware, PAS9, HFI, video-session and physical/guest
qualification false. It does not infer a probe errno from an observation errno
or infer a reason from AVAILABLE. It neither modifies nor reinterprets the
strict L3 oracle, the original 184 checks or the global ICC synchronization
contract.

## Bounded parsing and retention

`validate_native_venus_log(raw, record, plan, manifest_sha256)` accepts the
same retained serial bytes as a future integration supplies, at most 64 MiB.
It scans at most 1,000,001 physical line segments and permits at most 192 new
records, 960 bytes per protocol record and 128 KiB of protocol data.
The encoded report has its own 128 KiB gate. Paths are bounded to 511 bytes;
module name and filename tokens are bounded to 96 bytes. No unknown or
duplicate field, noncanonical integer, reordered record, truncated selected
line or record after the terminal state is silently accepted.

A finite, correctly ordered prefix may return an explicitly incomplete
report. It does not fill missing return values or after observations.
`protocol_complete` concerns only this protocol; `required_module_receipts_zero`
concerns only its bound return receipts and dependency bits. Neither is
probe or guest qualification. All final readiness bits are recomputed from
the original receipts and returned records.

`native_venus_observation_capture` and
`verify_native_venus_observation_capture` bind a regular named serial file to
the supplied bytes, then check its device, inode, mode, size, mtime and ctime.
Content mutation, same-byte inode replacement and symlink substitution are
rejected. This is a named-artifact retention check, not an attestation that a
closed runtime FD was still open or that the serial producer was authentic.
No alternate serial is read to manufacture missing observations.

## Authored tests and exact historical adapters

`test_native_venus_consumer.py` adds 12 independent methods. They reuse the
existing authored public-bundle fixture and run the real admission, plan,
header, parser and retention functions. CMS-looking fixture trailers are not
genuine CMS; the tests do not execute modinfo, depmod or a guest.

A host-compiler method extracts the exact observer and 24 production
primitive functions and the real directory/module/census types from the
verified source. It supplies the actual generated header and authored syscall
return values and bytes. The real getdents64 parser, 64-call directory limit,
path normalization, attribute read-through-EOF/close handling, integer/path
record builders and 960-byte protocol writer are compiled with the observer.
The pre-existing census fixture's owned answer-file loader is reused.
All 24 listed normal-path primitives are extracted real C. The syscall entry
and the ADC builder's fatal termination boundary are substitutes: buffer
overflow calls a host fatal trap instead of the original output-plus-poweroff
path. That trap fails the host test unconditionally; it is not a successful
overflow or poweroff simulation. This is not a claim that every external
behavior is replaced solely through S1/S3/S4.

Its 20 subcases retain the original 16 scenarios covering module return values with missing driver
links, a transient link through relative readlink targets, failed predecessor
load/close, module open/load/close failures, duplicate OF matches, directory
open/read/close failures, the 4096-entry and 64-getdents limits, attribute close
failure, and a short module-begin write which prevents the module syscall.
Directory entries are real aligned getdents64 bytes packed into bounded
buffers. Attribute reads are fragmented before EOF. A separate authored
nonreturn boundary exits inside the finit stub; the parser still leaves all
pending returns null. It does not claim to reproduce a real blocked kernel
call. Host cc is required; there is no skip path. The test runner uses
unittest assertions in ordinary and optimized Python modes. The four added
scenarios exercise opaque non-target names, a duplicate OF behind an opaque
entry name, and an unrepresentable true match before or after a printable match.

This host test does not establish a complete
`CONSUMER_NATIVE_VENUS=1` AArch64 PID1 compilation, ABI, init/newc or runtime
qualification. No complete explicit-on AArch64 program has been compiled or
run in this slice. The existing default-off AArch64 compile checks remain
separate and unchanged.

The three necessary old-test adaptations preserve their historical gates:

1. The extraction fixture updates only the C source bytes/SHA to this source.
2. The transport source-parts helper first projects away this exact native
   slice, then runs all of its original inverse transformations and checks.
   Its direct OPEN-retry inverse entry also uses this authenticated projection.
   Already projected inputs are accepted only at two exact identities: full
   b102 C, or 136084 bytes /
   `967d8bbb87df5e8887e17ecf485e07505b888a66168977d727e46f9f51a09294`
   after the original census removal but before the OPEN-retry removal.
3. The census source-parts helper uses that exact projection only for its
   historical baseline. Its host program separately takes the current census
   block from the authenticated complete candidate C, so the discovery follow-up
   is tested rather than replaced by its historical inverse.

The shared projection in the new test first authenticates the entire new C
from raw file bytes and requires the supplied text to match those exact bytes,
requires each exact inserted/replaced fragment once for full new inputs,
and restores the exact b102 C: 155703 bytes /
`a63732ac2caee0b8bbbebc6d8022cc08bb199246badc6d442eb32ceda900361d`.
Missing or duplicated fragments and changes to any old byte are rejected.
There is no regex-based removal of arbitrary conditional code. The old
transport's 131926-byte and direct retry inverse's 154686-byte checks, and the
census's 135067-byte historical check, remain.
The helper's extraction source pin is updated to the same final new C
identity; it is not bypassed. The transport and extraction methods and the
original eight census methods remain unchanged. The existing native C method
keeps its original scenarios and adds the four discovery cases.

A later separately reviewed integration must bind these base segments and
root header to the real N-module bundle, init/newc bytes, commands and runtime
records before enabling the macro. This slice deliberately leaves those
native admission guards closed. It adds no probe-success mechanism.

## Discovery-only pathname compatibility follow-up

The follow-up is based on fixed consumer
`43b449e43433ccdbd7dc69241b78a33ebf0d388c`. It changes only the two platform
discovery loops and their private bounded helpers. It does not change the
existing shared ADC5 name/path/readlink/normalization or output primitives,
link collection, either serial decoder, module loading, the CPU/L3 gate, or
any qualification field.

Linux directory names are not the serial protocol's tokens. In fixed upstream
[lib/kobject.c, lines 266–296](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/kobject.c#L266-L296),
the name setter handles slash specially without imposing this observer's ASCII
token restriction. In
[fs/kernfs/dir.c, lines 610–646](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/kernfs/dir.c#L610-L646),
the supplied name is copied. This establishes a source-level compatibility
gap; it does not identify a particular entry in any retained guest observation
or explain why a Venus driver did not bind.

Discovery now treats bounded names and readlink targets as internal bytes.
It still skips dot entries, rejects slash in a directory entry, and uses the
existing name capacity and 512-byte path capacity. A readlink result does not
need a trailing NUL from the syscall: the helper supplies one only after
checking the returned length, and rejects any NUL inside the returned bytes.
A full-capacity result, invalid dirent termination, root escape, overlong
normalized path, or actual read error cannot become a successful match.
The maximum 64 readlink attempts, 64 getdents calls and native 4096-entry
boundary remain. These bounds are not per-syscall deadlines.

A platform target must still normalize below `/sys/devices/`. The OF read
then classifies it using the complete fixed OF identity; an absent `of_node`
with `-ENOENT` is an ordinary non-target. Opaque names of non-targets are not
emitted. A matching target must also satisfy the unchanged output grammar.
The native path allowlist is stricter than the census printable-token rule,
and each remains separate. An unrepresentable match stops the scan before
committing that path: the prefix retains `errors += 1`, local `read_rc = -22`,
`eof = 0`, and the actual close result. That local return is not a syscall or
probe errno. It does not silently skip a duplicate and claim a complete scan.

The native complete-unique gate is unchanged. The final census still reports
its separately bounded local node observations and all ten false scopes;
neither an incomplete prefix nor a string comparison becomes a global,
atomic, probe, callback, or synchronization qualification. No raw entry name,
extra record, escaping scheme or diagnostic namespace is added. Existing
960-byte line, 128-KiB output, node/link/sample and record bounds remain.

The authored census suite adds three methods to its original eight. They use
the actual candidate C with owned syscall answers and the unchanged decoder:
opaque non-target names and duplicate OF identities; unrepresentable matches
at both prefix positions; and missing OF versus I/O errors, embedded NUL,
full-capacity readlink, normalization/root limits, 64 interrupted readlinks
and an unterminated dirent with a real close-error answer. Existing directory
EOF/close, 64-call, 128-link, first/last sample and 165-record cases remain.
No tests, AArch64 program, guest or device were executed while authoring this
follow-up; normal source CI must establish its results.
