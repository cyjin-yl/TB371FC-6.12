# HWEN baseline source recovery and compiler resource evidence

This revision joins the actual recovery of six public control inputs, a closed historical-input audit, coverage of all 3,165 selected Makefile/Kbuild files, and five completed compiler resource/version queries. The separately launched physical baseline reconstruction remains **unqualified**: this package contains no successful recovery producer/outer pair, no completed reconstructed inventory, and no new kernel, modules, media, or guest result. The new compiler admission validator has no actual test receipt in this snapshot.

The evidence directory is [ktz8866-hwen-baseline-compiler-preparation](evidence/ktz8866-hwen-baseline-compiler-preparation/README.md). Its [manifest](evidence/ktz8866-hwen-baseline-compiler-preparation/manifest.json) fixes each copied file's byte count and SHA-256, original host path and full nine-field metadata observed during publication preparation.

## Published prerequisite and preserved history

The prerequisite is the published 60-file FD and control recovery increment at commit [67444e6e13c4ae0790b9395265c4dfed35714b9f](https://github.com/cyjin-yl/TB371FC-6.12/commit/67444e6e13c4ae0790b9395265c4dfed35714b9f). Its [technical report](https://github.com/cyjin-yl/TB371FC-6.12/blob/67444e6e13c4ae0790b9395265c4dfed35714b9f/docs/research/2026-11-30/ktz8866-hwen-continuation-emfile.md) and [manifest](https://github.com/cyjin-yl/TB371FC-6.12/blob/67444e6e13c4ae0790b9395265c4dfed35714b9f/docs/research/2026-11-30/evidence/ktz8866-hwen-fd-recovery/manifest.json) preserve failed attempts, namespace observations, public control recovery and the actual FD component qualification.

This recovery uses the qualified ownership component with SHA-256 **5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6**. Its actual four-case FD receipt is 138,884 bytes, SHA-256 **c4702b3e1fe10745ffbcda2739458bd03d48062e5ea37a4b8bb49974a4387afe**. Poll readiness retires exited pidfds; actual Popen.wait or waitpid supplies reap evidence. Historical nodes remain in the evidence. The new recovery retains this distinction.

A reconstructed source tree will not convert the historical failed build and continuation outcomes into completed builds.

## Public input recovery and the closed historical audit

The [six-file copy worker](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/copy-worker.py), [host source](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/copy-host.py), [actual copy receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/copy-result.json) and [host receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/copy-host-result.json) document one exclusive public recovery. Six files totaling 355,620 bytes were copied from the recovered Git evidence or the surviving exact .config:

- The old continuation producer and outer sources.
- The preserved continuation host failure receipt and parent build wrapper receipt.
- The historical 69d5 baseline build receipt.
- The exact db7c baseline configuration bytes.

Every row retains its historical origin separately from the actual copy source and new copy metadata. The original inode and old namespace continuity are not claimed. Source metadata matched before and after. The copy did not recover the old public certificate body, create a compiler closure or recovery manifest, or run a build/guest.

The [closed audit worker](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/audit-worker.py), [host source](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/audit-host.py), [actual audit](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/audit-result.json) and [host receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/audit-host-result.json) then checked a fixed table of **43 historical origins**. Exactly **42 origins resolve to 40 current public files**; the difference is aliasing of identical payloads, not omitted entries. The audit hashed 70,764,802 bytes across those unique files and checked their metadata again afterward.

The sole unavailable origin is the historical public signing certificate at /work/r7-rpmh-clock-display-91bf-01/out/certs/signing_key.x509, fixed at 1,324 bytes and SHA-256 **8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893**. Its body was neither read nor substituted. The audit explicitly retains baseline_recovery_qualified=false and compiler_closure_created=false. It does not relax the input set to accept arbitrary missing files.

Both host operations completed their three clients with actual exit zero, wait/reap and ECHILD, without forced cleanup. For publication, a separate bounded read-only capture retrieved only the two exact small receipts, with stable original nine-field metadata and unchanged C1 instance. It did not reopen the receipt references or perform another source audit. Its [source](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/capture-host.py) and [actual transport receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/public-inputs/capture-host-result.json) preserve that provenance.

The large inventory files that the earlier audit hashed are not duplicated here. The package includes the resulting small identities and receipts only.

## Baseline recovery: fixed operation and pending qualification

The original source is /build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux. The sole reconstruction target is the fresh /build-hwen-91bf/hwen-control-recovery-01/recovered-baseline01/linux directory. The original source and its sibling out cache are not mutation targets. The recovery does not copy that cache or any signing key.

The exact [producer](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/recover_baseline.py), [outer controller](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/run_recovery.py), [host launcher](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/hwen-baseline-recovery01-host.py), [plan](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/plan.json), [AST derivation proof](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/derivation-checks.json) and [root static review](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/root-static-review.json) are retained verbatim.

| Actual phase required by the recipe | Operation | Bound |
| --- | --- | --- |
| verify-source | Run the frozen inventory helper against the original source; require the complete 7a6c identity | 7,200 seconds |
| copy-source | Copy to the absent target with cp -a --reflink=auto | Shares 7,200 seconds with isolation verification |
| verify-copy-isolation | Check all copied entries with the frozen isolation helper; regular source/copy files must have distinct inode identities | Same copy-group deadline |
| reverse-hwen-patch | Reverse exact patch 0024 without fuzz or backup fallback, then validate and remove only the added diagnostic DTS in the new target | 60 seconds shared by patch and DTS removal |
| verify-baseline | Run a fresh complete inventory over the reconstructed target; require e53f | 7,200 seconds |

The shared body deadline is **21,600 seconds**, with a 21,900-second host client bound, a 12 GiB free-space floor and 64 MiB log limit. Per-group deadlines do not extend the total. The immutable copy-admission marker is created only after the actual copy command has exited successfully and been reaped.

The original source inventory must be exactly 17,407,395 bytes, SHA-256 **7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105**. The required reconstructed baseline inventory is 17,407,164 bytes, SHA-256 **e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31**. These are expected identities; neither large inventory body is included.

Patch 0024 is fixed at 5,513 bytes, SHA-256 **139207c80713231965c90ac7238aa38f3b670e60d05e94641c297056ee87b13f**. Reversal concerns the KTZ backlight C file and backlight Kconfig. The separate diagnostic DTS removal requires its exact 1,492-byte identity **a713934b7ba75861b7bac6a262a5d1d623eb10bae6e16627d10b52e7ed4ea8a2**. These edits apply only to the isolated target.

The derivation proof shows that the bounded inner runner is unchanged from reviewed 9bba source; the outer's eight retained lifecycle methods are AST-identical to c704; its ownership class is AST-identical to qualified 5769; and the host's four process helpers match 3c77. The reviewed producer terminal publisher changes only its fixed result filename. These static facts and earlier component results do not replace the current recovery's required actual five-phase outcome.

The [immutable launch record](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/launch.json) preserves the single request at 2026-11-30T16:22:29.634307+00:00 and the successful fixed-container inspection. Its launched flag denotes the request; passed=false is preserved. No mutable running checkpoint or incomplete runtime receipt is copied into this package.

The [prepared source receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/baseline/prepared-source.json) and original README describe their earlier preparation point. Their prepared-unexecuted and tests_executed=false fields have not been rewritten after launch.

Future qualification requires the actual completed producer and outer receipts together. The pure validate_recovery(record, outer, producer_receipt_id) gate binds the producer's exact receipt identity, five actual stages, resulting baseline inventory, source/copy admission and process/FD closure. An existing directory, launch request or static review cannot satisfy that gate.

## Construction-file coverage: preserved failure and exact remainder

The global userprogs review uses the fixed 7a6c source inventory with 92,484 entries. Its selected set consists of **3,165 ordinary files named Makefile or Kbuild**, with no matching-name symlinks.

[Attempt 01](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read01/host-result.json) failed at its worker work deadline. Its [partial original output](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read01/partial.json) is preserved as failed and incomplete. It supplied 1,701 selected construction-file byte observations, plus the separately handled configuration. The later step does not relabel that attempt as successful.

[Attempt 02](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read02/host-result.json) read only the exact set difference: **1,464 new selected files**. Its [original event stream](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read02/events.jsonl) and [terminal record](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read02/terminal.json) record completion with no unread selected path. All sampled regular-file content hashes match the frozen inventory. Its three host clients actually exited zero and were reaped. The [two original host sources](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read01/host.py) [are retained](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/read02/host.py) for the selection and streaming method.

The evidence is a complete selected-content set assembled from two observations. Attempt 02 did not reopen the earlier files or claim a new global final stat for them. This is not a simultaneous snapshot of every source entry and does not itself reverify the whole source tree. The separate baseline recipe still requires its actual full inventory.

The [source review](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/review.json) found fifteen files containing literal userprogs definitions, all below samples/. The primary [top-level Kbuild](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/primary/Kbuild) and [kernel/bpf Makefile](evidence/ktz8866-hwen-baseline-compiler-preparation/userprogs/primary/kernel/bpf/Makefile) are exact public v6.12.114 bytes whose hashes equal the observed candidate inventory:

- The top-level samples edge depends on CONFIG_SAMPLES; the actual db7c configuration leaves it disabled.
- The BPF preload edge depends on CONFIG_BPF_PRELOAD; that option is disabled too.
- COMPAT_VDSO remains enabled, so its separate compiler resource lookup must be checked independently.
- Host build tools are distinct from target userprogs.

The conclusion is limited to the specified Image, modules, diagnostic DTB and modules_install targets under the pinned configuration. Enabling samples or explicitly requesting a samples userprog is outside this conclusion and can introduce target user-library links.

The original source review still lists the two resource queries as awaiting actual evidence: it predates the five-query probe below. That historical field is preserved byte-for-byte. The later query receipt supplies those actual observations without rewriting the earlier review.

Coverage of these 3,165 files does **not** mean the old target-sysroot directory was restored. The old path remains missing. The source coverage, configuration edges and actual tool lookups are separate evidence inputs to a new strict compiler-closure validator. This package carries no actual runtime test result for that new validator, and its static preparation alone does not admit a build.

## Compiler probe: five exact queries completed

The [probe source](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/probe.py), [host controller](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/host.py), [plan](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/plan.json), [raw result](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/actual/result.json), [host receipt](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/host-result.json) and [actual review](evidence/ktz8866-hwen-baseline-compiler-preparation/compiler/agent-actual-review.json) form a separate completed chain.

The worker used the reviewed PATH /usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin in the fixed Linux container instance. It performed three literal version queries and these two exact resource queries:

~~~text
clang --sysroot=/work/research5-services/target-sysroot -print-file-name=include
clang --sysroot=/work/research5-services/target-sysroot --target=arm-linux-gnueabi -print-file-name=include
~~~

The compat-vDSO Makefile defines CC_COMPAT by inheriting CC and appending --target=arm-linux-gnueabi. Neither lookup adds CLANG_FLAGS. The probe pins the two actual Makefiles and frozen .config; it does not infer the compat command from the ordinary query.

| Query | Actual exit | Recorded elapsed seconds | Standard output |
| --- | --- | --- | --- |
| clang --version | 0 | 17.100444393 | Debian clang version 19.1.7 (3+b1), with the remaining normal version lines retained |
| ld.lld --version | 0 | 0.865377709 | Debian LLD 19.1.7 (compatible with GNU linkers) |
| pahole --version | 0 | 1.101280468 | v1.30 |
| Ordinary CC include lookup | 0 | 1.512073321 | /usr/lib/llvm-19/lib/clang/19/include |
| Compat CC include lookup | 0 | 1.813172659 | /usr/lib/llvm-19/lib/clang/19/include |

Both include outputs are the same 38 original bytes including the newline, SHA-256 **764eadb8d5174a5340c34f0f8f6afccf990d83695ba02f75026289413476b437**. All five stderr files are empty. All ten stdout/stderr originals are retained beside the raw result.

The old sysroot path returned ENOENT from the metadata-only check and was not recreated. Both lookups nevertheless returned the canonical public include directory above. Its full nine-field metadata matched before and after. No header file content was read.

| Current executable | Bytes | SHA-256 |
| --- | ---: | --- |
| /usr/lib/llvm-19/bin/clang | 132,352 | 0a3c55936ac43954fbe4914e6e73b577ca9e35e75d89ef13d3e28c187f41ca1a |
| /usr/lib/llvm-19/bin/lld | 5,634,096 | 7a2fd87d82662beac4371a1a21067b37cd4b7d43777aa61c089d85c45f772f6e |
| /usr/bin/pahole | 237,184 | b1e75981a1ef4a79eca394f420f63808ec6a8135ed742b46512430abe69c6134 |

The selected ld.lld name resolves through the recorded ld.lld-to-lld symlink. The other selected tools and both include directories have no symlinks in the recorded resolution chains. All resolutions stay within the approved public system roots.

The three current executable hash/metadata dictionaries and five public source dictionaries match before and after. The source set is the probe, ownership component, two arm64 Makefiles and frozen .config. Executable content read across both passes totals 12,007,264 bytes, within the 512 MiB total and 256 MiB per-executable bounds.

The version strings equal the historical recorded strings. **Current executable hashes are not historical executable hashes.** The receipt explicitly records historical_binary_hashes_available=false. Transitive shared libraries and resource-header contents were not hashed by this probe.

### Actual lifecycle and terminal evidence

Each query records successful Popen.wait(timeout=1) and ECHILD. Each observed one owned process, retired and closed its pidfd before finalization, and ended with no remaining owned process, signal, scan error or FD error. Across all five queries, opened and closed owned pidfds both total five. No forced cleanup occurred.

The worker finished in 41.180344792 seconds within 600 seconds; each query retained a 45-second bound and combined 64 KiB output cap. The host completed in 62.402564172 seconds within 900 seconds. Its three clients—fixed-instance inspection, exclusive source preparation and query execution—each exited zero, were actually waited/reaped and produced ECHILD without forced cleanup.

The worker result is 29,202 bytes, SHA-256 **33d94ff8c4acf9e00eda0f3012c2fe9e10972b5cafb3a63ecedd43bbe3362bbe**. The host receipt is 67,290 bytes, SHA-256 **07059611d74220cc20ab85bf0d0b3308c97bb67fedb6c2848485d7d5acbe71b1**. The raw result and ten logs were captured in the same remote invocation as original bytes. Python preserved integer metadata throughout.

The probe retains complete_sysroot_closure_claimed=false. It supplies resource-query observations and current tool identities to the broader compiler-closure review. The target/userprogs reachability and historical-input audits above remain separate actual evidence chains that the later qualification decision must join. This probe alone does not admit a continuation build or change a native experiment.

## Publication boundaries

This package contains frozen public control sources, derivation/review records, the immutable launch request, public-input recovery/audit receipts, the bounded construction-file observations and completed compiler-probe outputs. The publication preparation only copies existing host artifacts, apart from the explicitly authorized capture of the two fixed small C1 receipts. It contains no private key, whole source/cache tree, kernel image, modules, root filesystem, initramfs, inventory body, migration stream or guest CPU dump.

Both baseline .diff files remain original bytes. Their context-line trailing whitespace is explicitly recorded in the manifest instead of normalized. All other proposed publication paths are intended for the ordinary explicit-path whitespace check at integration. This preparation writes no Git state and performs no push.
