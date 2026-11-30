# R7 RPMh clock and explicit model page-table candidate

The retained R7 kernel now executes through early device initialization and
enters `/init.tmpfs` in the board model. The November 29 follow-up enables the
PSCI PM-domain provider required by the unchanged native DT: `apps_rsc`
depends on the PSCI cluster domain, and its absent provider caused persistent
`-EPROBE_DEFER` before RPMh children could be created. Command DB itself had
already probed successfully. This configuration repair does not claim a new
board boot or physical pass; its fresh kernel and matched userspace need their
own runtime qualification.

Earlier construction timeouts and the 256-page allocator failure remain in
the [build 02 report](../../../../docs/research/2026-11-27/r7-build02-regression-timeout.md)
and [early mapping report](../../../../docs/research/2026-11-27/early-page-table-pool-attempt04.md).
The existing bounded tool probes, process cleanup and build limits are retained.

## Configuration and source lineage

`system.config` is a new profile fragment. Apply it to the complete qualified
R6 config, not to `defconfig`. It changes exactly seven resolved symbols:

- `CONFIG_LOCALVERSION`: `-tb371fc-research6-tianma-off` to
  `-tb371fc-research7-rpmh-clock`.
- `CONFIG_QCOM_CLK_RPMH`: `n` to `y`.
- `CONFIG_ARM_PSCI_CPUIDLE` and `CONFIG_ARM_PSCI_CPUIDLE_DOMAIN`: `n` to `y`.
- Kconfig-selected `CONFIG_CPU_IDLE_MULTIPLE_DRIVERS`,
  `CONFIG_DT_IDLE_STATES` and `CONFIG_DT_IDLE_GENPD`: `n` to `y`.


Linux 6.12.114's RPMh clock option depends on `CONFIG_QCOM_RPMH`, which is
already built in. `CONFIG_COMMON_CLK_QCOM` and `CONFIG_QCOM_COMMAND_DB` are also
already built in. These clock and PSCI providers are built in; the module selections and security
settings remain unchanged.

The source baseline is the completed R6 candidate at
`/work/tianma-r6-build-ec332-01/linux`. It already contains the qualified Tianma
OFF-sequence repair. Copy that source into a new work directory and use a new
Kbuild output directory. Do not copy the R6 output, modules or signing key.
The new candidate applies the reviewed
`0023-arm64-tb371fc-explicit-memblock-page-tables.patch` only to
`arch/arm64/mm/mmu.c`. Complete source inventories bind both the unchanged
R6 baseline and the patched candidate, including file modes. No other new
kernel source change is accepted.

The frozen R5 recipe at
`scripts/research/system-kernel/research5-services/recipe-v1/` and the executed
R6 builder `scripts/research/display/build_tianma_candidate.py` are retained
inputs. The existing Tianma CI checks their recorded source identities. This
proposal adds a new profile and does not change either executed recipe.

| Input or expectation | SHA256 |
| --- | --- |
| R6 complete config, 223397 bytes | `5a8ec0c9e1c8eccb10fd12f25a05268b0d739f8bc77d9536a9e664f24bae0e72` |
| R6 patched panel source, 76971 bytes | `9bc1c7fb376af05823bc933bbd730f0dcdc45807da383dc47e266509f75ed149` |
| Unchanged native board DTB, 126877 bytes | `af80b06f38b73ea42cb669a2897721ba7ecc5a99a8aa3d6d9c1e9ba132597730` |
| Expected R7 resolved config, 223490 bytes | `cd721e940ae899b57296af7370615a1b135947cde2eb943818d001dab9556f7f` |

The expected R7 configuration was checked with the actual 6.12.114 Kconfig
and Clang 19 toolchain in a fresh output directory. Relative to the preceding
R7 config, exactly the five PSCI and selected domain symbols above change.
The builder still requires byte-identical `olddefconfig` output and rejects
any additional configuration change.

