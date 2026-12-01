# Canonical identity of the retained Fedora base

**Canonical attempt 003 passed on 2026-12-01.** Its complete 1,323,141,120-byte stream matched the fixed historical SHA-256, with empty stderr, normal exit, verified read permissions and priority, and fully reaped owned processes. The actual receipts were independently reviewed before this evidence package was prepared.

## Scope

This evidence describes one bounded identity check of the retained Fedora base in its CT102 user namespace. The operation streams a deterministic tar representation into SHA-256 and a byte counter. It does not retain the tar payload, copy a root filesystem, build media, load SELinux policy, sign an image, or boot a guest.

The expected stream is **1,323,141,120 bytes**, SHA-256 **1b3f7bd2630bd4721650dd08fd63d14fd44867cc1ee5bdf7ade8a25f28207b96**. This is a stream derived from a directory, not a claim that a pre-existing tar file was recovered.

The fixed historical recipe is [stage_r5_fedora.py at ea7c09db](https://github.com/cyjin-yl/TB371FC-6.12/blob/ea7c09db50f199425b01ad499c92f9a0e8518929/scripts/research/rootfs/stage_r5_fedora.py), 14,845 bytes / SHA-256 4a4f8ea16a154b6ef2cfcb49766412c99df5d3ca3945cfc691841f3a8060fbfb. The preparation and packaging baseline is ea7c09db. The publication commit may use a later main parent to preserve parallel work; that does not rewrite the frozen evidence.

## Preserved sequence

| Generation | Actual scope | Result |
| --- | --- | --- |
| small001 | Three fixed original receipts, source metadata, namespace and static execution closure | Passed; no canonical tar executed |
| canonical001 | Original canonical driver/controller preparation | Never executed; retained after finding that outer nice/ionice alone did not establish helper scheduling priority |
| canonical002 | Actual canonical stream with CapEff=0, explicit helper and live-tar nice 10 / BE7 | Failed on permission errors for mode-0000 etc/gshadow and etc/gshadow- |
| canonical003 | New helper with only CAP_DAC_READ_SEARCH, same original canonical stream contract | Passed: exact complete stream identity, empty stderr and normal exit |

The small001 observer receipt is 226,073 bytes / cd823632c188b8135161ce36993f04e23c976a025db5bb71e0ce13a9960533b0; its controller receipt is 29,533 bytes / 3f48227c9224dff529dcebd2ad55bf6a07d7c5aa5377acfaea3d4f136a11746e.

The canonical002 observer receipt is 477,754 bytes / 7de7ee4c26a393554daab61edc91cc5ed1f5393ed2e6bddcd30056d50429bad4; its controller receipt is 29,540 bytes / f9175d66e98fb8cb37c1b54ae8d13f046963314ca694b7fe31047636560f7fb3.

Canonical002 observed only a **61,030,400-byte prefix**, SHA-256 f9ad4edb61b34d0396357ecbc2fa9eafa19000fd5edf60f1c66df80eba5424c0. That prefix is not the complete canonical identity. Its 121-byte stderr has SHA-256 62d8a59afe782b03300836ce45940c935e85f91187726a43f3c055ff30023e2d. The existing fail-fast rule sent SIGTERM when stderr became nonempty; tar exited -15, the owned process group was empty, pidfd and ECHILD checks passed, and the helper remained exited with PID 0. No forced container stop was required.

A subsequent metadata-only read confirmed both denied files were ordinary files with mode 0000 and mapped UID/GID 0. Their contents were not read or displayed by that check. Original files, permissions, helpers and failed evidence remain intact.

## Actual canonical003 result

The [observer receipt](receipts/canonical003-observer.json.gz) is the exact original JSON, 492,556 bytes after decompression / d5d5d37d9abb569984f4b240f204a9cd78fc0094f26b57fd7a1515ebb9f97579. The [controller receipt](receipts/canonical003-controller.json.gz) is 37,405 bytes after decompression / e123dfb4f1b5c535e97f005da1136704f18b2a42f4c29de3101f61b04f08ffbe.

The tar command ran from 13:24:26.628293 to 13:42:54.233681 UTC, taking 1,107.605 seconds. It observed the exact expected byte count and hash, both stream EOFs, zero stderr bytes, exit 0, no forced signals, and no adopted descendants. Its pidfd, leader/group/all-children ECHILD checks, and empty process group all passed.

The loader-list and version probes also exited 0 with empty stderr and complete cleanup. All three original command JSON objects matched their entries in the observer receipt. Their five saved stdout/stderr files were rehashed; no canonical-stream stdout payload file was created. All six controller CLI calls and their twelve saved output files were also checked.

The actual helper finished at 13:42:55.239770936 UTC with exit 0, PID 0, no OOM and no forced container stop. A subsequent live Docker inspect matched the recorded final object, and the owned foreground tmux shell returned to its prompt.

Before/after fixed source directories, the three original receipt identities, the 16-node/30-edge execution closure, the executed driver/controller bytes, and all five bound 002 failure inputs matched. Metadata/tool reads totalled 59,941,474 bytes, below the 96 MiB budget.

Docker's original inspect records preserve one configuration representation change: HostConfig.OomKillDisable was false before execution and null afterwards. Within the recorded inspect objects, apart from State and that field, the before/final configuration objects matched. This evidence does not claim that the complete HostConfig object was byte-for-byte unchanged. The final live inspect comparison is a separate, exact final-to-final check.

## Source and namespace

The historical logical origin is /work/fedora-system-integration-v1. The actual retained source is the fixed tb371fc-build-20261123 Docker volume's fedora-system-integration-v1 directory. Each fresh helper binds that directory at /inputs/fedora-base and reads rootfs below it.

The observed CT mapping is UID/GID 0 -> 100000 for 65,536 IDs. The helper requires the same mapping as small001, and a source mount with ro and noatime. The stream is produced in this CT mapping, rather than from a PVE view with shifted numeric ownership.

The three fixed original receipts are:

| Relative path | Bytes | SHA-256 |
| --- | ---: | --- |
| fedora-system-integration.json | 26,899 | 66ac854b2bc938aed147afe0355b57fcbba856c874e9d82cec4cad663b1c87d9 |
| runtime.json | 28,679 | 10a373bfc3291aabe564c8f7af90265900763eadfe3167a7384cc4dcd596544b |
| vm-verify-01/result.json | 1,641 | 223f73b253a48995dd238575e64aad055e11f311c658aa03534b49c570095675 |

The historical VM receipt's passed / guest_gates_match / Enforcing fields describe that old run. They do not qualify the new kernel, a new root, or the physical tablet.

## Read permission and execution tools

The CT102 bounding-capability check found bit 2 available in both PID 1 and the SSH-side process. The 003 helper adds only CAP_DAC_READ_SEARCH while keeping CapDrop ALL, NoNewPrivs=1, a read-only root, no network, one CPU, 1 GiB RAM, no additional swap and 64 PIDs. Its only binds are the source read-only and its own evidence directory read-write. No DAC_OVERRIDE or SYS_ADMIN is added and no source permissions are changed.

The actual 003 helper before/after samples and live owned tar PID 9 all had exact CapEff / CapPrm / CapBnd = 0000000000000004, CapInh / CapAmb = 0, and NoNewPrivs=1. Helper and tar priority samples were nice 10 / BE7, with the tar's parent/group/session and start ticks bound to that same live process.

The observed static closure contains 16 ELF nodes and 30 dependency edges. It covers the host Python observer, tar, their interpreters and recursively named dependencies. The actual loader --list output resolved the fixed tar closure, and tar --version exited normally. This does not establish coverage of arbitrary future dlopen activity or identify the target Fedora libselinux/libsepol closure.

Scheduling remains nice 10 and I/O best-effort level 7. The helper sets and reads back its own priorities; the long tar process is separately sampled with its PID, parent, process group, session and start ticks. Short probes record inheritance without a racy short-lived-PID sampling requirement.

## Canonical command and acceptance

The command uses the fixed loader with cache disabled, an empty glibc hwcaps mask, the explicit library directory, and GNU tar options:

```text
--sort=name --format=posix
--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime
--numeric-owner --acls --selinux --xattrs --xattrs-include=*
-cf - -C /inputs/fedora-base/rootfs .
```

The fixed environment is PATH=/usr/sbin:/usr/bin:/sbin:/bin, LC_ALL=C, LANG=C and TZ=UTC. The 1,800-second tar limit, exact expected byte count, one-byte overflow probe, empty-stderr requirement and 96 MiB metadata/tool-read budget remain unchanged. The controller stays in the foreground under the existing five-slot admission mechanism.

Success requires the exact complete stream identity, both stream EOFs, normal exit 0, no forced signals, pidfd exit, reaping, ECHILD checks and an empty owned process group. It also requires unchanged fixed source-directory and receipt identities, unchanged tool bytes/full-stat/closure, and the expected final helper state. Failure preserves its observed prefix, errors, cleanup and original helper.

## Interpretation limits

The old small001 stamp implementation sampled fields separately. The canonical drivers take one lstat result per stamp. Neither implementation claims an atomic filesystem snapshot or the absence of changes in every unobserved subtree. The stated stability scope is the actual stream plus fixed source-directory/receipt and execution-tool before/after checks.

The match establishes that particular observed canonical identity. It does not recover the missing historical 4 GiB R7 ext4 image or the missing original bootstrap parent receipt. The two exact-byte bootstrap ELFs recovered in PR #58 retain their separate new recovery qualification.

A fresh full-Fedora root still needs a new recipe and explicit provenance for the sealed kernel02, signed modules, recovered bootstrap and policy payload, target runtime libraries, and its own actual boot checks. In particular, the policy.35 payload identity does not stand in for the policy version/bytes/hash actually loaded by libselinux into kernel02, or for runtime Enforcing.

## Evidence contents and independent review

The [manifest](manifest.json) pins the published ordinary files, uncompressed JSON identities, and every member of the [command archive](receipts/command-records-and-outputs.tar.gz). The [history](history.json) binds small001, the unexecuted canonical001 preparation, the real canonical002 failure, and the successful canonical003 run. Original plan documents retain their preparation-time status; the actual receipts establish the later execution results.

The source and original evidence directory remained frozen. This package was produced in a separate namespace after the 003 helper fully exited. Its compressed JSON files decompress to the exact original bytes; the bounded archive contains only relative regular UTF-8 command-record/output files from the declared allowlist. All member identities and Git blob IDs are recorded.

The package excludes the Fedora tree, the canonical tar payload, shadow/gshadow content, executable/library payloads, and unrelated host files. It contains the original source, namespace, capability, priority and lifecycle evidence needed to assess this one canonical observation. No root copy, new media build, signing, policy load or guest was performed by this admission or publication step.
