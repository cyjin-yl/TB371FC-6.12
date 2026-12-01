# HWEN recovery: terminal failures, qualified dependencies, and independent SSD source route

Evidence snapshot: 2026-11-30 UTC, through the compiler-closure completion at 18:53:58 UTC. User-facing local date in Asia/Shanghai is 2026-12-01. This is a documentation and raw-evidence increment on the draft HWEN research branch. No new kernel, module cohort, media image, export, or native guest is qualified by this packet.

## Actual results

| Work | Result | What the receipt establishes |
| --- | --- | --- |
| Baseline recovery01 | FAILED at its first phase's 7,200-second deadline | The inventory child exited -15 and was actually reaped; the producer, outer and host have separate terminal records |
| Fedora v5 ancestor qualification01 | FAILED; worker terminal JSON absent | The working deadline was followed by a second SIGALRM exception during traceback formatting; canonical content and remote tar cleanup remain unproved |
| Bootstrap tool qualification01 | PASS | Fixed GCC/qemu-user bytes, three package-version queries, and current C1 identities |
| Seven SELinux development headers | PASS | Exact public RPM digest, bounded decompression, seven exact header payloads and stable identities |
| Current-C1 compiler closure | PASS | The canonical 10,058-byte d954 closure was constructed from the actual prior admission and eleven stable evidence roles |
| Independent SSD source/build route | STATIC PROPOSAL | Thirty ordered source steps, 38 public Git objects verified, and an independent fresh-output/module-generation contract |

The originals are in [the evidence packet](evidence/ktz8866-hwen-terminal-dependencies/README.md). Each copied file is byte-for-byte preserved, with an origin path, digest, size and nine integer stat fields in the manifest. Nanosecond fields remain Python integers.

## 1. Baseline reconstruction stopped at the original phase limit

The unmodified recovery producer was the previously published 43,999-byte `0c85e739...` source with the 40,150-byte `1bd65374...` outer. The unique attempt started on the host at 16:22:29 UTC. Its first `verify-source` phase began at 16:22:59.284490 UTC.

At 18:22:59.380395 UTC the 7,200-second phase deadline fired. The producer sent SIGTERM to its inventory child, observed exit status -15, and actually reaped that child at 18:23:00.222508 UTC. The subsequent SIGKILL branch recorded `skipped-direct-already-reaped`. The phase log is empty. No copy, reverse-patch or final baseline inventory phase started.

| Original receipt | Bytes | SHA-256 |
| --- | ---: | --- |
| Producer | 11,443 | `06b3e09c1f2aece99241c5f34cabf6f1b7c0504655761088932016cdf402d66f` |
| Outer | 18,957 | `4a04662c597e1ff31ad9c75a4cd78c0d893379b596099444548a2db7ada23b5a` |
| Original host | 6,533 | `7ae7d12a919abc36a38a299dbeba1e0c463a96600add6b1be71ade1e861d29aa` |

The producer's monotonic elapsed time is 7,201.7089 seconds. The outer completed after 7,218.376 seconds and the original host after 7,242.2198 seconds. The outer actually waited/reaped its one direct producer and verified ECHILD. The inventory child was reaped by the producer, not by the outer. The outer observed two owned identities, retired two pidfds on exit, closed both, and ended with zero open owned pidfds, no remaining owned identities, and empty pidfd/scan error lists.

The nine control inputs retained exact before/after identities. The host client exited 1 with an actual wait/reap/ECHILD and no forced cleanup. This was a phase timeout, not exhaustion of the 21,600-second total recovery budget and not another EMFILE failure. The unsuccessful output remains a failed attempt; it is neither an e53-qualified baseline nor a successful new source pair.

## 2. Fedora ancestor failure exposed a terminal-publication bug

The original v5 worker and actual stdin are identical: 14,315 bytes, SHA-256 `9d77ed0fcf774ae4a6e01637a29f799bbe6f12d20ccf3673c264744d94f9cde1`. The preserved host source is 16,922 bytes, `8acb1685ec004ac6e86c398535909c2416edbd56a1c28a1a0d7fc752428d9c9f`.

The canonical tar algorithm was unchanged: sorted POSIX output, deleted atime/ctime PAX fields, numeric owners, ACLs, SELinux labels, all xattrs, and the fixed v5 root. Its required complete identity remains 1,323,141,120 bytes and `1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96`. The tar stream was not persisted.

The unique attempt ended at 18:12:11 UTC. The 8,445-byte host receipt has SHA-256 `d92686d21fc7e099ca4e0729b83ab6484796d7f626621db41e393caea739d034`; the 1,670-byte original worker log has SHA-256 `a29cb07e338615c4dcee4f73b3025f68ac6c3ef8a445735577714ddcf478cd8b`.

The first exception came from the working-deadline check inside the streaming loop. While the exception handler called `traceback.format_exc()`, the still-armed SIGALRM raised a second exception. The source's cleanup was inside `finally`, but JSON publication was after that block; propagation of the second exception skipped publication. The full original source context and raw traceback are retained in this packet.