This also exposes a separate firmware contract: the native DT uses extended
PSCI suspend states (`0x40000004` and `0x4100c244`). The current QEMU PSCI
implementation advertises the original format and does not implement
`SET_SUSPEND_MODE`. Enabling the kernel provider alone cannot establish
model CPU-domain initialization or suspend/resume support. Keep the native
DT relationships and report this model limitation separately.

## Native DisplayPort supplier profile

The unchanged native DT requires a complete Type-C supplier graph before the
MSM DisplayPort component can register. The DP bridge chain traverses the QMP
combo PHY, NB7VPQ904M retimer and PM8150B Type-C connector. Missing downstream
bridges return `-EPROBE_DEFER` before `component_add()`, so this can block the
shared MSM DRM device, including the internal DSI panel.

Use the explicit `--native-display` build option to apply
`native-display.config` after `system.config`. It builds the following
providers into the kernel and retains the original DT graph:

| Configuration | Native dependency |
| --- | --- |
| `TYPEC_TCPM` | Type-C and Power Delivery port manager |
| `TYPEC_QCOM_PMIC` | PM8150B port/PD PHY and terminal HPD bridge registration |
| `REGULATOR_QCOM_USB_VBUS` | PM8150B `vdd-vbus-supply` requested before TCPM registration |
| `TYPEC_MUX_NB7VPQ904M` | Connector retimer/orientation switch and intermediate AUX bridge |
| `TYPEC_MUX_FSA4480` | Connector port 2 mode/orientation switch required by Type-C registration |
| `TYPEC_DP_ALTMODE` | Native connector's DisplayPort alternate mode |
| `DRM_AUX_HPD_BRIDGE` | Selected by `TYPEC_QCOM_PMIC` through the existing DRM/OF configuration |

The fragment explicitly requests the first six symbols. Linux 6.12.114 Kconfig
selects the HPD bridge. Existing `TYPEC`, `DRM`, `DRM_BRIDGE`, `DRM_AUX_BRIDGE`,
`I2C`, `REGMAP_I2C`, `SPMI`, `USB_ROLE_SWITCH` and `POWER_SUPPLY` providers are
already enabled. `REGULATOR_QCOM_RPMH=m` remains available through the paired
supplier initramfs; this option does not change that existing module policy.

This option is independent of `--native-console`. The actual 6.12.114
`merge_config.sh -m` / `olddefconfig` output was resolved for both combinations:

| Profile | Resolved config SHA256, 223595 bytes |
| --- | --- |
| `--native-display` | `db7c3c966f87f03a21664282ec2dd284ec53a2d8c5612df97b3e3090e1109381` |
| `--native-display --native-console` | `cb51c1ccbe9a40259e457ffa555ca8c224025a9a57df0817aac4ee4cb114dae4` |

Exactly seven additional symbols change from disabled to built in. Kconfig
also emits disabled entries for newly visible TCPCI, FUSB302 and NVIDIA menus.
The builder requires the complete resolved configuration to match byte for
byte, records the selected profile and fragment, and checks all seven expected
paths in the generated `modules.builtin`. Since these were previously disabled,
the loadable module path set stays at 84, or 80 with `--native-console`. The
existing module signing, symbol CRC, BTF and source-identity checks still apply.
The default and console-only configuration hashes remain unchanged.

For a fresh admitted construction, add `--native-display` to the builder
invocation below and choose a new `/work/r7-rpmh-clock-*` output. A resulting
Image still needs its newly rebuilt, signed modules and separately qualified
root/initramfs. The retained R7 Image and existing runtime receipts do not gain
these providers retroactively.

The source dependencies are in `drivers/usb/typec/tcpm/Kconfig`,
`drivers/usb/typec/mux/Kconfig`, `drivers/usb/typec/altmodes/Kconfig`,
`drivers/regulator/Kconfig`, and `drivers/gpu/drm/bridge/Kconfig`.
`qcom_pmic_typec_port_probe()` requests VBUS, `typec_register_port()` acquires
switch/mux/retimer providers, and `qcom_pmic_typec_probe()` adds the HPD bridge
after TCPM, port and PD PHY startup. Compiling these drivers establishes the
software dependency closure; actual I2C/SPMI transactions, interrupts and DP
link behavior remain runtime requirements.

