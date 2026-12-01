# KTZ8866 HWEN continuation: EMFILE correction and control recovery

This increment preserves the two failed construction histories, the actual descriptor-lifecycle regression, and the recovery of the development control repository after its old work directory disappeared. The descriptor component has passed its second actual four-case test. No complete replacement kernel, matching 84-module media, four-file export, or new guest run is qualified by this increment.

Original JSON receipts and logs retain their original bytes. The evidence manifest distinguishes the original source location from this new capture location and records current nine-field file identities without substituting them for historical inode identities. Raw receipt times are UTC; corresponding Shanghai times are given below where useful.

## Construction history remains failed

The first candidate, under r7-rpmh-clock-display-hwen-91bf-01, completed its first nine child commands, including the frozen-source, copied-source and patched-source inventories and olddefconfig. Its kernel/modules command reached the 7,200-second phase limit and was terminated and reaped. Its last retained output was LD vmlinux. The original failed result remains unchanged.

Continuation 01 reused only the explicitly permitted unqualified output cache and recorded its own commands. Its first four commands completed successfully, including the full source inventory. Its fifth command, kernel/modules continuation, ran from 12:24:12 to 13:00:44 UTC and ended with actual SIGTERM exit -15 and reap. The outer controller recorded OSError(24, 'Too many open files') and published failure at 13:00:55 UTC, or 21:00:55 Shanghai on November 30. The 6,833.594-second elapsed time was below that attempt's 10,800-second total budget.

The [original producer result](evidence/ktz8866-hwen-fd-recovery/continuation01/build-result.json), [outer result](evidence/ktz8866-hwen-fd-recovery/continuation01/wrapper-result.json), and [host result](evidence/ktz8866-hwen-fd-recovery/continuation01/host-result.json) are separate evidence. The outer records the direct producer's actual wait with exit 1 and ECHILD, recovery of its owned process tree, and an empty remaining-owned set. Its 1,018 historical process identities are observations over time, not 1,018 processes personally reaped by the outer. Nine recorded termination operations used owned pidfds. The 32 tracked parent/control inputs compared unchanged.

The original controller retained a pidfd for every historically admitted process until final cleanup. That resource lifetime and the 1,018 retained identities support descriptor accumulation as the defect addressed here. The failed run did not capture a syscall traceback, a live FD count, or its own RLIMIT snapshot. Neither the exact failing syscall nor its measured numeric descriptor limit is reconstructed from later tests.

## Descriptor ownership correction

The [new isolated OwnedTree component](evidence/ktz8866-hwen-fd-recovery/fd-source/owned_tree.py) is 13,904 bytes with SHA256 5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6. The [original class excerpt](evidence/ktz8866-hwen-fd-recovery/fd-source/owned-tree-c704.txt) and [exact diff](evidence/ktz8866-hwen-fd-recovery/fd-source/owned-tree.diff) are retained.

