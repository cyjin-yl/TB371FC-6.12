# Closed qualification for the R7 native console profile

The `r7-native-console-v1` profile completed its fresh build, matching root
construction, generic VM qualification and an actual `tb371fc` QEMU console
observation on November 29, 2026. The 600-second host observation contains
three guest userspace samples spanning 61.12 seconds. The unchanged raw
receipts, logs, source/input identities and independent diagnostics are in the
[qualified native console dossier](evidence/native-console-qualified-b1eed/README.md).
Physical tablet operation, graphical output, network data transfer and full
peripheral support remain unverified.

The existing R7 construction path qualified an 84-module kernel. The native
console kernel builds four interconnect providers into the Image and installs
80 modules. Its incremental development evidence cannot satisfy the old
constructor's pinned builder, configuration and module inventory. The separate
native console construction, generic VM and second-stage contracts require a
fresh full build and a successful generic VM run using those exact inputs.
This document preserves the execution recipe and source boundaries used by
the completed observation.

## Preserved boundaries

| Property | Existing R7 profiles | Native console profile |
| --- | --- | --- |
| Installed modules | 84 | 80 |
| Builtin ICC providers | Existing configuration | `icc-bcm-voter`, `icc-rpmh`, `interconnect_qcom`, `qnoc-sm8250` |
| Input contract schema | `tb371fc-r7-second-stage-input-contract-v1` | `tb371fc-r7-native-console-input-contract-v1` |
| Generic VM receipt schema | `tb371fc-r7-generic-vm-v1` | `tb371fc-r7-native-console-generic-vm-v1` |
| Derived DT changes | Memory `reg` only | Memory `reg`, UART status, serial0 alias and stdout path |
| Maximum board observation | 120 seconds | 600 seconds |
| Read-only userspace probe | Absent | Installed before generic qualification; explicit native token required |

Historical receipts remain accepted only with their matching source generation.
In particular, the old constructor cannot qualify a current builder receipt,
even when both describe 84 modules. The native console path requires current
builder source `cca202ff01c1902274b9dd4a6bbaa502e9a16ca07abac45a8b760c372869ae22`,
a fresh certificate, matching signature and ABI receipts, and an exact module
inventory. It rejects copied old objects or private signing keys.

The 80-module path-list SHA-256 is
`99b56b0cc754b4c282de25d55c39e88d45a6526bae50b59a000d664e7e53a44f`;
the actual Kbuild `modules.builtin` must contain each newly builtin ICC
provider exactly once. The config is 223,490 bytes, SHA-256
`58e6fe28260aba83236eb5865963fad6f51dfa321414291adae75335f102cbb5`.
Installed module bytes, modes, metadata, symbol CRCs and the certificate remain
bound throughout construction and input preparation.

The native allocator, portable early SELinux bootstrap, generic VM acceptance,
full root image identity, paused loaded-byte and firmware gates, process
ownership and cleanup requirements remain mandatory. No idle or clock-ignore
bypass is allowed in the native console boot arguments.

## Exact console DT derivation

The build retains its original 126,877-byte DTB. The console launch DTB is
126,961 bytes, SHA-256
`c0df167f539e3f68d7aed019a27ac323109c276c016cf5db6ba67326c0e11e49`.
The semantic check permits exactly these changes and no other property, node,
header or reservation change:

1. `/memory@80000000/reg` receives the existing reviewed 8 GiB board ranges.
2. `/soc@0/geniqup@ac0000/serial@a90000/status` changes to `okay`.
3. `/aliases/serial0` names that UART.
4. `/chosen/stdout-path` names that UART with `:115200n8`.

The source UART must retain `qcom,geni-debug-uart` and the 0xa90000/0x4000
register range. This is a derived QEMU board input, not an assertion about
physical tablet readiness.

## Probe and immutable root

The constructor installs `native_userspace_probe.py` and its service before
collecting the runtime manifest or making either initramfs/root image. Both
files are mode 0644; Python is invoked explicitly. Their SHA-256 identities are:

- Python: `392e0d49ef9aec5d937f194c671f92b7085744827292d3c72cd59c17ef260e49`.
- Unit: `474b96da2c24a43ac4958224ffc2130e7cc03078083bef5ac38da1b1cad4aaed`.

The constructor rechecks the installed bytes, modes and wants link. The
generic wrapper and second-stage verifier bind the source files, installation
receipt and runtime manifest. Generic VM boot arguments omit
`tb371fc.native-verify=1`, so the unit is skipped there. Native console
arguments must include that token exactly once.

The guest proof hashes every runtime payload, including the exact 80 modules
and 69 firmware files, and checks eight online CPUs, a /dev/sda ext4 root with
the actual UFS sysfs ancestor, AArch64 systemd PID 1, SELinux Enforcing,
module-signature enforcement, required active services/targets and no failed
units. It samples one boot ID three times, roughly 30 guest seconds apart,
requiring at least 29 seconds between samples and 59 seconds overall. Errors
produce a failure record and nonzero exit. A login prompt alone is insufficient.

The generic VM's final root image hash is the native input hash. Do not add a
temporary account, modify the unit or edit that image after generic acceptance.
The board launcher uses a disposable snapshot. This profile does not confer
physical hardware, display, networking or firmware-selection acceptance.

## Fresh build, root construction and generic VM

Run in the admitted development container and observable tmux controller.
Use fresh output directories. The example source snapshot is independent of
any source tree already used by a running kernel build.

```sh
NATIVE_REPO=/work/r7-native-console-b1eed/source-runtime002
NATIVE_KERNEL=/work/r7-rpmh-clock-native-console-b1eed-01
NATIVE_ROOT=/work/fedora-r7-system-native-console-b1eed-02
NATIVE_PORTABLE=/work/r7-native-initramfs-cf805-01/bootstrap-build-01/build-result.json
NATIVE_R7="$NATIVE_REPO/scripts/research/system-kernel/research7-rpmh-clock"

# Only when this fresh kernel build has not already been started:
MAKEFLAGS=-j2 python3 -B "$NATIVE_R7/build_rpmh_candidate.py" \
  --repo "$NATIVE_REPO" --r5 /work/research5-services \
  --baseline /work/tianma-r6-build-ec332-01 \
  --work "$NATIVE_KERNEL" --native-console

NATIVE_BUILD_SHA=$(sha256sum "$NATIVE_KERNEL/build-result.json" | cut -d' ' -f1)
MAKEFLAGS=-j2 python3 -B "$NATIVE_R7/build_rpmh_rootfs.py" \
  --repo "$NATIVE_REPO" --kernel-work "$NATIVE_KERNEL" \
  --build-result-sha256 "$NATIVE_BUILD_SHA" --work "$NATIVE_ROOT" \
  --portable-bootstrap-build "$NATIVE_PORTABLE" --native-console

NATIVE_CONSTRUCTION_SHA=$(sha256sum "$NATIVE_ROOT/r7-construction-result.json" | cut -d' ' -f1)
MAKEFLAGS=-j2 python3 -B "$NATIVE_R7/run_rpmh_generic_vm.py" \
  --repo "$NATIVE_REPO" --work "$NATIVE_ROOT" \
  --construction-result-sha256 "$NATIVE_CONSTRUCTION_SHA" --native-console

NATIVE_GENERIC_SHA=$(sha256sum "$NATIVE_ROOT/r7-generic-vm-result.json" | cut -d' ' -f1)
```

Review the terminal receipts before staging. The build must be complete with
80 modules and explicit native console flags; the constructor must be complete;
the generic receipt must have the new schema, `passed=true`, both actual
label/verify phases and successful cleanup. Computing a receipt hash does not
convert a failed receipt into a qualified one.

## Closed bundles and launch