A bounded ARM64 Kbuild check compiled all ten translation units belonging to
these seven drivers with the resolved display profile, Clang 19.1.7 and `-j2`.
It checked the AArch64 relocatable ELF headers, archive membership and each
Kbuild module identity. The targeted build completed with exit status 0 in
131.15 seconds. It did not build a complete Image or execute a guest. From a
fresh output containing the resolved configuration, the affected targets are:

```bash
make -C "$LINUX_SOURCE" O="$CHECK_OUT" ARCH=arm64 LLVM=1 \
  "CC=clang --sysroot=$R5_ROOT/target-sysroot" -j2 \
  drivers/usb/typec/tcpm/ drivers/usb/typec/mux/ \
  drivers/usb/typec/altmodes/ \
  drivers/gpu/drm/bridge/aux-hpd-bridge.o \
  drivers/regulator/qcom_usb_vbus-regulator.o
```

The ordinary configuration/ABI regression now has 32 passing cases, including
both display-profile combinations and rejection of non-boolean selectors.

## Guarded construction

`build_rpmh_candidate.py` implements the recipe below. Run it inside the
established `tb371fc-build-ssd-20261123` container through the unchanged host
admission guard, with a fresh work directory and `MAKEFLAGS=-j2`:

```bash
python3 -B "$R7_REPO/scripts/research/system-kernel/research7-rpmh-clock/build_rpmh_candidate.py" \
  --repo "$R7_REPO" --r5 /work/research5-services \
  --baseline /work/tianma-r6-build-ec332-01 \
  --work /work/r7-rpmh-clock-psci-domain-cf805-01
```

The helper rechecks the published R6 build and signature receipts and every
retained payload; compares the complete R6 source inventory with R5, permitting
only the byte-pinned Tianma repair. It copies that source into a fresh
output, applies the byte-pinned MMU patch, and requires exactly that one
additional source delta before creating the new module artifacts. It requires the exact toolchain and full
resolved configuration, then builds and installs all 84 modules with a new
signing certificate. Actual command output appears in the caller's pane and
per-command logs. Signal cancellation stops and reaps the owned command group;
the outer host driver must retain admission until container ownership is
resolved. A `build-result.json` terminal receipt preserves success or failure.

After the existing cryptographic signature verifier,
`verify_module_abi.py` checks the exact module path set, release/profile
vermagic, each recorded imported symbol CRC and every undefined strong import,
retained BTF sections with bounded nonoverlapping header ranges, and absence
of DWARF debug sections. This does not semantically validate every BTF type or
load any module. The focused positive and negative cases run with:

```bash
python3 -B -O "$R7_REPO/scripts/research/system-kernel/research7-rpmh-clock/test_rpmh_candidate.py"
```

The ABI verifier was also replayed read-only against all 84 retained R6 modules:
4,308 versioned imports matched the retained `Module.symvers`. This is a check
of the verifier against existing R6 artifacts; R7 still needs its own completed
build and qualification receipts.

## Native and explicit board-model allocators

The native workaround retains page tables in permanent kernel BSS. With the
current 4 KiB granule and full read-only-data protection, the owner's 8 GiB
RAM address span needs thousands of PTE pages. Patch 0023 now derives a
4110-page budget covering every live table level and unaligned endpoints.
The [native budget report](../../../../docs/research/2026-11-29/native-page-table-budget.md)
records the calculation and its limits. The checked exhaustion path remains.

R7 retains `tb371fc.early_pgtable=memblock` for an explicit allocator
diagnostic. The `r7-rpmh-v1` contract accepts either the default allocator or
one canonical diagnostic option, and rejects duplicate, aliased or conflicting
values. The separate `r7-native-embedded-v1` profile requires the default
embedded allocator and rejects every override.
Generic `virt` retains its original command line and allocator branch.
Neither mode establishes DMA quiescence or native boot acceptance.

