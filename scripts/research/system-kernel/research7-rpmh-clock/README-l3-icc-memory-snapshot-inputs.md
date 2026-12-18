# L3 ICC memory-snapshot input admission

This change admits the public inputs for the explicit
`icc-l3-floor-memory-snapshot-v1` kernel profile. It does not extract a
snapshot. The existing PID1 source, generated-header functions, DT checks,
QEMU command, descriptors and runtime acceptance tests are unchanged.

The profile uses the same MSM28 module cohort and the same public bundle
schema. There are 28 modules, 34 public payload files and 35 regular leaves
including `bundle.json`. The manifest still needs an external SHA256.
There is no built-in manifest, Image, artifact, module-plan or run pin for
this new profile. The load plans come from the supplied manifest's actual
declared module dependencies; a historical node count is not an input rule.

## Explicit selection

The new option is:

```text
--l3-icc-memory-snapshot-inputs
```

It is available on `check-msm-bundle`, `build` and `run`.
Its Python keyword is `l3_icc_memory_snapshot_inputs=False`.
Both this keyword and `l3_icc_diagnostic_inputs` must be actual booleans.
The two choices are mutually exclusive. No diagnostic profile is inferred
from the manifest or from a file's presence.

The input checker accepts only MSM28 with the exact new diagnostic profile.
The build and run entries additionally require the existing CPUFreq and
native-MDSS selections. The choice is carried through bundle admission,
all four module plans, retained payload validation and the existing build
and run records. It is not added to `usb_options`, QEMU arguments or
PID1 compile definitions. Neither the existing seven descriptors nor the
600-second deadline changes.

With the default false value, the new checker is not called, no new input
summary is emitted and the five ordinary module profiles retain their
existing behavior. An unselected `l3_memory_snapshot` declaration is
rejected, including an orphan declaration without `diagnostic_profile`.
The old printk diagnostic profile remains separately selectable with its
original source identities and acceptance contract. It cannot admit the
new memory profile, and the new selection cannot admit the old profile.

With BUNDLE_MANIFEST_SHA256 set to the externally verified manifest digest,
a public-input-only invocation has the following form:

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py \
  check-msm-bundle \
  --icc-kernel-bundle /path/to/authenticated-public-bundle \
  --icc-bundle-sha256 "$BUNDLE_MANIFEST_SHA256" \
  --l3-icc-memory-snapshot-inputs
```

The command reads the existing public files and rechecks their retention
before emitting a receipt. It does not run a compiler, CMS, modinfo,
depmod, a module loader, the standalone AF_ALG executable or a guest.

## What is checked from actual public bytes

The existing bundle loader first checks the exact leaf inventory and each
payload's byte count, SHA256 and mode. It requires exactly one embedded
Image IKCONFIG stream and checks that its decompressed bytes equal the
public `config`. Existing module format, signature-trailer, vermagic,
certificate-presence and producer-closure assertions remain in place.
This change does not turn those assertions into consumer-side CMS or
depmod execution.

The memory input checker then requires these four explicit, nonduplicate
configuration values:

| Symbol | Required value and public representation |
| --- | --- |
| `CONFIG_DEBUG_FS` | `y` |
| `CONFIG_DEBUG_FS_ALLOW_ALL` | `y` |
| `CONFIG_DEBUG_FS_DISALLOW_MOUNT` | Explicit `# ... is not set`, value `n` |
| `CONFIG_DEBUG_FS_ALLOW_NONE` | Explicit `# ... is not set`, value `n` |

Missing, duplicate or incorrect capability values fail admission even when
the public file and Image identities are updated consistently. Unrelated
comments may change if all declarations, embedded bytes and the pin agree.
The effective receipt's config byte count and SHA256 must also agree with
those actual bytes. None of the four symbols may occur in the producer's
requested `config_delta`; this consumer does not alter the configuration.

The new summary is `icc_kernel_bundle.l3_icc_memory_snapshot_inputs`.
After the full loader has evaluated its existing Image gate, the summary
records `consumer_effective_config_reverified=true` and
`consumer_image_ikconfig_reverified=true`. A declaration-only call to
`check_l3_icc_memory_snapshot_inputs` does not claim either verification;
supplying just config bytes checks config but still does not claim an
Image check.

## What remains a producer declaration

The public manifest contains `l3_memory_snapshot`, not a new payload
leaf. Its schema must be `tb371fc-l3-memory-snapshot-inputs-v1`,
configuration phase must be `effective`, and its entire key set and typed
values are checked. Integers, booleans and strings are not interchangeable.

The admitted declaration specifies:

- Read-only per-open committed-prefix transport, relative path
  `interconnect/tb371fc_l3_memory_snapshot`, and file mode `0400`.
- Bounds of 128 callback pairs, 257 records, 64 requests, 73,728 payload
  bytes, 512 record-buffer bytes, 511 maximum record payload bytes and
  256 header-buffer bytes.
- A fixed prefix per open, with no reset and no replay timestamp.
- Pending consumer checks for the actual command line, debugfs mount and
  selected endpoint, and snapshot header/bounds/capture-failure/retention.
- False values for runtime command-line and mount checks, observed capture,
  extraction qualification, synchronous-console cause, and physical or
  guest qualification.