Stage ordinary files in two new directories; preserve module modes. The kernel
bundle contains only the four files in `KERNEL_RECEIPTS`, all eleven artifacts
under `artifacts/`, `build["modules"]`, and the three installed metadata files
under `PREFIX`. The evidence bundle contains exactly
`CONSTRUCTION_FILES | GENERIC_VM_FILES`. These sets are defined in
`scripts/research/second_stage_r7_inputs.py`. Do not point the verifier at the
entire build directory, which also contains private/build-only files.

Create a plan with exactly `kernel_bundle`, `construction_bundle`,
`kernel_load_base` (integer 2684354560), `bootargs`, and `files`.
`files` maps `qemu`, `kernel`, `dtb`, `initrd`, `config`,
`certificate` and `rootfs` to absolute ordinary-file paths. Use the new
`configs/research7-native-console-qualified.cmdline`, the exact derived DTB,
the production initramfs, and the generic VM's final image.

QEMU must separately have a qualified combined source/binary identity for the
required UART, QUP, PSCI and PMIC/GDSCR model behavior. An artifact from another
source generation or a focused diagnostic suite cannot stand in for that
qualification. The input manifest hashes the selected binary; this alone
does not prove its CI status.

```sh
NATIVE_PLAN=/absolute/path/to/native-console-plan.json
NATIVE_INPUTS=/absolute/path/to/new-native-console-inputs
NATIVE_RUN=/absolute/path/to/new-native-console-run

python3 -B "$NATIVE_REPO/scripts/research/prepare_r7_second_stage_inputs.py" \
  --plan "$NATIVE_PLAN" --out "$NATIVE_INPUTS" \
  --input-profile r7-native-console-v1 \
  --build-result-sha256 "$NATIVE_BUILD_SHA" \
  --construction-result-sha256 "$NATIVE_CONSTRUCTION_SHA" \
  --generic-vm-result-sha256 "$NATIVE_GENERIC_SHA"

NATIVE_CONTRACT_SHA=$(sha256sum "$NATIVE_INPUTS/input-contract.json" | cut -d' ' -f1)
python3 -B "$NATIVE_REPO/scripts/research/launch_second_stage.py" \
  --manifest "$NATIVE_INPUTS/input-manifest.json" --out "$NATIVE_RUN" \
  --input-profile r7-native-console-v1 \
  --input-contract "$NATIVE_INPUTS/input-contract.json" \
  --input-contract-sha256 "$NATIVE_CONTRACT_SHA" \
  --firmware-profile linux-native-reference-v2 --hyp-timer-ppi 10 \
  --psci-cpuidle-reference --run-seconds 600
```

Default observation remains zero, without issuing `cont`. The longer bound
is limited to the explicit console profile (and the existing development API);
older canonical profiles retain their 120-second bound.

Collect and reparse the raw serial proof using schema
`tb371fc-native-console-readonly-v1`. Preserve inserted kernel/audit bytes,
failed records, command/source/input hashes and actual cleanup results.
The new runtime file count must come from the constructed manifest; the older
development proof's fixed count must not be reused. Layout/controller success
and guest userspace acceptance are separate results.

## Source validation

The initial source revision passed independent review and all 260 tests in the
development container:
30 candidate guards, 28 root construction guards, 15 generic wrapper/owned
process tests, 11 actual allocator compile/execute cases, four bounded child
probe cases, and the complete 172-test second-stage suite. No tests were
skipped. The 12 changed/new code and config files were hashed before the
container run and matched its isolated source snapshot.

The six suite logs and source-bound terminal receipt are retained under
`/work/r7-native-console-b1eed/profile-gates001/`; the foreground tmux
controller `tb371fc-migration-b1eed:linux-profile-gates` exited zero.
These tests validate source contracts and failure handling. Actual build,
generic VM and board evidence must be reported from their own completed runs.

### Actual archive-mode failure and correction