The executable recipe is `build_rpmh_candidate.py`; the invocation above is
the supported entry. Its receipts preserve the exact source patch, original
and patched MMU identities, complete candidate source inventory, command
arguments and bounded toolchain probes. It runs the MMU regression against
the actual copied source before Kbuild. The harness permits 300 seconds for
each host compilation and 30 seconds for each C case; the 1200-second
enclosing command also allows startup and setup time. The fixture-only patch command remains bounded at 30 seconds.
Each validation, compilation and case step emits flushed progress with
elapsed time and useful bounded diagnostics on failure. The current patch, complete source and extracted allocator are byte-pinned. The enclosing command still
uses the existing owned-process cleanup, and the original 10800-second
builder and 11000-second host limits are unchanged. It then derives the full config,
builds Image and all modules, builds the unchanged native DTB, installs with
`INSTALL_MOD_STRIP=1`, and performs the signature and ABI checks below.
The retained R5 and R6 recipes are never edited or replayed in place.

## Required resulting evidence

Require release `6.12.114-tb371fc-research7-rpmh-clock`; the expected complete
config; the same native DTB; and exactly the R6 set of 84 module-relative paths
under the new release. Rebuild all modules. The existing signature-verifier
command checks AArch64 ELF, module count and CMS signatures using the new public
certificate. The complementary ABI verifier then checks vermagic, imported
symbol CRCs, retained BTF sections and stripped DWARF data. These remain offline
checks; a later runtime must establish actual module loading and enforcement.
`INSTALL_MOD_STRIP=1` performs debug stripping before Kbuild signs the installed
modules. Check that the generated certificate differs from R5 and R6 and that
retained source/config/certificate identities are unchanged afterward.

Preserve `CONFIG_MODULE_SIG_ALL=y`, SHA-512, the default newly generated
`certs/signing_key.pem`, `CONFIG_MODVERSIONS=y`, SELinux, and the remaining
security settings. The inherited `CONFIG_MODULE_SIG_FORCE=n` still requires
exactly one effective `module.sig_enforce=1` and later runtime readback; a
successful build/signature check does not establish runtime enforcement.

The native UART node remains disabled, and the native DT/pinmux is unchanged.
This profile does not provide firmware-owned Command DB, SMEM or AOSS state.
The simulator's default-off RPMh profile remains a separate observed model
boundary; enabling this driver alone cannot establish a working RPMh handoff.

R7 artifacts need their own kernel/module/root/initramfs qualification and
release/identity contract. The existing R5 launcher pins R5 inputs and must
continue rejecting an R7 substitution until that separate contract is reviewed.

## Sources

- Linux repository main inspected at `50531b5cfe959541bc6c4b89bedbbbe85318e5d7`.
- `docs/research/2026-11-26/tianma-r6-build.md` and its retained build/config/
  signature receipts.
- `scripts/research/display/build_tianma_candidate.py`: actual R6 build steps,
  new-key policy, exact config guard and 84-module installation.
- `scripts/research/system-kernel/research5-services/recipe-v1/build_system.py`:
  the existing `merge_config.sh -m` plus `olddefconfig` configuration workflow.
- Upstream Linux `v6.12.114`, `drivers/clk/qcom/Kconfig`, `QCOM_CLK_RPMH`.

Use a new work directory and an exact reviewed source revision for every
construction attempt. Preserve failed terminal receipts and inspect actual
completion and cleanup before starting a successor.


## Native early-init launch contract

The production tmpfs entry requires exactly one `selinux=1`,
`enforcing=1`, `rdinit=/init.tmpfs`, `rd.tb371fc.early-selinux=1`,
and `rd.tb371fc.tmpfs-root=1`. This kernel disables KASLR at build time;
a bare `nokaslr` is forwarded to PID 1 and violates its no-arguments entry
contract. The embedded page-table pool is the default; the separate
`tb371fc.early_pgtable=memblock` diagnostic selection remains explicit.

