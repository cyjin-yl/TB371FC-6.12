# Exact-byte recovery of the TB371FC bootstrap ELFs

This evidence records a new recovery run completed on **2026-12-01**. It rebuilt two bootstrap executables with the original compiler commands and reproduced both previously fixed ELF hashes. The recovery was independently checked after the helper exited.

| Executable | Bytes | SHA-256 |
| --- | ---: | --- |
| early-init | 73,176 | f47926f16dd2be78d252e43d3cc71d60ad820363e232dbae7f33a1a596073223 |
| init.tmpfs-wait | 71,872 | 3fcc8b94529b20814d6cc0a598bd7462a091fa6fe66f471af94f044fa146ee4e |

Both outputs have mode 0755, AArch64 ELF machine 183, interpreter /lib/ld-linux-aarch64.so.1, and DT_NEEDED entries libc.so.6 and ld-linux-aarch64.so.1. The executable bytes are **not distributed in this evidence bundle**.

## Qualification boundary

The [new acceptance receipt](seal004.json) has recovery_accepted=true. This means the two output identities, the observed reconstruction inputs, the ordinary-copy closure, process cleanup and the before/after source checks passed in this run.

The original parent receipt remains missing: **14,521 bytes**, SHA-256 **96745c89f9544413e9d8ada149d06f72f8f5477f4a3041d0722b75e1d2f70a8b**. No historical receipt, timestamp or kernel qualification was recreated. The receipt keeps original_parent_receipt_recovered=false, kernel_qualification_inherited=false, guest_executed=false and physical_hardware_validated=false.

This does not recover a complete Fedora root, accept a media-generation recipe, prove signed-module boot, or establish physical tablet behavior. A subsequent full-root generation needs its own explicit input mapping, provenance and qualification. Existing recipes, qualifiers, mappers, kernels and QEMU models are unchanged by this publication.

## Observed reconstruction

The source C1 container was already stopped after the host restart. It was not restarted. The recovery read only three explicitly identified Docker overlay layers, with the selected paths limited to the cross compiler, binutils, their native ELF dependencies, the target libraries and two header trees. The original layer files and the 117.5 MB copied tool closure are not included here.

The host-side planner required root in the initial user namespace with observable trusted extended attributes. It resolved source aliases within the bounded closure. Directory opaque=y hides lower directories at that same path; unknown overlay semantics, other opaque values, redirects, metacopy, nonempty origin handles and file capabilities remained rejected. Missing compiler specs and include-fixed were also checked explicitly.

The helper had one CPU, 2 GiB memory, 64 process slots, no network, a read-only container root, only SYS_CHROOT capability, three read-only source binds and a fresh output bind. Docker's inspected configuration normalized the capability to CAP_SYS_CHROOT and the three binds beneath its data root to rslave. The output bind was rprivate. These are the captured configuration fields; runtime propagation behavior was not separately measured.

The copied closure comprised **1,559 unique source files**, **1,583 ordinary destination files**, and **117,505,184 destination bytes**. Source aliases were flattened into ordinary copies, not links. The helper opened sources and their ancestors with O_NOFOLLOW, checked the original metadata and UID/GID mapping, hashed every source before and after the run, and independently checked every copied file. The original GCC, cc1 and readelf pins remained mandatory.