The first actual construction used source commit
`a77ba6d5888e548996bb2ca5be3fb22b87c08e09` and the successful fresh 80-module
build receipt `157c9ae0d07ac0e4b86f95fb4f23b0c5401d03c7a66860df6d68f06fbfb240e7`.
On November 29 at 03:58 UTC, both original and copied root tree digests matched,
but probe installation failed before any generic VM started. The Git archive
materialized both source probe files with mode 0664; their bytes matched the
reviewed pins. The installer had passed the required destination mode 0644 to
`copy_exact`, which also requires the source mode to match. The failure receipt
and partial root remain in `root-chain001` and
`/work/fedora-r7-system-native-console-b1eed-01`; they are not qualifications.

The corrected installer reads the actual source identity, verifies its bytes
against the fixed pins again, and passes that same identity to the unchanged
strict copying helper. It then sets only the new destination to 0644 and
performs the original exact bytes/mode readback. It never changes source modes.
Real-file regressions cover 0664 and 0600 sources, unchanged source identity,
fixed destination permissions, and modified bytes both before and after the
initial pin check. Both changed-payload cases reject before creating the target.

The affected container gates passed 217 tests: 30 root construction, 15 generic
wrapper and the complete 172-test second-stage suite. The constructor, wrapper
and input-verifier source pins advanced together; the probe, service, launcher,
fresh kernel and builder identities remained unchanged. Commit
`c3ea70c1796f91cd49eb04d02c7a6f66c3efbc2f` was staged as `source-runtime002`.
The successful retry used `/work/fedora-r7-system-native-console-b1eed-02`
and `root-chain002`, preserving the failed first attempt and the already
completed fresh kernel build.

## Completed native observation

The matching chain closed 98 kernel files and 21 construction/generic evidence
files. Both actual generic VM phases completed successfully with owned
processes reaped. Its final 4 GiB root image retained SHA-256
`f644fb2d1bda90c4660171bf49420fda6ccc520dac9bdbe6cc25baa6662af8e5`
through native preparation and the read-only collector's complete rehash.
[Build/root/generic evidence](evidence/native-console-qualified-b1eed/linux-review-build-root-generic-public-summary001.json)
preserves the three receipt identities, actual phases, complete runtime
inventory, cleanup and failed attempt.

The native run used the qualified binary from QEMU PR80's original complete
CI run, with SHA-256
`56899f0c2d7c2569d7537d115b7f1181b23f25468f8ddb949b49a684c627c572`.
The explicit `linux-native-reference-v2` synthetic firmware profile and
reviewed derived debug-UART DT remain part of the scope. The launcher reached
its 600-second observation deadline, requested normal QMP quit and reaped QEMU
with exit 0, without TERM/KILL. Guest samples at 70.39, 101.02 and 131.51 seconds
span 61.12 guest seconds; they do not establish continuous service sampling
throughout the host observation.

The separately bound [userspace receipt](evidence/native-console-qualified-b1eed/native-userspace-receipt.json)
records eight online CPUs, 179 verified runtime files (80 modules, 69 firmware
files and 30 support files), the UFS-backed ext4 read/write root, systemd PID 1,
SELinux Enforcing, module-signature enforcement, required active services and
an empty failed-unit list in all three same-boot samples. It reports
`native_userspace_verified: true`. The original launcher's
`boot_completed_verified`, `userspace_verified` and `physical_boot_verified`
remain false; the prior build/generic receipts also retain their original scope.

The raw serial retains three WARNING and Call trace occurrences in two
timestamp/message classes. It has no visible AVC, but three distinct
`kauditd` suppression notices report 13, 3 and 2 callbacks; their contents are
unknown. Remote processors, USB, display and other devices have unresolved
failures or deferrals. The [independent diagnostic report](evidence/native-console-qualified-b1eed/native-console001-diagnostics-public.json)
distinguishes those observations from devices that later probed successfully.
The later PR39 tools/policy were not applied to this root. This bounded console
result does not qualify physical operation, graphical output, network data
transfer or all peripherals.