The frozen V4 early loader requires the generic-virt audit observation option.
It remains useful for generic validation and paused/early board diagnostics,
but cannot start board-model userspace. For board-model userspace, build the existing loader recipe with
`--audit-printk-optional` and pass its build receipt to the existing root
constructor with `--portable-bootstrap-build /work/.../build-result.json`.
The reviewed portable loader uses the same policy, relabeling path and cleanup
waiter. With no audit observation option it leaves printk/audit settings at
their kernel defaults. An explicit option still requires `linux,dummy-virt`
and the original readback checks. Never add that compatible to a board DT.

The constructor binds the exact portable helper and adapts only its archive
identity and diagnostic marker in the derived recipe. Generic-virt validation
still requires the audit option, interval zero, full warning checks and its
usual real guest results. The second-stage consumer verifies the declared
constructor/recipe binding and selects the matching exact helper and observer
identities. Generic-virt success remains separate from board-model execution
and physical-device acceptance.

The initial console must also exist before the shell entry executes. An
explicit `console=tty0` fallback can supply the built-in VT console during a
model diagnostic while the GENI UART waits for providers. It does not prove
display output or UART readiness. Enabling the model's UART DT node/alias is a
separate diagnostic DT change; the physical DT is retained unchanged.

## Transient verification cleanup

The R7 recipe rereads a transient unit's `LoadState` after `systemctl stop`.
A nonzero stop result is accepted only when that fresh read proves the unit is
already `not-found`: `systemd-run --collect` can unload a successful unit
between the initial query and the stop request. A still-loaded unit after a
failed stop remains a failure. The existing final four-second collection wait
still requires `not-found`; the state queries retain their separate timeouts.
This cleanup cannot convert a preceding protocol or worker failure to success.
The frozen V9 protocol and receipts from earlier attempts remain unchanged.

## Historical fde0 shared-deadline candidate after CF805-02

The corrected-GC root reached three complete transient observations, then the
restricted proc-read manager query hit its independent 1.5-second timeout. The
full failure receipt remains failed (`ead1b8b50c7761ed4635afa996fc18bdaca4a455038bd6774b5bfabbf59a23b0`);
its formal verify had zero values in all eleven warning/audit counters. The
worker's 8-second runtime limit fired later during cleanup, not before the
initial query exception. No complete restricted-proc observation is claimed.

The historical `fde0e63a` candidate used the remaining time before the earlier
of the existing READY qualification deadline and whole-operation deadline. It
checked that same absolute deadline again after the six manager properties and
final worker identity readback, before sending GO. That candidate retained the
2.5-second qualification, 3-second worker wait, 8-second RuntimeMax and 12-second
operation limits, with no retry, deadline refresh or exception suppression.
Its frozen v9 worker, host parser, verifier, 82-query policy matrix and cleanup
requirements were unchanged.

The actual established-container run passed all 21 rootfs regression methods
(original 14 plus 7 deadline cases). The first test dispatch used an incorrect
flattened package layout and failed before importing any tests; that evidence
is preserved. A fresh directory with the correct repository layout ran the
same frozen source bytes. That candidate was not used to construct a new root:
the admission check observed the original owner's CF805-03 construction and
stopped before creating or uploading the competing execution namespace. The
21-test result belongs to those historical source bytes.

## Current PR33 policy and independent host runtime binding

The current R7 derivation retains PR33's explicit TCG test-policy limits:
five seconds for parent qualification, six seconds for the worker's GO wait,
15 seconds for the transient unit and 20 seconds for the operation. The single
manager query uses the remaining qualification budget capped by the operation
deadline. The parent checks that same absolute deadline before GO and the
operation deadline around final client reaping; the worker checks its deadline
after reading GO. READY and completed qualification progress retain actual
timing. These limits are declared policy, not measured minimum requirements.
No query retry or deadline refresh is added.