Two host clients have actual exit/wait/reap evidence. That evidence does not establish a remote tar wait. The worker emitted no terminal JSON, no stream byte count/digest, and no remote worker/tar PID with starttime. Source-level cleanup code is not historical proof that cleanup completed. The canonical ancestor is therefore unqualified, and the original tar cleanup outcome remains unknown in this snapshot. No guessed PID was signalled and no full tar retry occurred for this packet.

The repair direction is to disarm/block the work alarm before formatting an exception, publish the terminal record from an outermost finalization path, emit bounded worker/child identity frames immediately, and retain bounded byte-count/prefix-digest progress. A real small-process fault fixture must distinguish the old secondary-exception failure from the new failure-terminal path. Such a fixture cannot establish the old D1 tar's cleanup or the canonical ancestor's content.

## 3. Bootstrap tools actually qualified

The tool body completed in 5.6075 seconds and the host in 21.6308 seconds. The body made exactly three bounded queries. Each query exited zero, had an actual wait/reap/ECHILD, and opened/closed its pidfd. The host ran three clients, all exit zero and actually waited/reaped. This older host wrapper does not record a per-client ECHILD field; this report does not add one.

| Observation | Actual value |
| --- | --- |
| GCC target/version | `aarch64-linux-gnu`, GCC 14.2.0 |
| GCC binary | 1,899,904 bytes; `fb743ca27a77466c91da66047eec879a615993feaabd860aaf3750e7b222b131` |
| qemu-aarch64 binary | 16,661,520 bytes; `73cc2584f119f9e74c85c0a8549dbb6fd104ae3897a06a7500797f9e5b4d0943` |
| binutils-aarch64-linux-gnu | `2.44-3` |
| gcc-14-aarch64-linux-gnu | `14.2.0-19cross1` |
| libc6-dev-arm64-cross | `2.41-11cross1` |

The 11,605-byte worker receipt is `67701fadb4b375955b927998a7e1fb01f32cd1ed5f8b51ab7e5fb6d070a562a7`; the 9,167-byte host receipt is `8e2f7de23ca4b4027eb92ebdf6133525463f709ca0a712a76b681c53f179d13f`. All selected tool/link full-nine-field identities and source files matched before/after, and C1 retained the same container instance.

No ELF was compiled, qemu-user and readelf were not executed, and these queries do not verify every installed package file or package signature. An earlier read-only status comparison incorrectly included atime in an `os.stat_result` comparison. The correct nine-field check passed; that monitoring false alarm is not evidence of a tool mutation.

## 4. Seven public SELinux headers actually qualified