Six public source files were fixed at repository commit [d46c87844519738eea80080169de460f3eface18](https://github.com/cyjin-yl/TB371FC-6.12/tree/d46c87844519738eea80080169de460f3eface18). The [source preparation receipt](source-preparation001.json) gives their exact paths, sizes and hashes. It records only the derivation functions that were actually called; it does not claim execution or qualification of the old guarded builder.

Seven libselinux headers came from the fixed [Fedora libselinux-devel-3.11-5.fc45.aarch64 RPM](https://kojipkgs.fedoraproject.org/packages/libselinux/3.11/5.fc45/aarch64/libselinux-devel-3.11-5.fc45.aarch64.rpm): **128,120 bytes**, SHA-256 **60383ef415eee73f0f2cad12e81010f6a6c2bf810dfed7b3c61f585ea772e6da**. Every extracted header retained its fixed hash.

The derived C inputs were:

- early_init.c: 26,129 bytes, SHA-256 f46059e485644eeca031d51c55ad278f3983641679af14839b6e48e645ccc01d.
- wait_and_exec.c: 7,669 bytes, SHA-256 c4b6e18e6bd6d8db2ccd59f76701d5a9586d4a61547e8062d5904708888118ab.

The original /work/continue-91bf-linux/early-suppliers-display01 paths existed only inside the new private chroot. The exact compiler argv and required environment are in [reconstruction-inputs001.json](reconstruction-inputs001.json), including SOURCE_DATE_EPOCH=1795392000 and LC_ALL=C. No host or C2 compatibility path was installed.

## Execution and final checks

The helper started at 11:50:59.834924486 UTC and exited normally at 11:54:40.995440587 UTC. The controller completed at 11:54:44.527727 UTC. Seven real compiler/readelf commands and nine Docker control commands exited 0 and were reaped with ECHILD and empty owned process groups. No forced signals were needed. The stopped source container retained its exact identity, state and layer metadata.

A fresh privileged host scan ran from 11:56:23.700219 to 11:56:34.326104 UTC. All **3,494 source/ancestor/negative-lookup metadata records** matched the earlier plan. The before/after source-content receipts were also byte-identical: **1,805,510 bytes**, SHA-256 **cc602adf79db3b432e1b983afd13bbe450b7675d8787fe8a7a30c0a27b99c225**.

Sealer004 ran from 11:57:34.414011 to 11:57:37.017678 UTC. It rechecked every copied file, both ELF pins and modes, the real command outputs and cleanup, the source/script identities, and the complete nanosecond UTC ordering:

before plan finished <= controller started <= helper started <= helper finished <= controller finished <= after plan started <= after plan finished <= sealer started.

The final receipt is **7,835 bytes**, SHA-256 **c80c1ace3e5285734e3d74c44da9a666901af55de1ce202a1cfe744d65f3aacf**. Independent readback also rehashed all 1,583 copies and parsed each output ELF's machine, interpreter and dynamic dependencies.

## Preserved failures

[Failure history](failure-history.json) retains the failed attempts as failures:

1. Planner001 rejected an observed opaque directory before selecting or copying files.
2. Planner002 rejected the compiler plugin's resolved canonical path outside its then-declared closure. The later plan added that exact already-observed compiler dependency; it did not broaden the copy into the whole source root.
3. Controller002 created its helper but rejected Docker's normalized capability/propagation fields before any start command. The helper remained created with PID 0 and never executed the copy driver. Controller003 corrected only those exact observed configuration checks and used a new helper name.

The original failed receipts, their executed source versions, and command text outputs are retained in the compressed evidence. Earlier unused copy/sealer/cleanup-test drafts are explicitly recorded as not run. No failed attempt was overwritten or relabeled as successful.

## Bundle layout and audit

[manifest.json](manifest.json) pins every other published file by bytes, SHA-256 and Git blob ID. It also pins every decompressed JSON payload and every ordinary text archive member.

- sources/: the six exact final recovery scripts that were executed.
- receipts/*.json.gz: complete original JSON bytes, with fixed gzip metadata.
- receipts/source-content-identical001.json.gz: one payload representing the two independently produced, byte-identical before/after source-content receipts.
- receipts/command-output-and-failure-sources001.tar.gz: ordinary text members only, including actual compiler/readelf and Docker stdout/stderr, the original failed planners, and their executed source versions.

The scripts retain their concrete paths, exclusive-output requirements and original pins. They are archived executed sources for audit, not a general-purpose installer or an instruction to rerun an already consumed output path. The publication adds evidence only; no recovery command or guest is rerun to create this bundle.

Primary semantics used during review: [Linux OverlayFS whiteouts and opaque directories](https://docs.kernel.org/filesystems/overlayfs.html#whiteouts-and-opaque-directories), [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/), and [Moby's daemon-root propagation handling](https://github.com/moby/moby/blob/master/daemon/oci_linux.go).