PR33 changed the unit command and guest property check to 15 seconds but left
the independent host descriptor gate requiring eight seconds. This made the
guest and host contracts incompatible. The R7 constructor now derives that
host predicate to require exactly `RuntimeMaxUSec == '15s'` for both legacy and
portable observers. Eight seconds, other values and missing properties remain
rejected. Process, context, cgroup, nonce, profile, worker identity, descriptor
and audit checks are preserved; the frozen V9 source is untouched.

The original failure-shutdown derivation still records its accurate intermediate
driver identity (`1843945b...`). A separate `transient_runtime_derivation` records
the subsequent exact host-predicate change before the optional portable marker.
The final legacy driver is `bdef52c3de59c4cb134560001b949db7cd82f92dd365cfb5da7f48db1ce950e8`;
the final portable driver is `5c704acc868b37ff42e7b2ed297f921eb237d53272984a86be1ebd02c766f83e`.
The constructor, generic wrapper and native input verifier bind those identities
together. Prior roots and generic receipts cannot be relabelled with the new
constructor or driver identities; this correction requires a new construction
and a fresh complete generic run before native preparation.

The regression source contains 23 methods: the 14 PR33 methods (including its
deadline/GO/reap and GC subcases), all seven complete-property and late-GO tests
from fde0 adapted to the current policy, and two cross-contract tests. The latter
execute the actual derived legacy and portable host functions for all four
transient routes, reject old/wrong/missing runtime values and other bad identity
or FD properties, and verify the generated drivers against every consumer pin
and the separate derivation checkpoints. This source update does not claim that
the new 23-method candidate or a new guest has already passed.

## Optional native console interconnect profile

Use `--native-console` on the existing fresh candidate builder to resolve the
GENI UART's SM8250 interconnect and BCM voter dependencies as built-ins.
The default profile and its exact configuration remain unchanged. The option
adds exactly five `m -> y` Kconfig changes, verified against an exact expected
config, and converts exactly four known module paths into built-ins: the
installed set is 80 instead of 84. It does not enable a DT node or change
pinmux. Its construction profile is `r7-native-console-v1`; it must not be
substituted for an existing 84-module qualification receipt.

The [executed native console follow-up](../../../../docs/research/2026-11-29/evidence/r7-native-console/README.md)
retains the actual development build and same-build media refresh, including
80 root and 20 initramfs modules, and the separate three-property debug UART
DT derivative. That incremental run preserved its previous signing key;
the supported fresh builder still creates its own new key and checks all
original source/security constraints. The focused candidate/ABI cases
cover both configurations and exact module-count validation.

Kernel construction, DT preparation and offline media checks do not establish
a registered UART or real-root userspace. The follow-up evidence records
the actual diagnostic boundary and QEMU wiring defect separately.

## R7 parent integration

The native construction keeps one independent 15-second host-runtime derivation
after the historical failure-shutdown checkpoint. The equivalent parent-branch
substitution is not applied a second time. Both branches' host comparator tests
are retained. Historical retrospective qualification remains a separate schema;
only the matching successful canonical generic receipt qualifies native inputs.

## Explicit model DT GPUCC parent

The QEMU GPU CX GDSC uses the RPMh `cx.lvl` parent supply. The R7 DT did not
connect GPUCC to that parent, so the GPU SMMU's genpd attachment could request
the local GDSC while CX was still off. Prepare a separate model-only DT with:

```sh
python3 scripts/research/derive_second_stage_model_dtb.py \
  --model-dtb /absolute/path/to/board-model-geni-console-v2.dtb \
  --output-dir /absolute/path/to/new-model-dt
```

This adds only GPUCC `power-domains = <&rpmhpd SM8250_CX>`, resolving the actual
provider phandle. The existing RPMh driver chooses its minimum nonzero AUX
corner and preserves its normal pre-sync policy; no `required-opps`, voltage,
or forced power state is selected. All other properties and reservations must
remain identical. The physical DTS, R5 derivation, and existing 80/84-module
qualification contracts keep their original inputs.

