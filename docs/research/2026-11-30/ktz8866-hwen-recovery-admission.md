# HWEN recovery: actual compiler admission and twelve metadata test groups

Evidence snapshot: 2026-11-30 UTC. This records two completed, bounded executions and the exact source revision they exercised. The kernel source baseline reconstruction remains a separate prerequisite. This document does not qualify a new kernel, module cohort, media image, export, or native guest.

## Results

| Execution | Actual result | Body / parent / host elapsed | Scope |
| --- | --- | --- | --- |
| Compiler-only admission | PASS; 11 evidence roles; 22 accepted read-only descriptor wraps; four forbidden audit counters zero | 17.8657 / 28.6059 / 68.4042 s | Actual pinned evidence bytes, pure compiler validators, current tool/link/include metadata |
| Recovery metadata selfcheck | PASS; 12 groups; 122 distinct rejected cases; three audit counters zero | 10.2815 / 20.8810 / 54.9933 s | Actual small public inputs with explicitly synthetic construction and fake baseline/live adapters |

Each execution had one actual Python body owned by its parent. Its exit status was zero, the parent actually waited and reaped it, a later wait returned ECHILD, and its PID was absent. Each host controller ran four actual clients, all with exit zero, an actual wait, reap/ECHILD, and no forced cleanup. The fixed C1 container identity matched before and after.

The complete raw receipts, original body stdout, host controllers, capture sources, root reviews, and exact tested sources are in [the evidence packet](evidence/ktz8866-hwen-recovery-admission/README.md). The packet manifest identifies every source copy by exact bytes, SHA-256, and the nine integer stat fields observed on the host. Python preserved nanosecond timestamps as integers.

## 1. Compiler validator revision

The tested producer is the add-only revision02 file:

- 138,935 bytes, SHA-256 `8227b6566f4c8c56d38aa9657f5b6e70099f30b7c2fef47266643ebfc041c11c`.
- The paired unbound outer remains 43,289 bytes, SHA-256 `595ac33b6b6ecab3a1687245d5ec3dfa3e046d41fd8e41f4e3c9004f1c420369`.
- The earlier formal producer `f0fecd66…` and origin v2 sources remain unchanged. This evidence publication does not promote a source file into the formal production location.

Revision02 requires exactly eleven compiler evidence roles. Their paths, exact raw identities, and full current metadata are checked. It independently derives the construction-file selection from the frozen source inventory, combines the actual failed partial read with the actual completed difference stream, validates source/configuration reachability, and verifies the five real compiler query records. Arbitrary nonempty evidence lists do not satisfy this contract.

The unchanged command argument is:

```
CC=clang --sysroot=/work/research5-services/target-sysroot
```

This decision applies only to the frozen configuration and the four reviewed targets: Image, modules, the HWEN diagnostic DTB, and modules_install. It does not establish a general-purpose sysroot or qualify unrelated sample/user-space builds.

The construction inventory contains 92,484 entries and selects 3,165 regular construction files: 1,701 previously observed plus 1,464 in the difference stream. There are no remaining unread selected paths or same-basename symlinks. All fifteen literal userprogs hits lie under samples. CONFIG_SAMPLES and CONFIG_BPF_PRELOAD are disabled; COMPAT VDSO remains enabled and has its own exact compiler resource query.

The original partial scan remains failed. Its observation is usable only for the bytes actually recorded. Neither the compiler validator nor this report claims a global final stat pass for that failed scan. The full source tree must still pass the real inventory phases required by the construction contract.

## 2. Independent actual compiler-only admission

The corrected test body is 10,810 bytes / `d8b6eb6e22b36e911f146362b77a5b6ec4e4df4a5b2700894157fab8a1fafa0f`. Its parent is 8,104 bytes / `a726a303f8156da21efc6cbc443be517940a01e7eed543783ee714f70eb6c04d`.

A source review caught a concrete error before the original test preparation was executed. The original audit hook rejected every integer descriptor passed to an open event. Production read_current legitimately calls os.open and then os.fdopen on the resulting read-only descriptor, so the original hook would reject its intended path. That original preparation is preserved and was never executed.

The corrected hook admits an integer descriptor only when F_GETFL proves O_RDONLY, its /proc/self/fd target is one of the fixed public files, the object is an ordinary root-owned single-link file, and its full fstat identity equals the target lstat identity. Pipes, unknown descriptors, and writing modes remain rejected. Actual execution observed 22 legitimate wraps: eleven evidence files before and eleven after. Accepted wraps are counted separately from forbidden events.

The actual body read all eleven fixed evidence roles, including the already generated 17 MiB source-inventory JSON. Reading that JSON verifies its bytes; it does not perform a new inventory of the source tree. All eleven raw identities and full stat descriptors matched before and after. The admitted closure metadata and compiler projection contain exactly those same evidence descriptors.

The body also checked current Clang, LLD and pahole metadata, the ld.lld symlink target, both selected include-directory records, and ENOENT for the historical sysroot path. Those current identities match the earlier actual five-query probe. The body did not rehash tool binaries, read include-file contents, execute another compiler query, or claim historical tool binary hashes. Tool byte hashes remain attributed to the earlier probe.

The body did not invoke RecoveryResolver, the baseline qualifier, a kernel build, or a media/guest entrypoint. It created no production closure JSON or recovery manifest. All four production gates remained unbound. The validated_closure_metadata embedded in this test result is a checked value, not an already installed production compiler-closure.json.

