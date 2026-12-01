# Fresh kernel02 and minimal diagnostic initrd

## Current result

A new kernel and 84 newly signed modules were actually produced in C2 on
2026-12-01. The kernel producer and its bounded outer controller completed all
14 phases, including offline signature and ABI checks. The minimal03 producer
then compiled a new static AArch64 PID1, executed its four SHA-256 self-tests
under QEMU user mode, and constructed a new deterministic initramfs.

The system-guest diagnostic is still pending. The first attempt was rejected
before QEMU because the original live-tool metadata contract detected a C2
restart. After a separately qualified restart consumer was prepared, the second
attempt launched the fixed PR111 QEMU binary, which exited before QMP connected:
its global CPU list contains `cortex-a77`, but its `virt` machine's CPU allowlist
does not. The original CPU selection, guest timeout, failure receipts, and
original qualifier remain unchanged.

| Scope | Observed result |
|---|---|
| New kernel02 | Producer and outer passed; all 14 commands exited zero and were reaped |
| New module cohort | Exactly 84 payloads; signatures and imported symbol CRCs verified offline |
| New signing identity | New public certificate embedded in the new Image; private key was not read by these consumers |
| Minimal03 | New static PID1 and new cpio/gzip; four real AArch64 SHA-256 self-tests passed |
| Runtime DT | Exact previously recovered HWEN DT `80e2d71e...`; the kernel's diagnostic DT is a different artifact |
| QEMU runtime preparation | Actual explicit-loader closure, version, machine and CPU help checked for the separate binaries |
| Virt01 | Rejected by the original live metadata predicate; no QEMU child |
| Virt02 | QEMU child exited 1 because `virt` rejects `cortex-a77`; serial empty, QMP not established, child reaped and owned group empty |
| Guest signature enforcement | Not yet verified by a system guest |
| Native board suppliers / platform probe | Not executed / not verified |
| Fedora, SELinux runtime, display, physical tablet | No acceptance claimed |

The original build belongs to the #50 development/source02/kernel02 profile.
The later merge of #50 into main did not recompile these payloads. This
publication is based on main `08279ba731cacbea59d97f0800abd1f40704b26d`,
tree `6e776feeb8e6b2b9669c33906433e6508d0ba62c`; that base adds the independent
policy recovery evidence to the previously reviewed tree. It does not change
the source inventory or signing identity of this build.

## Exact produced inputs