The fixed RPM came from the [Fedora Koji package URL](https://kojipkgs.fedoraproject.org/packages/libselinux/3.11/5.fc45/aarch64/libselinux-devel-3.11-5.fc45.aarch64.rpm). Its actual identity is 128,120 bytes, SHA-256 `60383ef415eee73f0f2cad12e81010f6a6c2bf810dfed7b3c61f585ea772e6da`.

One bounded zstd child decompressed 160,384 public payload bytes in memory. It exited zero with an actual wait/reap/ECHILD and closed pidfd. The body completed in 6.8295 seconds; the host completed in 41.0677 seconds with three zero-exit, actually waited/reaped clients.

The seven retained headers are `avc.h`, `context.h`, `get_context_list.h`, `get_default_type.h`, `label.h`, `restorecon.h` and `selinux.h`. They total 65,850 bytes. Every expected digest and full nine-field identity matched before/after; the RPM and zstd identities were also stable.

The worker receipt is 12,075 bytes, `538e18318184894df4b8452cf281d6a8a9ca6ea9dac784461eb6cc82317fe426`; the host receipt is 9,242 bytes, `032fc94f3fc54e8f34843313d4b097acf9142d7f8edc53d00168f8020b3f108d`. No package was installed, no RPM GPG verification is claimed, and no compilation, D1 access, old initramfs access or key access occurred.

## 5. Current-C1 compiler closure was constructed and captured

The exact reviewed constructor is 17,022 bytes, `ca3077a3fc363b7ed73e67e8f38679eade4f9a3bd66a3b00a0a12fc154c15f28`. The initial host source was retained without execution; an add-only 12,127-byte `run-reviewed.py` pins C1's exact PID and StartedAt and records its own actual source path. Its digest is `1c81ea2e7148c964c2b6fdb7f5d6dab5366f5639b02015d1042284e7e25954da`.

The unique constructor completed in 17.2822 seconds, within its 180-second body budget. The host completed in 55.3235 seconds, within 480 seconds, and all four clients exited zero with actual wait/reap/ECHILD and no forced cleanup. The fixed C1 instance matched before/after.

The canonical `compiler-closure.json` now exists: 10,058 bytes, SHA-256 `d95416b747a11486e5696c7929504b6c194a3a9447a86e0fbb4db87ba4691c28`. Its final link count is one. Publication used a fresh private draft, exclusive hard link, removal of the draft name and exact canonical readback.

The constructor result is 44,769 bytes, `afe836c030de107ff200f48cf6b5c5077aee7fbd9501022e9f1d2086e75d177b`; the host result is 16,908 bytes, `5980229892cd2feae04fee979acb9b0602335abb0999423385cff595cf1f0899`.

The generated canonical bytes are exactly the previously executed compiler admission's validated closure metadata. Ten source/control files and eleven evidence roles remained identical. All three forbidden audit counters were zero; the constructor's command list is empty and ECHILD held before and after. Evidence bytes were read once, followed by final full-nine-field stat checks; the ten source/control files were rehashed at the final boundary.

The retained compiler argument remains `CC=clang --sysroot=/work/research5-services/target-sysroot`. The closure's 3,165 construction files consist of the actual 1,701 prior files plus 1,464 completion files, with no remaining unread paths. This constructor reads the preserved inventory JSON; it does not perform a new full source-tree inventory. Current tool/link/include admission is metadata-only against the previously measured tool identities; it is not a fresh tool-byte hash or compiler-query run.

All four continuation production gates remain unbound. No production source was promoted, no recovery manifest was created, and no baseline qualifier, make, compiler query, module/media payload or guest ran. The d954 closure qualifies only this current C1 namespace. A new SSD container must establish its own live tool/environment qualification.

## 6. Independent public source and fresh build proposal

The source-chain review actually verified 38 public Git objects against historical manifest hashes. Its 30 ordered steps include 14 baseline patch applications, six baseline public file copies and three exact Makefile additions, followed by one HWEN patch and one HWEN DTS copy. The intermediate canonical nested manifests reproduce 3,269-byte `1a8788a8...` and 9,679-byte `845914d9...` identities.

This is not a numerical apply-every-patch sequence. Both differently located 0017 patches belong to the chain; 0020/0021 do not. Reusing the historical recipe entrypoints would drag in unavailable old /work inputs, so the new route needs an explicit source-only interface.

The proposed independent download is [linux-6.12.114.tar.xz](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.114.tar.xz). The [official checksum list](https://cdn.kernel.org/pub/linux/kernel/v6.x/sha256sums.asc) independently matches the historical required SHA-256, `7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3`. Reading that official list is not a PGP verification or a completed archive download.

The new construction must actually produce the full baseline inventory:

- 17,407,164 bytes, `e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31`.

After preserving that baseline and applying the exact three-path HWEN delta, it must actually produce:

- 17,407,395 bytes, `7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105`.

The independent container and work directory are proposed as `tb371fc-recovery-ssd-20261130-91bf-01` and `/tank/hot/tb371fc-recovery-ssd-20261130-91bf-01`, with a new bind at `/build-hwen-ssd-91bf`. They are not claimed to exist or qualify in this snapshot. Admission must verify actual mount/instance/available-space facts. Source, output, module staging and explicit temporary directories must be on that bind. The old C1/D1 containers and deleted old /work backing remain untouched.

The proposed fresh Kbuild generation uses a new schema, an exclusive empty O= directory and only the pinned public db7 configuration. It does not copy old output, objects, .cmd files, module trees or signing keys. Kbuild generates its new keypair under the pinned configuration; assistant-side logic never reads, copies, hashes, stats or exports a private key.

The new public certificate must differ from both old reference digests and be bound to the new Image and all 84 installed module payloads. Each installed module must pass the unchanged public signature and ABI verifiers against this generation's certificate and Module.symvers. The same release string alone cannot identify a generation. The [Linux 6.12 module-signing documentation](https://www.kernel.org/doc/html/v6.12/admin-guide/module-signing.html) describes default-key generation, install-time signing and the prohibition on stripping after signing.

The public db7 configuration does not enable CONFIG_MODULE_SIG_FORCE. A later native run must retain `module.sig_enforce=1` and observe actual behavior. Offline signatures and a DER occurrence in Image do not establish runtime enforcement. A new module generation also requires matching new media and initramfs module subsets; the missing old 2332 ext4 identity and the unfinished Fedora ancestry remain separate gates.

The exact source-chain JSON and fresh-Kbuild proposal are preserved under `ssd-proposal/`. Their prepared/unexecuted status remains explicit. A previous queued read-only seed-manifest call has no launch or cancellation proof and is not replayed; the independent public-download proposal does not assert that the old call completed.

## Remaining engineering boundary

There is still no newly qualified baseline/source pair, fresh Image/module cohort, rootfs/media generation or native display success in this snapshot. The next productive route is the independent SSD namespace followed by exact public source reconstruction and a fresh bounded Kbuild generation. The original failures and all prior admission/selfcheck results retain their original outcomes.

The retained runtime board-model DTB, the eight-second fatal grace, the separate QEMU development branch and the no-physical-device boundary are unaffected. This packet makes no umbrella-QEMU merge, emulated-hardware completion or physical-display claim.