| Raw original | Bytes | SHA-256 |
| --- | ---: | --- |
| Compiler body result and identical stdout | 47,278 | `8a25cbd8e1b7e1db394176dfffdc77aba87f071894611a8e7db29f39d32af5e7` |
| Compiler parent receipt | 10,237 | `5e06d4d4a90a4b3c4c40767425e65bb3d475e1ec5330bdea53a758576e2aae23` |
| Compiler host receipt | 15,669 | `aa856436e7febe0e47da1b17a2aa8237cd8e2cbc9297c4a55076d8ccd8696725` |
| Root raw-receipt review | 6,476 | `f862ce2150e8c769d67a94db1de5209a00cea1db57419e8aa6587bbeca603701` |

The body/child/parent limits were 225/240/300 seconds, with a 1 MiB log cap. The host client and total limits were 420/600 seconds. Actual completion stayed within every bound. The body had no children before or after; the one real body process belonged to the parent.

## 3. Twelve recovery metadata groups

The test source is 52,717 bytes / `cc7fc9e7d9c1ee71a787b128b22a56416fd240c1dfc35a8afadad01e36d9f2fa`. Its parent is 8,671 bytes / `388d4bf0c7cdf3dba65549e1885b2095ff38ba55eb04d654a886e9bc3b7673a9`.

The test requires a successful synthetic positive construction before counting any negative. Only ValueError qualifies as an expected rejection; audit AssertionError sentinels and unexpected exceptions propagate. Python optimization was explicitly zero.

| Group | Rejected cases |
| --- | ---: |
| Closed origin set | 6 |
| Actual-copy path and identity | 7 |
| Only the recorded old certificate may be unavailable | 10 |
| Full integer current stat descriptors | 9 |
| Both unchanged real failure histories | 8 |
| Paired baseline delegation through a fake adapter | 7 |
| Every unbound gate rejects before effects | 12 |
| Compiler evidence and fake live boundaries | 20 |
| Thirteen fresh phases and mandatory inventory reads | 10 |
| Current certificate and 84 payload relationships | 11 |
| Input drift and historical namespace claims | 9 |
| New schema and explicitly limited claims | 13 |
| **Total** | **122** |

The body read twenty-one pinned public inputs plus its own source. Their bytes and all nine stat fields matched before and after. It did not read the actual 17 MiB inventory. The selected construction-file rows came from real public evidence; the irrelevant inventory envelope was synthetic.

The current-origin descriptors, successful baseline pair, thirteen successful construction phases, and 84 signature/ABI result relationships were synthetic fixtures. The baseline adapter proves that both documents reach the qualifier interface and that failure propagates; it does not invoke the real baseline qualifier. Live compiler checks in this test use an explicit fake metadata backend. Actual live metadata is covered separately by the compiler-only admission above.

This metadata test does not exercise production read_current's integer-fd path. Its real fixed-file reads use Path.read_bytes. That distinction matters: the compiler test's descriptor-audit correction was not silently projected onto this different test path.

The parent reused the unchanged ContinuationRunner and publish_producer definitions in a separate fixture namespace. Its fresh work directory contains metadata execution receipts only. All three production launch/work/result paths remained absent before and after. All source files and None gates remained unchanged.

| Raw original | Bytes | SHA-256 |
| --- | ---: | --- |
| Metadata body result and identical stdout | 47,395 | `29b3f12ee037232bff75040fb9ae98615fe322c4496377a68eee73881f257986` |
| Metadata parent receipt | 14,014 | `e99bcea58721f7852cc406d403de6cdfea88ff08c022f2fa3f319fd143f031e7` |
| Metadata host receipt | 15,971 | `e168dee50f06b94447f950b4c2b53228e1ea9dc8c6b770e7211ea5198e37e371` |
| Root raw-receipt review | 5,667 | `03588ea502279b806b55960262a5f6f4fa80ffb7ab530be7a6e09ff316bc5327` |

Body/child/parent limits were 180/210/240 seconds. The 1 MiB log cap, 12 GiB floor, and host 420/600-second bounds remained. No retry or assertion relaxation was used.

## 4. Seven evidence copies

Seven already captured public compiler evidence files were copied into the new C1 control area with exact-byte verification and new current-namespace descriptors. Their combined payload was 5,060,819 bytes. The original partial scan, completed difference stream, terminal/host records and two Kbuild sources remain unchanged.

The new packet includes that copy worker, host controller, original stdout and host result. It references the earlier published raw compiler evidence instead of duplicating its multi-megabyte bodies. The current compiler admission binds the new copy paths and full current stat identities. Historical source identities are not substituted for the new copies' metadata.

## 5. Remaining construction gates

This packet adds completed admission evidence. It does not replace the actual source-baseline recovery requirement. A future recovery manifest must bind the completed baseline producer and its completed outer, the current reconstructed inventory, all available public origins, and the one explicitly unavailable historical certificate.

The production continuation still requires all thirteen actual phases, fresh complete source and baseline inventories, the current Image/certificate relationship, all 84 offline signature checks, and the module ABI checks. Historical successful phases cannot substitute for new phases. Incremental unqualified cache reuse is disclosed; no claim is made that all translation units have recompiled.

Source promotion and production hashes require a separate exact binding step after the necessary actual inputs exist. No compiler-closure.json, recovery-inputs.json, production launch, or successful new kernel/media/native record is created by this publication.

Prior evidence remains available in [the baseline/compiler preparation report](ktz8866-hwen-baseline-recovery-compiler.md) and [the original EMFILE continuation report](ktz8866-hwen-continuation-emfile.md). Both actual kernel failures remain failures. The umbrella QEMU PRs and their merge state are unchanged.