| Payload | Bytes | SHA-256 |
|---|---:|---|
| Kernel build receipt | 95,061 | `ff6849bfb537b9037d268616b7aabcea254bbd9ca10672068e1e7f1a57a61d68` |
| Image | 41,236,488 | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Public signing certificate | 1,324 | `cd8a0190a2bbb8f8ca6a7721d97a97be6650ae1b8875a4571b83ef792cc6a68b` |
| Candidate source inventory | 17,407,395 | `7a6c83e1e86291a0377a0cf6d5d9725a97fa0221d4c96c957bb4d6c8a50a6105` |
| Retained baseline inventory | 17,407,164 | `e53f5933bb470b3388da103dd3e4af25ed50d0389425dcda4c7f12e27e3dea31` |
| Minimal03 receipt | 145,827 | `de7b6850084c5643be192823ce587751e80dcaffe456f5221134bd4724d3fb61` |
| Static AArch64 PID1 | 27,008 | `62b95aad5fb6dd63d6ef01051c839240f4fe27269ef5ab4686160c86afd0fa61` |
| Uncompressed initramfs | 11,243,008 | `5fa68a8b8a3227ea9db4b3145afd7369a7014bdf3d7460f21c6d4e3b6a99a0fb` |
| Gzip initramfs | 2,808,624 | `8f4a2816ca6129095229191af160a3ded9f6e6df81137567fdcdfc55c45fc06c` |
| External HWEN runtime DT | 127,416 | `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Kernel-produced diagnostic DT | 127,320 | `6739976f03cb2969283f185be821f611c5e6c0714bd1673fd0839374ad68116d` |

The complete module list, per-payload hash, public signer, signature verifier
result, ABI result and all phase evidence are retained in the public evidence
archive. The original Image, full modules and initramfs remain at their
recorded SSD paths; this source/evidence change does not replace those files.

Inside the original C2 bind, `B=/build-hwen-ssd-91bf`:

- Image: `B/kernel-build02-1c9330/artifacts/Image`
- Signed modules: `B/kernel-build02-1c9330/staging/lib/modules/6.12.114-tb371fc-research7-rpmh-clock/`
- Public certificate: `B/kernel-build02-1c9330/artifacts/signing-cert.der`
- Minimal initrd: `B/fresh-minimal-initrd-03-1c9330/initramfs.cpio.gz`
- Runtime DT: `B/minimal-inputs03-1c9330/runtime-dt/board-model-geni-console-rpmh-cx-hwen-v1.dtb`

## Minimal producer and guest contract

`build_fresh_minimal_initrd.py` reuses the fixed v2 consumer's original fresh
kernel qualifier. It hashes all 84 signed modules, checks that `modules.dep`
agrees with the signed ELF module names/dependencies, and computes the early
supplier closure. Kbuild's hyphenated object dependency tokens are normalized
to the underscore form of module names; normalized duplicates are rejected.
The unsigned negative sample is a separately named derivative of the new
autofs4 payload, removing only its appended PKCS#7 signature and fixed trailer.

`fresh_minimal_init.c` is freestanding and static. It requires PID 1, mounts
devtmpfs/proc/sysfs, checks the exact kernel release and expected machine,
requires the explicit diagnostic command-line opt-in, and reads
`/sys/module/module/parameters/sig_enforce`. It checks the hashes of all 84
payloads before module insertion. The unsigned autofs4 negative case must
return `-EKEYREJECTED` (`-129`), and the signed payload must load successfully
and report `/sys/module/autofs4/initstate` as live.

On the board profile it loads the topologically ordered dependency closure for
the RPMh regulator, SM8250 interconnect and display clock supplier modules.
A successful insertion marker would establish that these module loads
succeeded. It would not establish that a specific platform device probed, or
that clocks, power, panel or backlight worked.

The PID1 writes a machine-specific terminal marker and waits. It contains no
poweroff/reboot request. The owning host runner uses QMP to terminate its own
QEMU process, waits for that child and verifies an empty owned process group.
A terminal marker by itself cannot satisfy the ordered nine-phase ledger.

The original runner `run_fresh_minimal_guest.py` is preserved byte-for-byte.
Both runners use the already reviewed v2 `MediaRunner` for subprocess ownership,
bounded output, timeout and reaping. The restart variant changes only the
qualification entry point and result schema; QMP, marker, resource and process
ownership behavior are identical.

## Explicit C2 restart consumption

C2 and the media dev container exited at 09:45 UTC without an OOM flag. Their
same container IDs, immutable image ID, original bind mounts, read-only roots
and original memory/no-swap limits were restored. No source, kernel, signing
key or initrd was rebuilt for this restart.

The original qualifier correctly rejected the current tools. The three
canonical executables, the existing `ld.lld` symlink, and both compiler
include directories retained their inode, mode, link count, ownership, size,
mtime and ctime. Their filesystem device number changed from exactly 171 to
exactly 236. All three executable content hashes matched their original pins.

`qualify_restarted_kernel.py` introduces a separate sealed-kernel consumption
schema. It does not modify or monkeypatch the original qualifier, rewrite any
old receipt, or report that the historical live-tool predicate now passed.
It reuses the original pure source/tool/provision validators, signature/ABI
artifact validator and bounded outer validator, while rehashing the original
public inputs, Image, certificate and all installed module payloads.

The new predicate admits only the observed 171-to-236 transition. Every other
stat field, byte identity and symlink target remains exact. It binds the current
container ID, image ID, sole SSD bind, read-only root, memory policy, PID 18169,
start tick 140505 and exact StartedAt. The host observation names both boot-ID
namespaces and collection paths:

- CT102 observer: `/proc/sys/kernel/random/boot_id`
- C2 view, observed from CT102: `/proc/18169/root/proc/sys/kernel/random/boot_id`

The first host snapshot used the CT102 boot ID for the live C2 comparison and
was rejected by preflight01. Snapshot03 explicitly records the distinct
`host_boot_id` and `container_boot_id` fields and their paths. Preflight02
passed, including hashes and complete metadata for 13 actual mapped Python
interpreter/DSO files. This describes the files actually mapped by the
consumer; it makes no claim about future dlopen/plugin activity.

The restart runner calls this whole predicate before and after the guest and
requires identical returned epoch, tool, interpreter/DSO, historical receipt
and public payload bindings. All individually tracked input files also retain
their full stat and hash comparisons. A later restart needs a new explicit
profile; it cannot pass by choosing an arbitrary replacement device number.

## Separate QEMU artifacts and the remaining blocker

The PR111 board artifact and A77 probe artifact are different binaries:

| Artifact | Binary SHA-256 | Registered machine scope |
|---|---|---|
| Board artifact 15463714417 | `e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8` | TB371FC board and GMU harness; no virt |
| A77 artifact 15464244955 | `8968972aa783bb0c13ebc176097eb2969fe4c711f7484a98e132e74f31b282bc` | virt; no TB371FC board |

Both portable bundles contain ordinary copies and an explicitly selected
loader/library directory. The C2 preparation executed the actual loader
closure and help commands; it did not install packages or change C2 mounts.
The A77 preparation demonstrated global CPU registration, not the compatibility
of that CPU with each machine's separate whitelist.

Virt02 used `-M virt,gic-version=3 -cpu cortex-a77`, 1 GiB RAM and two vCPUs,
with `-S` and the pinned new Image/initrd. QEMU exited 1 with:

> Invalid CPU model: cortex-a77

Its valid-model list omitted A77. Serial output was empty and QMP never
connected, so this is a QEMU machine configuration failure before guest
execution. Increasing the QMP deadline would not address it. The complete
stderr, argv, resource observation and cleanup receipt are retained. The next
QEMU generation must prove the actual virt/A77 pair, then the same kernel
diagnostic can continue. Native board testing remains after the virt gate.

## Regression and evidence coverage

The actual dev-container tests include 21 minimal producer cases, eight
original ledger cases, 15 restart-consumer cases, and eight restart ledger
cases. The restart suite rejects all non-device metadata changes, other device
numbers, identity/image/mount/resource changes, a second restart, boot-ID
namespace substitution, byte mutation, hardlinks, symlink substitution,
same-byte rename replacement and input growth during reading. File fixtures
are retained. CI runs these parsing/validation suites; CI does not claim a
kernel build, a QEMU system guest, or physical hardware acceptance.

Evidence is in
`docs/research/2026-12-01/evidence/fresh-kernel-minimal/`.
Its manifest lists every exact archive member, size and SHA-256. The archive
contains original receipt/log bytes, including failed minimal01/minimal02,
preflight01, virt01 and virt02 generations. It includes the public certificate
and the compiled static PID1; it does not include a private signing key.