The declaration's two upstream source identities must match the following
fixed Linux 6.12.114 files. The mode remains the producer's typed four-digit
octal declaration. The duplicated `lib/Kconfig.debug` row in
`config_dependency_sources.fixed_sources` must agree byte for byte,
including mode.

| Path | Bytes | SHA256 |
| --- | ---: | --- |
| `lib/Kconfig.debug` | 102474 | `34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942` |
| `fs/debugfs/inode.c` | 28962 | `f1bd82eac1ef786cfb153db4a41b9cd16a7eaa949a42bd25dfdbf4f7528a255e` |

These upstream source files are not additional public bundle leaves.
The consumer does not read them or rerun Kconfig. Requiring a duplicated
declaration to agree is not an independent source-byte measurement.
The implementation can be inspected in the fixed upstream tree:
[debugfs Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.debug)
and [debugfs inode implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/debugfs/inode.c).

The producer declaration must also name these three fixed repository
sources with mode `0644`:

| Path | Bytes | SHA256 |
| --- | ---: | --- |
| `scripts/research/build/icc_kernel_bundle.py` | 118640 | `65daa9da6b14b3d360a5e99a7b1df3d3eeb280dcf92d20f7c7c8d176ceb48179` |
| `scripts/research/build/icc_kernel_bundle.json` | 40118 | `cd14865984358a0bd70034af02407713cf8d20ddc61244bc2457914b3865e499` |
| `mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch` | 7754 | `a5e309a7481996eb0e7d63527b6eee812c55c07d952bec573be050520df1e973` |

Those bytes are fixed by the reviewed
[producer source](https://github.com/cyjin-yl/TB371FC-6.12/blob/e71f188b2e8419784d1e348a2bad61a567f75a98/scripts/research/build/icc_kernel_bundle.py)
and [memory patch](https://github.com/cyjin-yl/TB371FC-6.12/blob/e71f188b2e8419784d1e348a2bad61a567f75a98/mainline-port/backports/linux-6.12/icc-bundle/0008-interconnect-snapshot-l3-init-floor.patch).
The subsequent producer fixture-only correction does not change these
three source identities. This consumer does not retrieve or execute the
producer code.

The source-only preflight has a bounded, typed byte-count/SHA256/mode
identity, and the whole source inventory has a lowercase SHA256. Neither
identity is a guessed future artifact pin. The receipt bytes, baseline
config and complete operation log are private and are not read here.
The summary's 43 base operations, 44 total and appended sequence 44 express
the fixed producer contract. They do not claim the consumer independently
replayed those operations.

The producer's source inventory may contain both patch 0007 and patch
0008. Merely finding 0007 in that inventory does not mean it was applied.
The new profile selects the memory alternative at operation 44; this
input admission does not reproduce that application or measure the
resulting kernel's execution.

## Build, launch and final retention

The input choice is required again when checking retained runtime
payloads. The exact summary, all generated plans and headers, module
archive, Image and existing native executable must still agree with the
separate build record. Missing or changed selection, an orphan summary,
changed header, mismatched manifest or an extra public leaf fails the
existing payload gate.

Build retains and rechecks the original public bundle and its private
copy. Run carries the same summary into its existing launch and run
records, then uses the existing child retention checks on the same public
bytes. A strict CPU/L3 failure is preserved even when an independent child
has retained its inputs. No new child, success override, forced ICC sync,
DT pruning, timeout exception or acceptance bypass is introduced.

The original full DT, 184 ordinary observations, strict CPU/L3 checks,
seven descriptor roles, 600-second timeout and 64 MiB UFS checks remain
unchanged. Snapshot availability is not inferred from this profile, and
there is no mount, open or read of the new debugfs node in this change.

## Later extraction is a separate contract

The debugfs inode's reported size is not the snapshot length. A future
extractor needs one open, a bounded read through EOF, exact header and
payload byte counts, physical LF/record agreement, visible capture failure,
and close/retention evidence. The 256-byte header allocation is not wire
padding and is not a promise that 256 bytes will be emitted.

A later serial envelope would be emitted after capture, so its physical
serial position cannot be substituted for an original live seq0 window.
This input-only summary keeps `live_seq0_window_associated`,
`native_l3_diagnostic_observed`, extraction and capture false.
It makes no claim about the cause of an earlier timeout or about real
hardware, GPU completion, effective L3 clocks or ICC synchronization.

## Authored checks and source CI

The new standalone test entry has 15 ordinary methods. It does not inherit
the old test class or change any existing test method. It reuses owned
fixture builders and the existing real admission/header/archive/retention
functions, with explicit compiler, source/DT and QEMU boundaries in the
two control-flow cases. A real source loader is retained for the AF_ALG
parser used by the existing failure-retention paths.

The cases cover default and old-printk isolation, strict exclusive
selectors, source and preflight declarations, exact typed effective
receipts, actual config/IKCONFIG disagreement, duplicate source rows,
the owned 35 leaves and all dependency segments, CLI rejection, changed
files and symlinks, retained payload/header mismatch, and build/run
selection through final retention. They keep the original strict error,
confirm seven owned descriptors close, and verify that no memory input
option reaches a compiler or QEMU command.

The existing source workflow adds only two event path entries and the
new ordinary/optimized test commands. Its previous tests, compile
commands, DT checks, artifacts and permission/timeout rules are unchanged.
These methods are authored source checks until normal CI runs them; they
are not a snapshot extraction or native-guest result.