The November 29 `r7-gpu-cx-parent-01` comparison changed only this DT property:
the same development QEMU, kernel, media and arguments reached GPUCC and GPU
SMMU probe success, Fedora login and multi-user with zero WARNINGs or panics.
Its completed result SHA-256 is
`965453463214c26e8bf45de75f740a46379afe73574a2ce6f3a7f4ddb1c307bf`.
This is a board-model observation, not physical GPU or desktop acceptance.

## Fresh native display media from independent sources

A fresh `--native-display` kernel has its own signing key. An old initramfs or
real-root module tree with the same release string is not a matching module
set. `build_native_display_media.py` constructs a separate native experiment
with the qualified new Image and all 84 signed modules. It does not extend the
canonical generic-VM acceptance contract or inherit a previous native pass.

The reviewed `native-display-initramfs-sources.json` enumerates the target
layout and every non-module payload. The builder reads 354 known Fedora files,
three tracked handoff/proof sources, the fixed OOMD policy, two independently
compiled early-supplier executables and ten explicit generated text files.
The target Fedora `ldconfig` regenerates the cache. Existing initramfs archives
are never opened; the bounded newc parser receives only the newly constructed
output. Its exact 574-path contract checks file types, modes, zero owner IDs,
symlink targets and hashes directly, without resolving a supposed regular
member through a symlink.

The early supplier source uses the explicit `oomd-journal-v1` parent. The
tracked stage0 remains `/init.tmpfs`; its size-bound waiter matches the newly
compiled `/init`. The unchanged loader installs the enforcing policy and
completes relabeling before normal kmod loads the RPMh regulator, SM8250 ICC
and display-clock suppliers. This source boundary does not permit executing
the archive-based `native-development-v1` parent branch.

The initramfs retains the qualified 24-module subset. Its complete depmod
indexes and built-in metadata come from the new build; the real root receives
all 84 modules and all 14 Kbuild/depmod metadata files. The temporary module
root includes Fedora's `lib -> usr/lib` alias for target `depmod -b`.
After depmod, the module and Kbuild bytes are checked again against the
original successful build receipt.

The root image is an exclusively owned ordinary-file copy of the already
labelled qualified root. Before any update, the copy's complete hash must
match the pinned baseline. The source remains read-only. Every active R7
replacement must already have an ordinary single-link inode with its SELinux
attribute; the new inode receives that exact mode, owner and raw context,
including the terminating NUL. All replacement payloads and attributes are
read back, the complete active-release namespace is compared, and read-only
fsck and actual filesystem-label checks must pass. Historical other-release
files and unselected maintenance media remain outside this experiment's active
module and selected-boot-input contract.

Run only in the established build container, with a fresh output directory
and the exact successful build/bootstrap receipt hashes:

```sh
python3 -B scripts/research/system-kernel/research7-rpmh-clock/build_native_display_media.py \
  --repo /absolute/path/to/repo \
  --kernel-work /work/r7-rpmh-clock-display-unique \
  --build-result-sha256 EXACT_BUILD_RECEIPT_SHA256 \
  --bootstrap-work /absolute/path/to/qualified-oomd-supplier-build \
  --bootstrap-result-sha256 EXACT_BOOTSTRAP_RECEIPT_SHA256 \
  --work /work/native-display-media-unique
```

The helper runs known Fedora user-space ldconfig/depmod tools through QEMU
user mode; it does not boot a kernel, mount an image or execute modules.
Kernel launch remains separate and retains `module.sig_enforce=1`,
`enforcing=1` and the existing tmpfs/early-policy arguments. Completed
construction binds the four media identities and their exact stat records;
only a subsequent native run can establish actual keyring/module acceptance
or display probe progress.

The [executed November 30 construction](../../../../docs/research/2026-11-30/evidence/native-display-media-91bf/README.md)
records the fresh 84-module build, source-only bootstrap rebuild and paired
media. Pure-memory negative tests are in `test_native_display_media.py` and
run in the existing R7 construction-guard workflow.