The correction keeps historical process records while retiring the associated descriptor when exit readiness is observed or an actual wait proves reap. Readiness and reap remain distinct facts. Readiness does not turn a process into one actually reaped by this controller. Signal operations use owned pidfds, invalid descriptors are rejected, and explicit lifecycle accounting records opened, closed, still-open and error counts before terminal cleanup. The Linux pidfd interface documents poll readiness separately from obtaining exit status; see the [pidfd_open reference](https://man7.org/linux/man-pages/man2/pidfd_open.2.html).

### Preserve the first fixture failure

The [first actual test result](evidence/ktz8866-hwen-fd-recovery/fd01/result.json) failed on a bounded IPC read in the sequential-churn fixture. The first case did not complete, and the other three cases were not run. The fixture broker required its recorded emergency SIGTERM, then actual wait and ECHILD. The supervisor recorded no remaining owned process.

That test is not counted as a pass, and it does not supply 128 acknowledged leaf lifecycles. The observed startup gap was not traced to an exact syscall. The [case result](evidence/ktz8866-hwen-fd-recovery/fd01/sequential_churn_rlimit64/result.json), [case log](evidence/ktz8866-hwen-fd-recovery/fd01/sequential_churn_rlimit64/case.log) and [host result](evidence/ktz8866-hwen-fd-recovery/fd01/host-result.json) remain unchanged.

### Actual second test: four cases passed

The [second test result](evidence/ktz8866-hwen-fd-recovery/fd02/result.json) has SHA256 c4702b3e1fe10745ffbcda2739458bd03d48062e5ea37a4b8bb49974a4387afe. It records 57.513 seconds within the 480-second test budget, 136 actual case children, a maximum of four related processes including the supervisor, and 1,135 total log bytes. All four controllers exited 0, were actually waited and reaped, and produced ECHILD checks. The [host result](evidence/ktz8866-hwen-fd-recovery/fd02/host-result.json) records 77.640 seconds within its 720-second budget, with no forced host cleanup.

| Actual case | What was observed | Boundary of the result |
| --- | --- | --- |
| Sequential churn under RLIMIT 64 | 128 leaf-start acknowledgements and 128 actual leaf-reap acknowledgements; total FD count began at 4 and peaked at 9; owned pidfds peaked at 2 | The broker actually waited for the leaves. The outer did not relabel readiness observations as its own leaf reaps. |
| Exit readiness and live adoption | Exit readiness retired a handle without inventing reap; the adopted live leaf received the recorded actual waitpid | The adopted leaf's expected SIGTERM is part of this fixture. |
| Missing ownership handle and invalid FD | Missing-handle and already-closed-fd paths were rejected | Some ownership state is intentionally synthetic; no fabricated OS process is claimed. |
| Scan error, signal and final close | The injected scan-error path, owned signaling and final descriptor close were exercised | The receipt explicitly says whole-wrapper recovery from a persistent scan failure was not tested. |

The sequential case retains 129 historical nodes and accounts for 129 opened and 129 closed pidfds: 128 closures followed poll readiness, and one followed actual wait. It reports zero still-open descriptors, zero final-cleanup closures and no lifecycle errors. Its 128 poll-retired leaf records explicitly have actually_reaped_by_outer=false. The readiness value was POLLIN|POLLHUP. These distinctions are visible in the [case's complete original result](evidence/ktz8866-hwen-fd-recovery/fd02/sequential_churn_rlimit64/result.json).

All nine component/test sources compared unchanged in the test's before/after records. The outer admission separately captured nine-field identities. The supervisor's current RLIMIT field is the pair [1024, 524288]; it is not a Boolean and does not describe the historical continuation 01 limit.

The actual qualification is for this component and these fixtures. Integrating it into a full continuation still requires source binding, real input admission, bounded execution and terminal receipts.

## Continuation metadata tests have a separate scope

The [metadata test result](evidence/ktz8866-hwen-fd-recovery/metadata02/result.json), [execution result](evidence/ktz8866-hwen-fd-recovery/metadata02/execution-result.json), and [test log](evidence/ktz8866-hwen-fd-recovery/metadata02/metadata-tests.log) preserve four passed groups. They exercised 12 historical-failure rejections, 10 fresh phase/outer rejections, 13 FD-metadata rejections, and three unbound-entrypoint rejections. Their one actual test child exited 0 and was waited and reaped.

The successful construction, module, signature, ABI and FD structures used by those admission tests were synthetic. The two small failed histories were actual. These tests do not prove a completed continuation, signatures for a real module cohort, or a successful media/export consumer. The old second-version producer, binder and outer were never launched as a full second continuation. No second build failure is invented.

## Original work-directory loss and surviving state

The [fixed-container namespace inspection](evidence/ktz8866-hwen-fd-recovery/namespace/fixed-id-work-namespace.log), [host mapping inspection](evidence/ktz8866-hwen-fd-recovery/namespace/ct-original-work-mapping.log), and [container identity inspection](evidence/ktz8866-hwen-fd-recovery/namespace/fixed-id-and-name-inspection.log) document the original /work directory's loss.

The fixed Linux container remained c1b39497c162b3d43f2dad1f85ccc8627f88f91df7a4d76def482143178176d9, with the same PID, start time and development image. Its original /work bind still named /tank/hot/tb371fc-build-20261123, while that backing path no longer existed. Inside the container the retained directory inode had link count zero and mountinfo showed the deleted directory. The observed directory timestamps corresponded to 14:30:07.137062936 UTC, or 22:30:07 Shanghai. These metadata do not identify who removed it or why.

No replacement container, restored /work alias, mount rewrite or restart was used. A [read-only ZFS inventory](evidence/ktz8866-hwen-fd-recovery/namespace/zfs-snapshot-inventory.tool.txt) found no snapshot of the relevant root dataset. An unrelated VM snapshot was not inspected for file contents.

The [survival sample](evidence/ktz8866-hwen-fd-recovery/namespace/survival-result.json) confirmed eight directory identities, eight SHA-pinned original receipts, and three public file hashes: configuration, the current public signing certificate, and the HWEN runtime DTB. Five inventory files were observed by file metadata in that sample. The sample did not rehash the complete kernel source, output cache or inventory contents, and it does not qualify the whole source tree.

The runtime DTB remains 127,416 bytes with SHA256 80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476. This is the actual derived HWEN runtime DTB, distinct from the earlier diagnostic DTB. Its original ancestry requirements still need explicit treatment before a later exporter can admit it.

## Isolated control repository recovery

The surviving /build-hwen-91bf root was used for a new exclusive control directory. The first ordinary bundle clone failed with exit 128 because the shallow bundle did not carry its original shallow-boundary file. That attempt was terminated and reaped, and its [failure result](evidence/ktz8866-hwen-fd-recovery/git-recovery/git-recovery-result01.json) is preserved.

A separate second repository was initialized with the exact original 41-byte shallow boundary, SHA256 b90ce0d952e0675605037f77ce49363b55d672c4ce08bf0d59e22f9704a04d2b. It unbundled the verified public source bundle, restored the branch, and checked connectivity and status. All eight actual Git children exited 0 and were waited and reaped.

The [successful recovery result](evidence/ktz8866-hwen-fd-recovery/git-recovery/git-recovery-result02.json) records:

- Repository: /build-hwen-91bf/hwen-control-recovery-01/ktz-sync-repo02.
- Published starting HEAD: eeee7c956be8e0e27b3173d5adcb1a4cb187ae42.
- Starting tree: 1967cd83d051d29147ef505920cff5607790c959.
- Branch: tb371fc-hwen-media-recipes-91bf.
- Clean worktree and successful connectivity check, with the original shallow boundary preserved.

This reconstructs the published development repository, not full ancestral history or the vanished build/media directories.

The descriptor preparation was then recovered into its own exclusive directory. The [recovery result](evidence/ktz8866-hwen-fd-recovery/fd-source/recovery-result.json) distinguishes seven sources with historical remote origin identities from two second-test sources recovered from exact cached bytes. It records fresh current identities for every restored file. No former inode is claimed to have survived at a new path.

## Recovered inputs, missing certificate body, and compiler closure

The [public Git input search](evidence/ktz8866-hwen-fd-recovery/recovery-inputs/public-input-search.json) recovered byte-exact published copies of:

- The 36,127-byte baseline build result, SHA256 69d5bc9250a498c00f499f55b7f44a7c251b5731873b31a0454178772eb15f9b.
- The 4,836-byte original candidate outer result, SHA256 2828f89c3fff74ee042ff20b797eef230fd999bfde1f373b18ab38ea00a7e092.
- The 14,314-byte research5 system recipe, SHA256 053178a79838a69440a5e18f01f4fc9a9dc8a81c11347f1689c8e062d530439a.

The old baseline public certificate body, previously recorded as 1,324 bytes with SHA256 8415f5828f7eaa932637a66f6c3e54c1d1ab31e6d093ac8b71fa86b3d5114893, was not recovered. A new continuation contract must describe that one body's unavailability explicitly. Its historical receipt/hash is not a present-day reread of its bytes. The recovered baseline and candidate-outer receipts must still be read and verified.

The current candidate public certificate survives at 1,324 bytes with SHA256 738331b7e46f1eebb192080c46d34ba66ab6432179ef5b36635b0be2e45b1d8d. A future successful continuation still needs an actual check of this DER, its embedding in the new Image, and the complete 84-module public-signature and ABI checks. Different certificate-file digests alone do not establish different SPKI or private keys.

The recovered research5 recipe creates the target-sysroot directory without copying or installing its contents. That source does not prove that no later action ever populated the directory.

The [compiler public-input capture](evidence/ktz8866-hwen-fd-recovery/recovery-inputs/compiler-public-inputs.json) preserves ten exact Kbuild/control files and two actual cached compile-command files. Both recorded C commands used the old sysroot argument together with -nostdinc; their recorded dependencies did not name that sysroot. The inspected rules apply the kernel's include settings to C, assembler and preprocessing, use the linker directly for the relevant kernel/module outputs, and distinguish HOSTCC from target CC. The [Clang command-line reference](https://clang.llvm.org/docs/ClangCommandLineReference.html) specifies that -nostdinc disables standard and builtin include directories.

Separate closure questions remain. User-program rules can invoke CC without those kernel include restrictions, and the arm64 rules query the compiler's resource include directory. The actual configuration and reachable build targets need their own bounded evidence before removing or replacing the old sysroot argument. This preparation does not claim that an absent sysroot is harmless merely because two compiled objects did not use it.

## QEMU and media boundaries

The [QEMU public-source capture](evidence/ktz8866-hwen-fd-recovery/qemu-survival/source-capture.json) preserved seven exact control/reference files while the original QEMU container and named work volume remained intact. This supplies the native12 plan, preflight, argv, native11 plan, reviewed exporter, module-path reference and runtime-DT reference.

It did not prove that the old Image, initramfs, board DT or rootfs media had independent copies in that volume. The old native media were direct binds from the vanished host directory. The original rootfs base and the later media02 rootfs have different recorded hashes and are not interchangeable.

No private signing-key content was inspected, copied or hashed. No old initrd archive was parsed. No physical tablet operation, flashing or original trusted firmware execution was performed. Native12 remains unbound; its admission preparation is not a guest run. QEMU PR 109's previously recorded merge is separate from this Linux continuation work, and no umbrella QEMU PR is merged here.

## Next construction gate

The next attempt needs a new explicit origin-to-current input map, a physically independent reconstruction of the frozen source baseline, actual compiler/configuration closure, and a new bound producer/outer using the qualified descriptor component. The planned source reconstruction must verify the full patched-source inventory, copy ordinary source into a fresh tree with distinct inodes, reverse only the exact reviewed driver/Kconfig patch, verify and remove only the independently identified added DTS in that new copy, and reproduce the complete frozen baseline inventory. No original source or historical receipt is edited by that reconstruction.

A subsequent continuation has to complete all thirteen of its own phases, including real source inventories, configuration, Image/certificate binding, 84 module signatures and ABI checks. Matching media and the exact four-file consumer export remain later actual operations with their own receipts. The failed attempts and their successful preliminary commands retain their original status.

This PR remains draft. This increment changes documentation and evidence only; it does not alter the four existing production recipes or retroactively mark a failed construction successful.

## Packet index

[The evidence index](evidence/ktz8866-hwen-fd-recovery/README.md) and manifest.json list every captured file, its exact byte count and SHA256, and its source provenance. The generated capture-validation result checks actual case counts, original receipt pins and source equality. Capture/review timestamps describe this new evidence assembly; they do not replace timestamps inside original receipts.
