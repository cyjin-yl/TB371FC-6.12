# Separate ICC kernel and signed module bundle

This recipe builds a new Linux 6.12.114 Image with OSM L3 interconnect support
and the QMP UFS PHY driver built in, plus a default set of 15 newly built
and signed modules. The explicit `build --usb-modules` option selects the
fixed 21-module USB delivery described below. It leaves
the existing Image, modules, initramfs, device trees, consumer profiles and
their receipts unchanged. A build result is an input for later consumers:
it does not qualify ICC probe, CPUFreq policies, physical frequencies,
power management, module loading, or any QEMU/physical guest.

The exact recipe is [icc_kernel_bundle.json](icc_kernel_bundle.json).
Its fixed source repository commit is
[920e1db2525283d98831803c4be2ee217c396aa6](https://github.com/cyjin-yl/TB371FC-6.12/tree/920e1db2525283d98831803c4be2ee217c396aa6).
Every original ingredient is read from that Git object and checked by blob
identity, SHA256 and byte count. The current helper, recipe, test, workflow,
README and all recipe-owned patches have their own before/after identities in each
receipt; they are not described as a recovery of the interrupted local draft.

## Source assembly

The recipe has 43 ordered operations: ten explicit copies and 33 checked
patches. Operations 1-42 retain their exact order, objects and input identities
from producer `950f25f6415b72b6d22c34d6e5f5f4bc62d1cef2`, including the CTN730
protocol-header copy at operation 41 and serial registration-report ordering
patch at operation 42. Operation 43 aligns only the KTZ software default with
the retained consumer contract; no inherited operation is replaced.

| Stage | Operations |
| --- | --- |
| R11 base | Five copied sources, then the 21 listed R11 patches |
| TFA 6.12 compatibility | Separate R11 compatibility patch; the original large TFA patch excludes only its incompatible codec Makefile |
| R12/R13 drivers | Touch/pen and CTN730 patches in their recorded order |
| Camera source integration | GT9772, HI1339, S5K4H7 and its binding are copied; explicit S5K4H7 context patch, GT9772/HI1339 wiring and S5K4H7 clock API patch follow |
| R14/R16 | Display-helper dependency and CTN730 GPIO/IRQ corrections |
| Required CTN730 include | Operation 41 copies the fixed protocol header before configuration or compilation |
| Serial registration report | Operation 42 moves only the report call after the existing PM-on/console-unlock sequence |
| KTZ software default | Operation 43 changes only the prepared driver's default brightness from 128 to 1200 |

Three path adaptations change only the diff, old-file and new-file headers.
The hunk bytes remain identical, and every run records both original and
mapped patch hashes.

| Original patch header | Kernel-tree destination |
| --- | --- |
| R9: mainline-port/drivers/usb/typec/mux/ps5169.c | drivers/usb/typec/mux/ps5169.c |
| R9: mainline-port/backports/linux-6.12/panel-novatek-nt36523.c | drivers/gpu/drm/panel/panel-novatek-nt36523.c |
| R10: mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts | arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts |

The historical local source-check 01 stopped at operation 26 because its
R10 header still named the repository prefix. That failure is not retroactively
qualified by this recipe. The new workflow starts a fresh source-only assembly;
it never skips, forces, resumes a partially patched tree, or treats a failed
check as success.

The original S5K4H7 wiring patch uses adjacent VIDEO_S5K3M5 context absent
from Linux 6.12.114. The separate
[context patch](../../../mainline-port/backports/linux-6.12/icc-bundle/0001-media-i2c-s5k4h7-wiring-context.patch)
uses the existing S5C73M3/S5K5BAF boundary and retains exactly the seven added
Kconfig/Makefile lines. The helper compares those additions against the
fixed original patch. This resolves a source-context gap without claiming
camera functionality.

The first GHA source-only assembly,
[run 48725546519](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48725546519),
stopped at operation 29: command 47 reported that the R12 CTN730 Kconfig and
Makefile contexts did not apply. It completed no kernel compilation. Its
original failure receipts remain unchanged. A separate
[read-only diagnostic run](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48727365222)
read the original command receipt, stdout, stderr and prepared-source receipt;
that success qualifies reading those files, not source assembly.

The separate
[R12 context derivative](../../../mainline-port/backports/linux-6.12/icc-bundle/0002-misc-ctn730-wlc-wiring-context.patch)
uses the actual Linux 6.12.114 MARVELL_CN10K_DPI tail before the Kconfig
subdirectory sources and the Makefile NSM/MARVELL/keba boundary. It retains
the original three files and all 286 added lines: 12 Kconfig lines, one
Makefile line and all 273 C lines. No driver behavior is added or removed.
Both context derivatives are checked against their fixed originals for file
order and every added/deleted hunk byte before normal git apply --check.
Actual application remains a required source-only gate.

The R12 driver explicitly includes
[the fixed protocol header](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/mainline-port/drivers/misc/tb371fc-ctn730-proto.h).
Operation 41 copies its exact 9,037 bytes to
drivers/misc/tb371fc-ctn730-proto.h; the Git blob and SHA256 are in the recipe.
Appending this copy retains historical operation IDs. Patch application does
not compile C; the copy and its inventory check complete before olddefconfig
or any compilation. The missing include was a separately identified source
dependency, not an observed compiler failure in the first run.

### R14 dependencies already covered by fixed upstream source

The second normal
[CI run 48729729698](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48729729698)
passed its 41 normal and 41 optimized host tests and applied the R12 and S5
patches, then stopped at operation 39, command 59. Its original stderr reports
that panel/Kconfig:381 did not apply. This partial progress does not qualify
all 41 source operations, the final header copy, or any kernel build. The two
original failures are retained in [the PR record](https://github.com/cyjin-yl/TB371FC-6.12/pull/89#issuecomment-7612596707).

The fixed
[original R14 patch](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/mainline-port/patches/round14/0001-drm-panel-nt36523-select-drm-display-dp-helper.patch)
contains six hunks and twelve select additions. In the fixed
[Linux 6.12.114 panel Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/panel/Kconfig),
both DRM_DISPLAY_HELPER and DRM_DISPLAY_DP_HELPER are already present in
DRM_PANEL_LG_SW43408, DRM_PANEL_RAYDIUM_RM692E5, DRM_PANEL_SAMSUNG_ATNA33XC20,
DRM_PANEL_EDP and DRM_PANEL_VISIONOX_R66451. Operations 1-38 do not target
this Kconfig. Only DRM_PANEL_NOVATEK_NT36523 lacks its two select lines.

Operation 39 therefore uses an explicit
[remaining NT36523 hunk](../../../mainline-port/backports/linux-6.12/icc-bundle/0003-drm-panel-nt36523-display-helper.patch).
It is not a context-only copy of all twelve additions. The recipe records
the original R14 identity, the five upstream-covered declarations, and these
complete target identities:

| Stage | Bytes | SHA256 |
| --- | ---: | --- |
| Before: exact fixed upstream Kconfig | 31,759 | 49daab2a6bf5b553b9d8d9a3d48e81cb0473d8153ba4033903a182b4474b4bca |
| After: only the original NT two lines inserted | 31,816 | 25ae68e0997715712b920938d063bc051ff18543db22b8799cc257e5f81d7a0a |

The expected after identity is a static byte derivation, not a claim that a
runner has already produced it. Both source-only and full assembly must read
and verify their actual target immediately before git apply --check, then
verify the complete after file immediately after normal application. Each
operation receipt records the actual stable bytes/SHA/mode and fixed coverage
contract. No absolute run directory or transient timestamp enters that
cross-assembly comparison. A wrong before or after file fails; there is no
already-applied shortcut, ignored hunk, or removal of the original failure.

The R17 whole-source assembler is not established by the historical receipts.
In particular, its repository config-fragment patch is not applied to upstream
source as though it were a kernel patch. This recipe extracts the complete,
fixed IKCONFIG from the sealed R17 Image and qualifies its exact hash instead.

### Explicit opt-in for the inherited early page-table pool

Operation 6 inherits a 256-page embedded allocation pool from the historical
vendor-kernel handoff work. The old operation 17 selected that pool using only
the root compatible `lenovo,tb371fc`. A compatible identifies a board, not a
particular kexec handoff. A QEMU consumer DT with that same compatible therefore
also selected a finite pool that normal page-table construction can exhaust.

Operation 17 now applies the recipe-owned
`icc-bundle/0004-arm64-tb371fc-page-table-pool-opt-in.patch`.
Default boot restores the exact upstream memblock allocation and failure check.
The historical pool is selected only when both the root compatible matches
and the explicit early parameter `tb371fc.early_pgtable_pool=1` is present.
No parameter or `=0` keeps memblock; missing or malformed values clear the
opt-in and return `-EINVAL`. Only the exact strings `0` and `1` are accepted.
A nonmatching board or missing flattened DT continues to use memblock even
with an opt-in. The consumer launcher does not enable this experimental option.

The array remains ordinary BSS with its original 256-page limit and panic.
Already used page-table pages are neither reset nor recycled. KPTI, rodata,
mapping protections, memory size and timeouts are unchanged. For example, under
4 KiB pages and page-granular direct mapping, a new PTE page covers 2 MiB, so an
otherwise empty 1 GiB mapping needs 512 leaf PTE pages plus upper levels. This
is a conditional capacity illustration, not a measurement of an artifact's
exact config, allocation count or physical device state.

Fixed upstream [`setup_arch()`](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/kernel/setup.c)
parses early parameters before `arm64_memblock_init()` and `paging_init()`.
The [`mmu.c`](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/mm/mmu.c)
name `create_kpti_ng_temp_pgd` is an alias of the common locked mapping helper;
that symbol in a stack alone does not establish a KPTI-specific allocation.
The old
[board-only scope patch](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/mainline-port/backports/linux-6.12/0017-arm64-scope-tb371fc-early-page-table-pool.patch)
and prior bundle identities remain historical inputs, not newly qualified runs.

The ordinary host tests compile the allocator/parameter code extracted from
the new patch with small memblock and FDT stubs. They check default/0/1 behavior,
invalid-value clearing, board scope, retained pool use and both allocation
failure paths. The source-only gate retains those 41 operations and applies
the appended serial ordering and KTZ software-default patches, recording all
resulting target identities. A new normal
bundle build and separately bound guest are needed to qualify the changed
kernel; an earlier build or guest result is not transferred to it.

## Serial registration report ordering

Operation 42 applies
[0005-serial-core-report-after-power-up.patch](../../../mainline-port/backports/linux-6.12/icc-bundle/0005-serial-core-report-after-power-up.patch)
to the fixed
[Linux 6.12.114 serial core](https://github.com/gregkh/linux/blob/v6.12.114/drivers/tty/serial/serial_core.c).
The only C change moves `uart_report_port(drv, port)` from before the
initial `uart_change_pm(..., UART_PM_STATE_ON)` call to after the matching
`console_unlock()` and before `register_console()`. It does not add a new
clock, reset, GENI, or runtime-PM API. The existing non-console PM-off branch
and all other statements in `uart_configure_port()` remain unchanged.

Both source-only and full assembly require the complete target's exact
before and after identity around the ordinary `git apply --check` / `git apply`
pair. The existing target-identity helper is reused; no failed context,
partial application or changed source can be accepted.

| Target | Bytes | SHA256 |
| --- | ---: | --- |
| Fixed upstream `drivers/tty/serial/serial_core.c` | 95,593 | `abd402df05bd971601c8ad9169fa1cc38aa76df49615d6cb15e05a0e06e430e6` |
| After only moving the report call and its blank line | 95,593 | `91cde15d1d209a04d651d5d25c66c952407b12412b304df1a04ca897cd93cf33` |

The upstream blob is `230df69c9f932f7b3c017982937b6c4c92290709`. The new
operation records that source, the patch identity and both complete target
identities. A normal source check and full build must each complete all 43
operations and agree on the resulting target inventory. Earlier 41- or
42-operation receipts cannot qualify this producer. The configuration, compiler/binutils,
RELR, release, fresh-key policy, mandatory SHA512 signatures and 15-module
closure remain the same contracts; a newly built bundle needs new artifact
and member identities.

This is a local ordering candidate, not an existing upstream backport.
At fixed upstream master
[`b3b75d4f18c4fe2f2be3cb718095483d46330808`](https://github.com/torvalds/linux/blob/b3b75d4f18c4fe2f2be3cb718095483d46330808/drivers/tty/serial/serial_core.c),
the generic report still precedes PM-on. The corresponding
[newer GENI driver](https://github.com/torvalds/linux/blob/b3b75d4f18c4fe2f2be3cb718095483d46330808/drivers/tty/serial/qcom_geni_serial.c)
has a larger runtime-PM lifecycle: probe holds a reference across
`uart_add_one_port()`, and successful console setup retains its own reference.
That lifecycle is not backported by this patch.

The [retained second-timeout trace context](https://github.com/cyjin-yl/qemu-tb371fc/pull/158#issuecomment-7621421867)
establishes a UART access refusal before the first recorded SGI 2 reception.
It does not contain the caller PC or prove that `uart_report_port()` issued
that access. The earlier `config_port()` console-lock/unlock pair is also
unchanged; its unlock can flush queued early-console messages before this
new report position. This patch therefore covers only the identified
registration-report ordering window, not every early-console handoff path
or a proven cause of the timeout. It does not alter QEMU gate admission or
infer physical clock votes, boot state, or calibration.

The two new ordinary host contracts bind the unchanged 41-operation prefix
and the exact new patch, then compile only the patched C function reconstructed
from its hunk with small PM/console/port stubs. They check that report follows
the PM-on call, occurs outside console and port locks, precedes registration,
and preserves the normal non-console PM-off balance. They also retain the
already-registered/RS485 branch and the unknown/missing-port returns. These
stubs do not exercise real printk flushing, GENI resource failures, physical
clock transitions or guest boot. The previous 72 methods remain present,
with only the required operation-count/header-position expectations updated;
there are 74 methods in the new source.

Build qualification must come from this producer's own normal CI. Runtime
qualification still requires one separately bound run with the original
QEMU model, deadline and acceptance contract. Neither an earlier successful
build nor this source-level ordering proof demonstrates that the timeout
has been resolved.

## KTZ software default for the new bundle

Operation 43 applies
[0006-backlight-tb371fc-align-software-default.patch](../../../mainline-port/backports/linux-6.12/icc-bundle/0006-backlight-tb371fc-align-software-default.patch)
after all 42 retained operations. It changes one definition in the complete
prepared `drivers/video/backlight/tb371fc-ktz8866.c`: the software default
brightness becomes 1200 instead of 128. The value comes from the fixed
[mainline-port driver](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/mainline-port/drivers/video/backlight/tb371fc-ktz8866.c)
and agrees with `KTZ_INITIAL_BRIGHTNESS` in the retained
[a1d6 consumer](https://github.com/cyjin-yl/TB371FC-6.12/blob/a1d6af8ff68a0ced6f8b912e356316a3773779ad/scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer_init.c).
The recipe still copies its original fixed
[6.12 backport](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/mainline-port/backports/linux-6.12/tb371fc-ktz8866.c)
at operation 1, with the original blob and byte identity. That backport
contains 128; its full text differs from the mainline-port source only at
this definition. No original input is silently substituted.

The complete before image is reconstructed from that copy, followed by
the exact operation 14 failed-probe cleanup and operation 23 shared-HWEN
patches. These are the only retained patch targets affecting this C file.
Their literal hunk contexts and declared old positions match without
fuzz. The complete target before and after operation 43 is bound through
the existing `target_identity` checks in both assembly modes:

| Prepared target stage | Bytes | SHA256 |
| --- | ---: | --- |
| After the retained operations, before operation 43 | 6,172 | `eb387c8b967669f086dbbb6efb2b1395d3d71d4e9a10629dcb4854def70bab99` |
| After the one-line software-default change | 6,173 | `20b3a90ee19504081ce618300417e8aaecc297b9adc1a78686f9c12abd20f35c` |

The regulator acquisition, 150-200 microsecond startup wait, synchronized
two-device writes, probe cleanup and remove behavior remain unchanged.
The initial software write/readback tuple changes from
`04=00, 05=10, 08=7f` to `04=00, 05=96, 08=7f`. These are software-selected
register values, not silicon reset values, optical brightness or a physical
measurement. QEMU and the consumer's original 184-check acceptance are unchanged.

At candidate preparation, the reported `wait-ktz-initial: 0 != 1` rejection
did not provide the actual register values. That stage also rejects failed
I2C transfers, and the original serial/trace readback was still pending.
This patch aligns the demonstrated source contracts; it does not claim
that a particular failed run has been diagnosed or that a later guest passes.

The existing 74 host methods remain present; only required operation-count
fixtures change, and the UART operation stays explicitly at index 41.
The new patch and exact whole-file identities are exercised by the normal
source-only and full-source assembly gates. Kernel configuration, ingredient
commit, toolchain, signature policy and the 15-module name/dependency contract
remain unchanged. A new Image and all matching modules must be built and
signed together; no prior binary, module bytes or guest result qualify them.

## Config and toolchain contract

The source archive is the official linux-6.12.114.tar.xz, 148,721,296 bytes,
SHA256 7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3.
The full baseline config is 297,075 bytes, SHA256
fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30.
The old Image is only an authenticated source for this config; no old Image
or module is reused as a newly built output.

The four requested kernel configuration changes are exact:

- CONFIG_INTERCONNECT_QCOM_OSM_L3 changes from m to y.
- CONFIG_LOCALVERSION changes from "-tb371fc-round17" to "-tb371fc-icc1".
- CONFIG_PHY_QCOM_QMP changes from m to y.
- CONFIG_PHY_QCOM_QMP_UFS changes from m to y.

CONFIG_CC_VERSION_TEXT, CONFIG_AS_VERSION and CONFIG_LD_VERSION remain the
three tool identity fields. Other differences are rejected except for the
thirteen exact optional transitions in config.guarded_changes, each subject
to the functional guards below. These exceptions do not describe capability
loss as text metadata and do not normalize all missing symbols to n.

The actual [run 48733733541](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48733733541)
qualified its source-only assembly and independently repeated all 41
operations in the full source tree, then completed olddefconfig with exit 0.
Configuration qualification rejected 15 additional names; Image/modules
compilation did not start. The [read-only configuration diagnostic](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48736350954)
verified the two prepared receipts and all 20 delta entries against the
retained effective config. It performed no assembly, compilation or guest
execution. Those original results remain separate from future builds.

### QMP UFS PHY delivery

The fixed baseline and the retained effective config both select the QMP
parent menu and UFS PHY as modules. The selected 15-module delivery does not
include the UFS PHY module. This follow-up closes that build-input gap by
making the parent menu and this one child built-in. It does not change the
43 source operations, ingredient commit, kernel release, signature policy,
or the selected module filename set.

The fixed Linux 6.12.114
[Qualcomm PHY Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/drivers/phy/qualcomm/Kconfig)
declares PHY_QCOM_QMP as a tristate menu and PHY_QCOM_QMP_UFS as a child
with that default. The child selects GENERIC_PHY. The matching
[Makefile](https://github.com/gregkh/linux/blob/v6.12.114/drivers/phy/qualcomm/Makefile)
builds phy-qcom-qmp-ufs.o from the child setting; the parent menu has no
separate object or module. Both complete source files are pinned in
config.dependency_sources and checked in the assembled source before
configuration and compilation.

Other QMP children retain their baseline settings even where their Kconfig
default refers to the parent. There is no additional olddefconfig allowance:
an unexpected sibling or dependency change remains a qualification failure.
Both requested symbols require an explicit baseline m and effective y;
missing values, rollback to m, or disabling either symbol are rejected.

The Image's embedded IKCONFIG must still equal the effective config.
The new ufs_phy_builtin result also requires the actual modules.builtin to
contain exactly one phy-qcom-qmp-ufs entry, alongside the existing independent
OSM L3 check. It records the two settings, matched entry and complete inventory
bytes/SHA256 in the bundle and finite build summary. Ordinary host fixtures
check the requested delta, unchanged siblings, rollback rejection, and
missing or duplicate built-in entries. These fixtures do not build a kernel.

All 15 selected modules are rebuilt and signed with the new Image as before.
This change does not alter the UFS initcall blacklist or any consumer profile,
prove UFS probe/storage I/O, or release the global interconnect sync barrier.
Those require a separate real consumer run with its complete supplies and
strict DMA/ICC observations. Build qualification remains distinct from
physical or guest qualification.

### Original compiler, independently selected binutils

The kernel.org GCC 14.2.0 nolibc AArch64 archive remains fixed by URL and
SHA256 53deb48c660f1453ca79fa224d44de1145c8c5377d90040934af063d1b726b29.
Its compiler and cc1 bytes remain unchanged. The build separately downloads
the official [GNU binutils 2.44 release](https://sourceware.org/pipermail/binutils/2025-February/139195.html),
SHA256 ce2017e059d63e67ddb9240e9d4ec49c2893605035cd60e92ad53177f4377237,
and builds only binutils, gas and ld with the recorded host compiler under a
new private prefix. It installs no host-system tools and does not overwrite
the extracted GCC archive. zlib/zstd support is explicit; --with-zstd fails
if its required host library is unavailable.

Upstream [AArch64 DT_RELR support](https://sourceware.org/pipermail/binutils-cvs/2024-May/064882.html)
was introduced before this release. The selected release is
815d9a14cbbb3b81843f7566222c87fb22e7255d; its aarch64linux.sh loads dt-relr.sh
and its BFD backend implements compact relative relocations. This source
difference supports the new tool choice but does not identify which internal
stage of the earlier CI probe failed.

Kbuild receives explicit LD, AR, NM, OBJCOPY, OBJDUMP, READELF and STRIP paths.
CC remains the original GCC with a -B path to the new binutils tool directory.
The exact GCC invocation must resolve as and ld to the recorded new tool
bytes and cc1 to its original resolved path, bytes and mode. Installation or
version strings alone are insufficient. GCC -B also affects header/library
searches, so the recipe explicitly rejects any include entry under that
prefix, including a symlink, and passes no replacement --sysroot. The original
extracted tools remain recorded under toolchain for provenance; actual
Kbuild binutils, GCC subprogram resolution and make variables are in
binutils_toolchain. The compiler, both cc1 resolutions, selected tools,
both archives and the absent include entry are checked again before the
final receipt.

The actual effective config must also report GCC 140200 and assembler/linker
24400, matching the selected GCC 14.2.0/binutils 2.44. These tool selections
cannot be qualified by an unrelated installed version.
CONFIG_TOOLS_SUPPORT_RELR and CONFIG_RELR must both remain y. The fixed
Linux scripts/tools-support-relr.sh also runs with the exact selected
CC/LD/NM/OBJCOPY environment after configuration qualification. Failure
prevents kernel compilation. Its C source does not require libc; the
separate user-program link probes must not be confused with RELR support.

### Bounded configuration exceptions with actual consumer guards

| Optional transition | Required guard on both actual configs |
| --- | --- |
| CC_CAN_LINK and CC_CAN_LINK_STATIC: y to absent | ARM64 remains y; SAMPLES is explicitly n; UAPI_HEADER_TEST and SAMPLE_CONNECTOR remain disabled with identical raw states; no SAMPLE_* is y or m |
| Rust probe version 0 to 110001, LLVM version 0 to 230105, and the two named capability flags absent to y | RUST remains disabled with identical raw state; the complete four-field transition and the fixed 108800/109800 thresholds must agree |
| PAHOLE_VERSION 0 to 125 and SPLIT_BTF/LANG_EXCLUDE absent to y | DEBUG_INFO_BTF and DEBUG_INFO_BTF_MODULES remain disabled with identical raw states; the complete three-field transition and 119/124 thresholds must agree |
| DEBUG_INFO_COMPRESSED_ZSTD: n to absent | DEBUG_INFO remains y; exactly one of NONE/ZLIB stays selected and both alternatives retain their exact raw values |
| The three TB371FC diagnostic marker declarations: absent to n | Only the three fixed op6 declarations may gain this explicit disabled representation; enabling a marker is rejected |

These are optional, exact rules for the observed failure, not an open-ended
version allowlist. New Rust/pahole versions or another capability transition
remain failures until independently reviewed. A disabled guard may have an
identical absent state where Kconfig hides the option; changing that state
to or from n is not silently accepted. SAMPLES specifically must be present
as n. The actual baseline/effective RUST, BTF and compression choices are
evaluated during the build, not filled in from an assumption about the old
runner.

The fixed [init/Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/init/Kconfig)
contains a separate UAPI_HEADER_TEST dependency on CC_CAN_LINK outside the
sample menu. [samples/Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/samples/Kconfig)
and [samples/connector/Makefile](https://github.com/gregkh/linux/blob/v6.12.114/samples/connector/Makefile)
contain the other recorded configuration/build references. The raw-symbol
inventory also includes the single comment in
[usr/include/Makefile:12](https://github.com/gregkh/linux/blob/v6.12.114/usr/include/Makefile#L12);
it is not another functional consumer. CC_CAN_LINK_STATIC is defined in
init/Kconfig; similarly named UM symbols are distinct. Before installing
binutils, the full assembled source is checked against ten fixed dependency
file hashes and scanned for both exact symbols across all retained regular
files, including comments. A new consumer/reference, changed source or
different reference inventory fails before configuration. The recipe records
those source hashes, line numbers and symbols.

[Run 48746440083](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48746440083)
completed 69 normal and 69 optimized tests and the source-only assembly, then
rejected that comment during the full-source reference scan because its
exact entry was missing. Binutils installation, configuration and kernel
compilation had not started. The correction adds the eighth fixed file and
its line 12 reference; the scanner and all configuration guards are unchanged.

The fixed [lib/Kconfig.debug](https://github.com/gregkh/linux/blob/v6.12.114/lib/Kconfig.debug)
provides the BTF and compression dependencies. The baseline and effective
configs are parsed independently. A finite ICC_CONFIG_GUARD_VALUES_V1 record
and config-guard-values.json expose the actual relevant option values before
qualification; arbitrary config strings are not printed. Unknown or enabled
consumers keep the build blocked. No target libc is claimed merely because
a kernel-only build can proceed with its user-space samples disabled.

Compiler/binutils identities, host tools, packages, hosted-image metadata,
all actual config differences and guard values are retained. This is a
pinned input recipe, not a claim that Ubuntu package resolution or a fresh
signing key is bit reproducible.

### Explicit module compression contract

The fixed [kernel/module/Kconfig](https://github.com/gregkh/linux/blob/v6.12.114/kernel/module/Kconfig)
defines MODULE_COMPRESS and the dependent GZIP/XZ/ZSTD choice and
MODULE_COMPRESS_ALL. It does not define MODULE_COMPRESS_NONE. Both the
baseline and effective configs must explicitly disable MODULE_COMPRESS;
a missing key is not treated as n for this requirement. The other invariant
semantics and the rejection of unknown configuration changes remain unchanged.

The fixed [scripts/Makefile.modinst](https://github.com/gregkh/linux/blob/v6.12.114/scripts/Makefile.modinst)
uses MODULE_COMPRESS_ALL to select compressed suffixes. The recipe pins both
source files and continues to require ordinary .ko files, strip before
signing, verified SHA512 signatures and the same 15-module dependency closure.
The finite guard marker includes MODULE_COMPRESS, ALL, GZIP, XZ, ZSTD and the
obsolete NONE name; missing raw config values are recorded as JSON null.

[Run 48748244759](https://github.com/cyjin-yl/TB371FC-6.12/actions/runs/48748244759)
completed 69 normal and 69 optimized tests, source assembly, binutils
configure/build/install and olddefconfig. It then rejected the old
MODULE_COMPRESS_NONE=y invariant. Its finite marker reported GCC 140200,
AS/LD 24400 and RELR/TOOLS_SUPPORT_RELR=y in both configs; it did not expose
the module compression options. Those actual module option values remain
unobserved in that run. The independent RELR probe, kernel compilation and
Image/module qualification were not reached.

MODULE_SIG, MODULE_SIG_ALL, MODULE_SIG_FORCE and SHA512 signing remain enabled,
MODVERSIONS and force-loading remain disabled, and module compression remains
off. Kbuild generates a fresh RSA key in the new output directory. The key is
never read into a receipt or artifact; cleanup removes it after build processing.
Cancellation can interrupt cleanup, so the upload whitelist, rather than
cleanup alone, excludes all private build directories.

## Source-only gate and normal build

The workflow first runs the ordinary host tests normally and with -O, then
checks source assembly. No kernel compilation is entered unless those stages
succeed.

The source-only mode verifies the full source archive but extracts only
patch/copy targets and the Makefile. Each patch must pass
git apply --check --recount --whitespace=nowarn before application with the
same options. Its receipt identifies all 43 operations, raw/effective patch
hashes, copied-source prior identities and the resulting target inventory.

The full build requires that successful receipt from the same producer and
checks the retained source-only files. It independently assembles the complete
verified source archive and requires the same operation receipts and target
inventory before compiling. Source, producer, archives and retained outputs
are checked again at final qualification.

The build runs normal in-tree Kbuild Image and modules targets, followed by
normal modules_install with INSTALL_MOD_STRIP=1. It does not synthesize
modules.order or reuse Module.symvers from the old kernel. The selected 15 or 21 modules
are selected from that official installation, not from pre-existing artifacts.
The complete baseline has 1,118 config symbols set to m; that count is not a
prediction of the number of resulting .ko files or of build time.

The new Image must contain the effective IKCONFIG and the generated public
certificate. modules.builtin must identify icc-osm-l3 and phy-qcom-qmp-ufs
exactly once each. Every selected module must have the new exact vermagic,
the AArch64 relocatable ELF
header and a PKCS#7 SHA512 signature verified with that exact generated public
certificate. Each of the historical 15 must also have new bytes distinct from
its old sealed counterpart. The six USB additions have no historical TSV
counterpart; they still require every same-run signature, ABI and dependency
check. Both modinfo and depmod dependency lists must close over the selected set.

The module parser's envelope tests do not establish cryptographic validity.
The build uses OpenSSL CMS verification against the exact generated certificate
with internal signer-certificate discovery disabled. The noverify option omits
CA-chain policy for this self-signed build key; it does not disable the detached
content-signature verification.

Example on a normal build host, using new output directories:

    python3 -B scripts/research/build/test_icc_kernel_bundle.py
    python3 -B -O scripts/research/build/test_icc_kernel_bundle.py

    python3 -B scripts/research/build/icc_kernel_bundle.py source-check \
      --kernel-archive /absolute/linux-6.12.114.tar.xz \
      --output /absolute/new-source-check

    python3 -B scripts/research/build/icc_kernel_bundle.py build \
      --kernel-archive /absolute/linux-6.12.114.tar.xz \
      --toolchain-archive /absolute/fixed-toolchain.tar.xz \
      --binutils-archive /absolute/binutils-2.44.tar.xz \
      --source-check-receipt /absolute/new-source-check/prepared/prepared-source.json \
      --output /absolute/new-build \
      --jobs 2

The GHA job has a 240-minute limit and uses two compilation jobs. Capacity,
duration, compilation, module signatures and closure must be assessed from
the actual run. An unmet source/config/compiler/signature/dependency condition
is a failed attempt with preserved diagnostics.

## Explicit USB21 module delivery

The build CLI defaults to the original 15 filenames and emits no
module_profile field for that default. Passing build --usb-modules selects
the single supported module_profile value usb21-v1. The bundle keeps the
tb371fc-icc-kernel-bundle-v1 schema. It appends exactly these filenames, in
this order, after the unchanged historical 15:

1. aux-hpd-bridge.ko
2. phy-qcom-qmp-combo.ko
3. phy-qcom-snps-femto-v2.ko
4. qcom_pmic_tcpm.ko
5. qcom_usb_vbus-regulator.ko
6. tcpm.ko

The recipe JSON is unchanged. Its 43 source operations, kernel configuration,
DT hardware properties, compiler selection, RELR and UFS built-in checks
remain the same. Module-profile selection cannot rewrite the historical
required_modules list or introduce a profile field into that recipe.

The historical TSV is still read from its fixed source object and verified
by byte size and SHA256 before its exact 15 rows are parsed. It cannot supply
old identities for the six additions. All 21 selected installed modules must
come from this build, match the new release/vermagic and AArch64 ELF contract,
and pass SHA512 CMS verification with the exact freshly generated public
certificate embedded once in this same Image. Their final installed and
published identities are checked again before publication. Private-key
cleanup and failure retention remain mandatory.

Both actual modinfo depends values and the modules.dep generated by depmod
must close over this fixed 21-member delivery. Kbuild may install other
modules, but the helper does not add them to the delivery. A dependency on a
22nd module fails the build qualification; a missing selected module, unknown
profile or altered historical filename list also fails. This is an exact
delivery contract, not a dependency auto-expansion mechanism.

The USB21 public_files mapping contains exactly 27 leaves: 21 signed modules
and the six existing Image/config/certificate/build inventories. Adding
bundle.json makes 28 public artifact files. The default remains 21 public_files
leaves and 22 files including bundle.json. No extra input, diagnostic,
firmware or private key is admitted by either whitelist.

The normal workflow explicitly passes --usb-modules for its one full build.
Its normal and optimized ordinary tests still cover the default 15 behavior,
along with USB21 ordering, admission, historical separation and closure.
The added owned-file module fixtures stub command responses to exercise
control flow; they do not establish cryptographic validity or a successful
kernel/module build. Real compiler, OpenSSL, modinfo and depmod results remain
required from that workflow. No second build or guest is introduced.

A qualified USB21 bundle supplies module bytes only. A separate consumer
must bind the exact bundle profile and identities, load dependencies in the
required order, and observe the intended PHY, Type-C/TCPM, VBUS and USB
controller behavior. This producer does not establish a USB probe, role,
link, enumeration, transfer, ICC sync completion or physical-device result.

## Outputs, workflow scope and later use

The successful public artifact has exactly:

- Image, config, Module.symvers, modules.builtin and modules.order.
- signing-certificate.der, containing only the public certificate.
- modules/ with the exact 15 default filenames or the explicit 21 USB21 filenames.
- bundle.json with source, build, config, key-policy and output identities.

The always-retained diagnostic artifact includes ordinary-test stdout/stderr/
exit records, source/build command stdout/stderr and argument receipts, prepared
source receipts, config dependency inventory, selected binutils identities,
effective config, config differences, guard values, RELR probe and the final build result.
It excludes public.pending, source trees, full build/install directories,
signature payload scratch, firmware and every private key. There is no QEMU,
module loading, physical getter, flashing or guest execution in this workflow.

Failed commands also emit an ICC_COMMAND_FAILURE_V1 JSON record marked
diagnostic_only, after saving the original command receipt and full stdout/
stderr identities. Text previews require an explicit opt-in and are limited
to git apply, audited make olddefconfig/kernelrelease, and the exact unsigned
binutils configure/build/install phases. They
contain at most 8,192 stderr bytes, with full size/SHA, prefix size/SHA and a
truncation flag. Invalid UTF-8 is displayed with backslash escapes; the
artifact retains the original bytes. A preview read error is diagnostic
metadata and does not replace the original nonzero-exit failure.

The make Image/modules and modules_install calls stay metadata-only because
Kbuild can generate a private key or invoke sign-file within them. Direct
OpenSSL, signature-related arguments and all other commands also stay
metadata-only; a detected private-key/signature envelope is not previewed.
Raw stdout is not printed by this failure summary. Successful Commands.run
still returns its original stdout bytes to version, kernelrelease and
modinfo consumers. The selected profile's exact public artifact whitelist
is checked before publication; the private-key policy is unchanged.

The new workflow's path filters cover only its implementation, recipe,
ordinary tests and dedicated derived patches. README-only edits do not initiate
a full kernel build. Feature branches are checked via pull_request; push
builds are limited to main, avoiding a second build for an ordinary branch
push followed by its pull request. Existing workflows and guards are unchanged.
The eight recipe-owned source files do not match the existing R7 or MM8013/KTZ
consumer path filters. A stacked pull request's actual base comparison can
include older changes; choose its base deliberately rather than weakening
those existing filters.

A future consumer must explicitly select this new bundle and its identities.
It still needs the normal ICC/OPP device-tree dependencies and a separately
qualified model/runtime. Neither deleting ICC dependencies nor substituting
unobserved physical DCVS/LUT values is part of this recipe.

## Primary source contract

- [Fixed R11 operation inventory](https://github.com/cyjin-yl/TB371FC-6.12/blob/920e1db2525283d98831803c4be2ee217c396aa6/scripts/research/system-kernel/research7-rpmh-clock/tb371fc_round11_linux612_build_qemu_smoke_contract.json).
  The recipe also binds the fixed R12/R13/R14/R16/R17 source contracts and each
  applied source file separately.
- [Linux 6.12.114 Kbuild Makefile](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Makefile?h=v6.12.114)
  and [module installation](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/scripts/Makefile.modinst?h=v6.12.114):
  official module inventory, installation, strip/sign order and depmod.
- [Certificate generation](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/certs/Makefile?h=v6.12.114)
  and [built-in certificate assembly](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/certs/system_certificates.S?h=v6.12.114).
- [Module-signature format](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/include/linux/module_signature.h?h=v6.12.114)
  and [sign-file](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/scripts/sign-file.c?h=v6.12.114).

## Explicit QCE hash-only production-input profile

The optional `build --qce-hash-modules` command selects
`usb-qce-hash22-v1`: the existing USB21 cohort followed by `qcrypto.ko`.
The name describes a requested inventory. It does not assert that any of the
22 modules have been built, signed, loaded or used by a guest. The default
command still selects the historical 15 modules, and `--usb-modules` still
selects exactly USB21. The two opt-in flags are mutually exclusive.

This profile prepares inputs for a later native hash consumer. It does not
enable the QEMU QS01 or QH01 reference models in normal TCG, establish a QCE
or BAM probe, release an ICC synchronization floor, or qualify a native
cryptographic request. Those models and their default-off/QTest-only limits
are outside this producer change.

### Fixed sources and requested configuration

All 43 source operations and their input/target identities remain unchanged.
The profile adds 13 exact whole-source identities to the existing 12-file
configuration dependency contract. The full assembled source must match
these identities before configuration or compilation. They bind QCE and
Crypto API Kconfig/Makefiles, the QCE core/hash driver, AF_ALG/hash socket
code, test-manager behavior, BAM DMA Kconfig/Makefile, and the Kconfig
symbol/configuration writer. They all refer to Linux 6.12.114 commit
`85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e`; the recipe records every
path, byte count, SHA256 and public source URL.

The three additional requested changes are:

| Symbol | Sealed baseline | Requested value |
| --- | --- | --- |
| CONFIG_CRYPTO_DEV_QCE_ENABLE_ALL | y | n |
| CONFIG_CRYPTO_DEV_QCE_ENABLE_SHA | n | y |
| CONFIG_CRYPTO_USER_API_HASH | n | y |

The [fixed QCE Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/Kconfig)
provides this hash-only choice. `CONFIG_CRYPTO_DEV_QCE=m` remains unchanged.
Its [Makefile](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/Makefile)
builds `qcrypto.ko`; the selected hash object is included in that module.
The actual [hash implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/crypto/qce/sha.c)
registers `sha256-qce` and `hmac-sha256-qce`. The older Kconfig help text
also mentions SHA1; that help text is not the algorithm inventory used here.

`CONFIG_CRYPTO_USER_API_HASH=y` selects `CONFIG_CRYPTO_USER_API=y` and
the hash API. The [Crypto Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/Kconfig)
and [Crypto Makefile](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/Makefile)
bind the built-in `af_alg` and `algif_hash` objects. This avoids another
loadable-module dependency for the future userspace request path.
The existing NET, hash API/library, BAM and SMMU configuration values must
remain as specified in this profile.

A disabled source value is edited only from one complete canonical
`# CONFIG_X is not set\n` line. A missing line, duplicate definition,
conflicting assignment, `CONFIG_X=n`, wrong old value or unterminated
disabled line is rejected. This extends the existing exact-line editor;
it does not introduce a permissive configuration parser or silently append
a missing requested symbol.

The requested bytes are not treated as olddefconfig output. With the
hash-only choice, the unselected hidden QCE SKCIPHER and AEAD symbols are
absent from the fixed Kconfig writer's output, rather than explicit `n`.
The SKCIPHER-dependent software-threshold symbol is also absent. The
producer reads its actual signed-32-bit decimal value from the sealed
baseline configuration; it never substitutes the Kconfig default 512.
The original USER_API presence/value is likewise read from that same
baseline and must be absence or an explicit `n`, `m` or `y`.
Only the corresponding exact transition to built-in `y` is admitted.
The receipt preserves those original presence/value facts separately.

One additional visibility branch is tied to this same fixed Crypto Kconfig.
After USER_API becomes available, an absent
`CONFIG_CRYPTO_USER_API_ENABLE_OBSOLETE` takes the source-declared default
`y`; an existing explicit `n` or `y` is preserved. If that switch is
`y`, only its five fixed algorithm prompts (ANUBIS, KHAZAD, SEED, TEA and
ARC4) may become visible: a missing saved value must become explicit
`n`, and an existing finite value must stay unchanged. This does not
select any new obsolete algorithm implementation. The original presence
and values are retained, and any different or additional delta is rejected.

The final delta still passes the existing complete configuration comparison,
module-compression, toolchain, RELR, local-version, signature and guarded
dependency checks. Unlisted changes remain errors. The old default15 and
USB21 modes continue to use their original configuration recipe and do
not apply these new changes.

### Built-in and signed-module qualification

After compilation, the producer first binds the resulting Image to its
exact effective IKCONFIG bytes. It then checks the real `modules.builtin`
for exactly one entry for each required object: crypto core, algorithm API,
hash API, cryptomgr, SHA1/SHA256 generic implementations, HMAC, AF_ALG,
algif_hash and BAM DMA. Both normal path spelling and the existing
`kernel/` prefix are supported, but duplicate aliases are rejected.
A built-in `qcrypto` entry is rejected because this profile requests the
signed loadable module. The existing OSM_L3 and QMP UFS built-in gates
remain mandatory.

The 22 selected module bytes all pass the original AArch64 ELF, generated
certificate CMS verification, exact vermagic, modinfo signature metadata
and depmod/module-dependency closure gates. Every declared dependency
must be in the selected cohort; an extra installed module cannot silently
enlarge the public set. The original TSV still supplies history only for
the original 15 modules. The six USB additions and qcrypto have no invented
historical counterpart. The original 15 still reject their old byte hashes.

Only after that qualification does `qce_hash_inputs.qcrypto_module`
record qcrypto's actual public identity, dependencies, vermagic and signature
receipt. The new `qce_hash_inputs` object also records the actual built-in
inventory identity, source algorithm names and expected/effective
configuration. Its scope fields remain false for runtime self-tests,
self-test execution, native probe qualification, native requests and
physical/guest qualification. A later failure still leaves
`qualified_bundle=false`; only the completed original final retention
and private-key cleanup gates permit publication.

The public artifact contains the unchanged six non-module leaves, the
exact selected 22 module leaves, and the final `bundle.json`.
No key, firmware, source tree or new executable tool is added to the
artifact. Existing consumers that accept only 15 or USB21 must continue to
reject this new profile until their separate source contract is reviewed.

### Native acceptance remains separate

`CONFIG_CRYPTO_MANAGER_DISABLE_TESTS=y` is preserved. In the
[fixed test manager](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/testmgr.c),
this build selection does not execute the usual algorithm tests.
Successful module registration or a tcrypt return value is therefore not
a hardware request qualification.

The fixed [AF_ALG bind path](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/af_alg.c)
and [hash socket implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/crypto/algif_hash.c)
provide a future bounded request interface. A native consumer must select
the exact driver names, verify results from explicit public vectors and
observe the corresponding QCE/BAM DMA completion. Generic SHA256/HMAC
fallback is not sufficient evidence. The QCE/BAM native MMIO, descriptor,
interrupt, clock/interconnect and SMMU source-to-transaction contracts
still need an independently reviewed implementation; this input producer
does not close those model gaps.

### Ordinary validation and CI scope

Twelve new ordinary methods exercise the real configuration editor/delta
checker, profile selection, actual built-in inventory reader, source
identity scanner, all 22 selected-module validation iterations, dependency
rejection, failure publication and explicit CLI. The old 85 methods remain
byte-for-byte unchanged. The source/configuration fixtures are authored
bytes, not olddefconfig or compiler output. The module command stub proves
that all selected members reach the same checks; it does not establish
OpenSSL or kernel-module validity.

The workflow retains its source-only preflight, normal and optimized host
test steps, toolchain, build budget, private-key handling, final retention
and upload rules. Its one build invocation explicitly selects
`--qce-hash-modules`. Actual olddefconfig, Image, 22-module closure and
signature results are still required from that normal workflow. At source
review time, the new tests and build have not been executed.


## Optional post-build inspection of the installed MSM closure

The separate command below consumes a successful build's existing installed
tree. It does not build, sign, load, copy into the public cohort, or run a guest:

```sh
python3 -B scripts/research/build/icc_kernel_bundle.py inspect-msm-installed \
  --build-output /absolute/path/to/the-existing-build-output

```

Its only root is
`kernel/drivers/gpu/drm/msm/msm.ko` under the receipt's exact
installed release. The source profile's 15, USB21, hash22 or hash+BWMON23 public
module set remains unchanged. No actual MSM dependency count is assumed. This inspection
is useful only while the same job still has its installed tree; the public
bundle's modules.order and Module.symvers are not substitutes for module
metadata or permission to reconstruct a dependency list.

The workflow runs this step only after the original qualified public bundle
upload succeeds. It has a five-minute step limit and an internal 240-second
deadline. A diagnostic error returns nonzero, so the diagnostic step and job
can fail after an already qualified bundle was uploaded. That does not rewrite
the sealed build receipt or bundle.json, and it does not upgrade an unsuccessful
build. The existing always-on diagnostics upload retains only the new finite
JSON alongside the previous diagnostics. If the build/upload did not succeed,
this step is skipped; there is no implied completed inspection.

### Actual inputs and two dependency graphs

The inspector binds the identical public bundle/build-receipt bytes to the
current producer identity, actual release, Image, config and generated public
certificate. It requires the original private-key cleanup result and checks
that the private key is still absent without opening it. The installed
modules.dep identity must equal the one recorded by the successful producer.
It is read once for indexing and again for retention, not regenerated. All
directory components and module leaves are opened without following symlinks.
Only the fixed root and its recursively reachable dependency modules are read;
unrelated installed modules are not opened or sent to modinfo.

For every visited module, the actual name, vermagic, depends, sig_id,
sig_hashalgo, signer and sig_key are obtained from the same recorded modinfo
tool. Dependency names must resolve unambiguously to installed paths and the
actual module name must agree. An unresolved dependency is not silently
classified as built-in. The fixed Linux 6.12.114 add_depends() excludes vmlinux
when emitting MODULE_INFO(depends):
[modpost.c](https://github.com/gregkh/linux/blob/v6.12.114/scripts/mod/modpost.c).

The modinfo and modules.dep graphs are preserved separately. Their reachable
sets must agree; their individual direct edges are not required to be identical.
Both graphs reject cycles and missing targets. The reported load_order is
derived metadata for a possible later profile, not evidence of module loading.
Rows also identify whether a module already belongs to the original public
cohort. There is no automatic addition to that cohort.

### Same-build signature verification, without a signing key

Linux 6.12.114 installs, strips and then signs installed modules when
CONFIG_MODULE_SIG_ALL=y, before running depmod:
[Makefile.modinst](https://github.com/gregkh/linux/blob/v6.12.114/scripts/Makefile.modinst).
This is a source explanation, not a replacement for checking installed bytes.

The inspector parses each actual signature envelope, requires an AArch64
ET_REL module and the exact release/vermagic, checks PKCS#7/SHA512 metadata,
and runs real OpenSSL CMS verification with only the same build's exact public
certificate (`-nointern -noverify`). The original producer's
certificate/Image binding is checked again. The original certificate's mode
may differ from the public copy; their bytes must agree. Neither a prior
cohort's certificate nor a reconstructed or newly generated private key is used.

Signed module copies for modinfo, detached payload/signature files and the PEM
conversion exist only in per-run private temporary directories outside the
artifact upload paths. Those directories are removed on success or failure.
Tool output is read with bounded stdout/stderr pipes; raw command output,
module bytes and the complete modules.dep file are not added to diagnostics.
The finite result includes only identities, selected metadata, signature
verification outcomes and the two reachable graphs.

### Finite limits and failure meanings

| Resource | Limit |
|---|---:|
| Fixed roots | 1 |
| Reachable modules | 64 |
| Dependency depth | 32 |
| Combined graph edges | 512 |
| Canonical relative path | 512 bytes |
| modules.dep input / rows / individual line | 16 MiB / 32,768 / 16 KiB |
| Individual module | 64 MiB |
| Total module bytes read, including final retention reads | 256 MiB |
| Each modinfo stdout field / total metadata per module | 4 KiB / 16 KiB |
| Command stderr | 4 KiB |
| Fixed tool commands | At most 513 |
| Each command / whole diagnostic | 10 seconds / 240 seconds |
| Finite JSON | 256 KiB |

Limits are rejection bounds, not expected counts. Partial command-output
identities are explicitly marked incomplete after an output/time rejection.
No raw stderr is printed. A report that itself exceeds its byte budget is
replaced by a bounded incomplete record with the rejected report's byte/hash
identity, never by a successful truncated report. Existing diagnostic output
is not overwritten.

The only new output is
`diagnostics/msm-installed-diagnostic.json`, schema
`tb371fc-msm-installed-diagnostic-v1`. Its
diagnostic_complete field covers this inspection alone. Image/config/certificate,
receipt, dependency-file, visited-module, tool and source identities are checked
again before completion. No native probe, MDSS power request, display frame or
physical-hardware result is claimed. The command never enables DISPCC, changes
DT, supplies an RSC/GDSC vote or changes an ICC floor.

Ordinary tests use authored installed files and explicitly mocked source/tool
gates for the complete inspection control flow. Stubbed CMS results are not
cryptographic qualification. Separate host Python-child fixtures exercise the
real bounded command reader. The tests cover unequal direct graphs with equal
reachable sets, missing/ambiguous/cyclic dependencies, path and resource
rejections, input/tool/key retention, report overflow, cleanup and unchanged
sealed public-cohort bytes. They do not build or load modules.


## 默认关闭的 BWMON23 模块交付 profile

显式 build 选项 `--qce-hash-bwmon-modules` 选择
`usb-qce-hash-bwmon23-v1`。它与 `--usb-modules`、`--qce-hash-modules`
互斥。未给选项仍请求原 15 模块，另外两选项仍分别请求原 USB21 和 hash22；
这些旧模式不增加 BWMON 元数据字段。

| 交付模式 | 固定请求集合 | public_files | 包含 manifest 的公共叶 |
| --- | --- | ---: | ---: |
| 默认 | 原 15 顺序 | 21 | 22 |
| usb21-v1 | 原 15 + 原 6 个 USB 模块 | 27 | 28 |
| usb-qce-hash22-v1 | 原 USB21 + qcrypto.ko | 28 | 29 |
| usb-qce-hash-bwmon23-v1 | 原 hash22 + icc-bwmon.ko | 29 | 30 |

**23 是请求库存，不是预先确认的依赖闭包。** 每个模块仍使用同次 Image、
新生成证书、原 SHA512 CMS 验证、vermagic、实际 modinfo / depmod、模块前后
字节和最终文件保留门。BWMON 新模块不会获得虚构的历史 TSV 行。第 24 个外部
依赖、漏模块或不匹配元数据必须失败；程序不动态补齐名单。

### 保持 BWMON 为实际模块配置

这次 profile 不修改 43 项源码操作，也不新增配置改写。它继承 hash22 的
全部 requested changes，仅增加 `CONFIG_QCOM_ICC_BWMON=m` 的 baseline /
effective 不变量。baseline 不是明确 m 时，在 olddefconfig 前拒绝；
最终不是明确 m 时也拒绝，不把缺项或 n 默认成 m，不改为 built-in。

固定主源的 Kbuild 行将该符号映射到 `icc-bwmon.o`，模块文件名为
`icc-bwmon.ko`，模块内部名称应为 `icc_bwmon`。实际
`modules.builtin` 必须没有 `drivers/soc/qcom/icc-bwmon.ko` 及其
`kernel/` 前缀形式。

该 Kconfig selects `PM_OPP` 和 `REGMAP_MMIO`。此 profile 不猜测这些依赖的
实际链接状态，也不修改它们；原完整 config 差分和实际模块闭包负责拒绝不符合
固定交付集合的产物。编译成功本身不能证明正常 guest 的 OPP、IRQ、ICC 或
regmap 路径已经完成。

### 同次源码与有限 build-input receipt

新增三份固定 Linux v6.12.114 主源身份，加入已有 configuration dependency
读取门。完整 assembly 的实际文件逐个核 bytes / SHA256，最终完整源码 inventory
也必须保持。相对 hash22 仅增加这三项，不替换原有 25 项：

| 主源 | Bytes | SHA256 |
| --- | ---: | --- |
| drivers/soc/qcom/Kconfig | 9776 | e58dacc7ba0726a9f50cd63a3c8fe477cdec9910aef8337bb31ad84af34a3936 |
| drivers/soc/qcom/Makefile | 1714 | 9968a6dc2f44fc62eb14432f7a4ef262c70fa784522c09bb8e8430c6fd7a5244 |
| drivers/soc/qcom/icc-bwmon.c | 29794 | 407095c3eec735375e273c4f42cadab23cf5026a609a3efb86e66bd20e610488 |

新 `bwmon_inputs` 保存：

- 外层相同的 profile、23 项请求列表与数量；
- baseline / effective 配置摘要，以及 BWMON 的明确 presence / m；
- 实际 modules.builtin 的摘要和该模块未内建的有限检查；
- 同次已核三份主源身份、源码驱动名 `qcom-bwmon`；
- 全 23 模块通过原签名和闭包门后，才附入真实选定
  `icc-bwmon.ko` 行的公开 / installed 字节、路径、depends、vermagic、signature。

此时 QCE 子 receipt 的 `module_profile`、`requested_modules`、
`requested_module_count` 也使用相同外层 23 项集合。旧 hash22 调用的默认值和
输出仍为 22 项，其配置、built-in 和算法字段保持原义。

以下 BWMON 字段始终为 false，不被生产构建提升为原生消费成功：

- `native_binding_qualified`
- `native_mmio_observed`
- `native_traffic_accounted`
- `native_irq_observed`
- `native_icc_request_observed`
- `physical_or_guest_qualification`

固定驱动 probe 会建立 regmap、取得 IRQ、读取 OPP 带宽上下界、申请 IRQ 并
启动监视器；这些是后续正常 guest 必须实际执行的路径。交付模块或观察到绑定，
都不等于测得 CPU / cache 流量、产生 IRQ 或完成实际 ICC 请求。
QEMU 的参考计数注入和被动控制模式也不能替代这些独立资格。

### 普通验证与构建安排

新增普通方法复用已有自有字节 / 命令夹具，检查四种显式模式、
请求配置不变、m / 非 builtin 拒绝门、QCE receipt 的外层集合、
三主源实际读取、23 项进入原验证调用、漏模块 / 第 24 依赖 / 假历史拒绝、
早期失败不发布，以及 CLI 互斥。命令夹具不运行 OpenSSL，也不证明真实密码学闭包。

正常 workflow 的 build 调用改为显式新选项；原 normal / -O、source-only
43 操作、完整 Image / modules 构建、私钥清理、公开文件门和诊断保留规则不变。
只有正常同次构建的实际回执才能确定请求集合是否闭合。
后续消费者仍需明确选择并验证新 profile；旧 15 / 21 / 22 入口不得静默接受 23。

固定来源：

- [Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Kconfig)
- [Kbuild](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Makefile)
- [驱动 probe 与控制路径](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/icc-bwmon.c)


## 默认关闭的 MSM28 公共模块交付 profile

显式 build 选项 `--qce-hash-bwmon-msm-modules` 选择
`usb-qce-hash-bwmon-msm28-v1`，与原三个模块选项互斥。没有选项仍是原
15 模块；USB21、hash22、BWMON23 的固定集合、默认值、原子 receipt 和验收含义
保持不变。该选项不修改 recipe、43 项装配操作、内核配置请求、DT 或 guest。

| 交付模式 | 固定请求集合 | public_files | 包含 bundle.json 的公共叶 |
| --- | --- | ---: | ---: |
| usb-qce-hash-bwmon23-v1 | 原 hash22 + icc-bwmon.ko | 29 | 30 |
| usb-qce-hash-bwmon-msm28-v1 | 原 BWMON23 顺序 + 下列五项 | 34 | 35 |

新增五项按以下顺序追加；顺序是 artifact 请求顺序，不是模块加载顺序：

1. `msm.ko`
2. `mdt_loader.ko`
3. `drm_exec.ko`
4. `gpu-sched.ko`
5. `drm_dp_aux_bus.ko`

这些文件是已安装 MSM 依赖调查收敛出的交付范围。原集合中的
`drm.ko`、`drm_kms_helper.ko`、`drm_display_helper.ko` 和
`drm_panel_orientation_quirks.ko` 继续使用同次构建的原请求条目，不重复追加。
**28 是新构建的固定请求库存，不是提前确认的新产物依赖闭包。**
既有 installed 诊断、modules.order 或 Module.symvers 均不能替代新构建的
实际模块、modinfo、modules.dep 和签名。未来消费者只能从新 manifest 的真实
模块行构造自己的有限加载计划，不能硬编码历史调查的九节点顺序。

### 配置、签名与保留检查

MSM28 复用 BWMON23 的全部配置请求。它另外要求 baseline 和 effective 中
以下四项均明确存在且原值保持：

| 配置键 | 要求 |
| --- | --- |
| CONFIG_DRM | m |
| CONFIG_DRM_MSM | m |
| CONFIG_DRM_MSM_MDSS | y |
| CONFIG_DRM_MSM_DPU | y |

baseline 不符合时，在 olddefconfig 前拒绝，不改成 built-in，不增删 DRM
依赖。原完整配置差分门继续拒绝未知变化；构建后的 MSM 输入检查再次核对这四项。
实际 modules.builtin 不得包含 `drivers/gpu/drm/msm/msm.ko` 或其
`kernel/` 前缀形式。实际选定 MSM 行还必须具有内部名称 `msm` 和安装路径
`kernel/drivers/gpu/drm/msm/msm.ko`。

全部 28 模块进入原 `qualify_modules` 路径：AArch64 ET_REL、PKCS#7 包络、
同次新生成且绑定 Image 的公开证书、真实 OpenSSL CMS 验证、SHA512 签名元数据、
精确 kernelrelease/vermagic、实际 modinfo 与 depmod 闭包，以及模块和公共复制的
前后身份检查。这个函数未增加 MSM 特例。第 29 个未声明依赖、漏模块、重复模块、
坏签名或错误版本继续失败，不自动扩展库存。

历史 module TSV 仍只描述原 15 项；新增模块没有伪造的历史条目。
原私钥清理、完整源码和工具保留、Image/config/certificate 绑定、公共叶白名单和
最终 bundle 封存规则不变。早期失败不能产生 qualified bundle，也不能将
MSM 子 receipt 提升为原生探测或图形执行资格。

固定主源的模块组合可从
[MSM Kbuild](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/Makefile)、
[DRM Kbuild](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/Makefile)
和
[Qualcomm SoC Kbuild](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/soc/qcom/Makefile)
追溯；实际交付仍以上述同次模块验证为准。

### 有限 MSM 输入 receipt

只有显式 MSM28 模式增加 `msm_inputs`，schema 为
`tb371fc-msm-build-inputs-v1`。它记录：

- 与外层完全相同的 profile、28 项请求列表、数量和固定五项追加名单；
- baseline / effective / modules.builtin 的 bytes 与 SHA256；
- 四项配置的实际 presence、值及 `requested_change:false`；
- MSM 非 builtin 检查；
- 全 28 模块通过原共同资格门后，实际 `msm.ko` 行的八个字段：
  `filename`、`name`、`identity`、`installed_identity`、
  `installed_path`、`depends`、`vermagic`、`signature`。

QCE 与 BWMON 子 receipt 的外层 profile、请求列表和数量同样为 MSM28；
其原配置、源码依赖、built-in、算法和测量边界不改变。原 hash22 和 BWMON23
调用仍输出各自原集合。MSM 子 receipt 不引入另一张源依赖表；完整 assembly、
既有固定配置源和最终 inventory 的资格仍由原生产器检查。消费者看到 baseline
摘要只代表生产器声明，不等于消费者重新取得私有 baseline。

以下六个 MSM 字段始终为 false：

- `native_binding_qualified`
- `native_pm_qualified`
- `native_display_qualified`
- `native_gpu_qualified`
- `native_icc_request_observed`
- `physical_or_guest_qualification`

交付 msm.ko 不能单独证明 MDSS 电源恢复、DISPCC/GDSC/RSC 交接、显示扫描、
GPU 固件执行或 ICC 同步完成。一个模块包含的其他子驱动也不因打包成功而获得资格。
本 profile 不删除 DT 依赖、不强行同步 ICC、不设置模型成功值，也不执行模块加载。

### 普通回归与后续构建

原 117 个普通方法逐字保留，新增 9 个方法；126 个方法在源码冻结时尚未执行。
新测试覆盖显式五 profile 和配置请求保持、真实共同模块资格函数的 28 次
CMS / 196 次 modinfo 调用控制流、MSM 行交叉绑定、配置及 builtin 拒绝、
原两子 receipt 的兼容、五个缺失成员、两种实际依赖边界、坏签名/元数据/
模块变化拒绝、历史证据误用拒绝、失败不封存，以及 CLI 互斥。

测试的 ELF、依赖图、证书和命令结果是 authored fixtures。
stubbed CMS 仅证明控制流，不能写成密码学通过；成功构建及 28 个真实签名模块
仍需要下一次正常云端生产 job 验证。这次源候选不改 workflow；发布方可在已审
分支上把原 build 调用显式选择为新选项，复用同一个正常 PR 工作流。独立
`inspect-msm-installed` 命令及其限制原样保留，不是新 profile 的隐式加载器。

## Explicit finite L3 aggregation observation build

The ordinary recipe remains the exact 43-operation recipe, including its
10 copies and 33 patches. Its JSON file is unchanged. A separate, default-off
source selection is available through `--l3-icc-diagnostic` on **both**
`source-check` and `build`. The module profile is independent of this
selection: the historical 15 and explicit USB21, hash22, BWMON23 and MSM28 sets,
their configuration requirements, CMS verification, dependency checks, public
leaf whitelist and retention gates retain their previous meaning.

The selected source plan contains the unchanged 43-operation prefix followed
by exactly one operation 44, `0007-interconnect-observe-l3-init-floor.patch`.
It is a fixed alternative, not support for arbitrary extra operations. The
prefix is bound by SHA256
`a711f242e46815fc07019db3331c14578f95432dfaa942de01fb16ed07d1870f`
over the existing sorted, indented JSON encoding including its final LF. The
patch is 2,992 bytes, SHA256
`82cf7d35fb4b10159b2a9f08a1555d00c0ebeb663fe168fd5bd4dcfe9b3b125c`.
The existing single-target before/check/apply/after gate binds only
`drivers/interconnect/core.c`:

| Target state | Bytes | SHA256 |
| --- | ---: | --- |
| Fixed upstream before the diagnostic patch | 27,357 | `f910bf02fbfd335ebb87558c8146c4896abf0d4c056480fd4d182e25ea5336ff` |
| Patched observation source | 29,584 | `fd7f0bf46a2a8bf9e3a9f84e85a16b505a2aa54564acb2be1a35cc409684b9aa` |

Only the selected prepared-source and bundle records contain
`diagnostic_profile: "icc-l3-floor-observation-v1"`. A diagnostic
build requires a diagnostic source-only receipt with exactly 44 completed,
ordered operations and the exact final operation input, patch digests,
target contract and before/after identities. Its actual retained target is
read and checked. The ordinary path still requires 43 operations and rejects
a diagnostic marker. Missing, mismatched or unknown selection cannot bridge
the two modes. The final preflight retention check repeats the same selected
mode before public sealing. Ordinary receipt fields do not acquire a
diagnostic key; producer source identities naturally describe the new source
revision and the additionally tracked patch.

The current workflow is unchanged in this source candidate. A later,
separately reviewed diagnostic build can add only these two CLI arguments
to its existing source-check and build invocations:

```diff
 python3 -B scripts/research/build/icc_kernel_bundle.py source-check \
+  --l3-icc-diagnostic \
   --kernel-archive "$BUNDLE_WORK/linux-6.12.114.tar.xz" \
   --output "$BUNDLE_WORK/source-check"
 python3 -B scripts/research/build/icc_kernel_bundle.py build \
+  --l3-icc-diagnostic \
   --kernel-archive "$BUNDLE_WORK/linux-6.12.114.tar.xz" \
```


All remaining build arguments, including the selected module-profile flag,
continue unchanged. The diagnostic image and modules must be newly built and
qualified together under the existing certificate and signing gates. An older
qualified bundle does not acquire this diagnostic merely because its
producer source has been reviewed.

### Observed fields and finite output

The patch observes one existing call site in `apply_constraints()`.
Under the existing `icc_bw_lock`, it accepts only the
`qcom,sm8250-epss-l3` provider's master 10000 to slave 10001 pair
using `icc_std_aggregate`. It neither changes the request list,
bandwidth values, tags, enabled flags, global synchronized state nor the
provider callback's return. It performs no new MMIO access or provider call.
The initial and synchronization self-set calls do not pass through this
observation, and other ICC providers do not consume its budget.

Each selected callback has one `TB371FC_L3_ICC_DIAGNOSTIC_V1 phase=before`
record and one `phase=after` record with the same monotonic `call`
ordinal. The before record contains:

- The source/destination IDs and current path request's device name, tag,
  enabled flag and stored peak.
- The maximum stored peak among the enabled requests actually scanned,
  the first device/tag attaining that maximum, the scanned and enabled counts,
  and `scan_complete`. If every enabled peak is zero, the maximum
  remains zero and the maximum-device field is `-`.
- The actual destination `init_peak`, global `synced_state`
  as `synced`, and destination `aggregate_peak` after the
  existing aggregation. Peak units are decimal kB/s, as marked by
  `units=kBps`.

The after record contains the original `set_rc` and resulting
destination peak. A zero callback return does not prove an effective clock,
hardware bandwidth, physical state or successful end-to-end consumer run.

The image logs at most 128 target callbacks, two records per callback, and
one explicit `phase=budget_exhausted limit=128 complete=0` record
on the next matching call. Later calls still execute normally. Each
observation processes at most 64 request entries. Detecting another entry
sets `scan_complete=0`; the partial maximum must not be interpreted
as the complete request maximum. Device names are limited to 24 bytes and
the fixed formats keep each record below 512 bytes. Boot requests for other
ICC nodes spend none of this budget. Earlier requests for this same L3 pair
do count, so absent or exhausted-window evidence remains unproven.

### Joining the first native CPUFreq window

The existing PID1 emits the complete `record=begin seq=0 domain=0 index=3`
record to `/dev/kmsg` before changing policy0's limits and emits
`record=transition seq=0` after its bounded completion check.
Use that unique serial interval, the actual request device/tag, and a complete
before/after pair to identify the relevant observation. A trace event's
executing vCPU is not the policy identity: an MMIO record emitted by vCPU 7
does not change seq0 into a policy7 request. Concurrent or missing records
must not be resolved by guessing.

The actual L3 index remains evidence from the same retained MMIO trace; this
patch does not read or manufacture it. The LUT values remain evidence from
the same original probe reads. Preserve the existing strict trace selection
and failure result. In the fixed OSM-L3 source, the callback converts the
destination peak using `peak * 1000 / buswidth`, searches the
already read LUT and issues the performance-state write. For this SM8250
EPSS path the source node's bus width is 32. A complete diagnostic can
distinguish these cases without changing the algorithm:

- If synchronized is false, the aggregate equals the larger initial floor,
  and the raw request maximum would select a lower LUT index, the initial
  floor explains that callback's higher index when the actual trace agrees.
- If raw requests would already select the observed high index, the presence
  of an initial floor is not proof that it caused the high index.
- If synchronized is true or the observed aggregate/return/LUT does not support
  the proposed chain, retain those actual values and investigate the
  different path; do not report a floor explanation.
- Missing pairing, a partial request scan, an exhausted budget or ambiguous
  cross-stream association provides no causal qualification.

This diagnostic does not identify which unrelated provider prevents global
synchronization. It does not change the complete DT, release pending
providers, force synchronization, clear a floor, replace the strict expected
sequence, or reinterpret static AOP resource metadata as live state.
Logging adds bounded work and serial output, so this is an observation image,
not a claim of identical timing to an image without the diagnostic.

The primary sources are fixed Linux v6.12.114 commit
`85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e`:
[ICC core](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/core.c),
[OSM-L3](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/qcom/osm-l3.c),
[QCOM CPUFreq](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/cpufreq/qcom-cpufreq-hw.c)
and [OPP core](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/opp/core.c).
The PID1 interval is fixed by
[the 149c consumer source](https://github.com/cyjin-yl/TB371FC-6.12/blob/149c17be27a04e73b46bea106e8d7ccf26897da3/scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer_init.c).

Five additional ordinary host methods cover explicit selection, exact
preflight/retention and mode mismatch, CLI selection for both phases, failed
source/build receipt flags, and the actual patched C observer/callback text.
The C fixture uses symbolic host structs, list/OF/printk stubs and an inert
provider callback. It checks the three distinct peak states, disabled
requests, the 64-entry boundary, the 128-callback budget, unrelated providers,
bounded names, unchanged inputs and original callback error propagation.
It is not a kernel, guest, physical model or second aggregation validator.

The original 126 test methods remain unchanged. The five new methods are
authored source at this checkpoint, not an execution result. The existing
normal and optimized test invocations will discover them. As with the older
C fixtures, the new method requires a real host C compiler and fails if
`cc` is unavailable; it does not skip. The current workflow's host
tests precede its apt dependency-install step, so this requirement is
explicit rather than hidden by an environment-dependent skip.


## Separate L3 memory snapshot profile

The new explicit diagnostic profile is
`icc-l3-floor-memory-snapshot-v1`, selected with
`--l3-icc-memory-snapshot` in both `source-check` and `build`.
It is mutually exclusive with `--l3-icc-diagnostic`, which continues to select
the unchanged `icc-l3-floor-observation-v1` printk profile. Omitting both
options still selects the original 43-operation source recipe. The module
profile remains an independent explicit selection; the normal workflow uses
the existing MSM28 profile and the memory snapshot option in both stages.

This is a producer-only change. It reduces the synchronous console work
performed by the three L3 observation sites. It does not establish that the
old `pr_info` calls caused any retained timeout, that a UART clock was
available, or that a new kernel will reach PID1. No consumer, PID1, DT,
QEMU argument, FD contract, 184-record acceptance rule, strict CPU/L3 check
or guest deadline is changed here. There is no runtime capture or guest
qualification at this source checkpoint.

### Reproducible source and configuration selection

The base JSON recipe and its first 43 operations remain byte-for-byte
unchanged. The new option adds a different fixed operation 44:
`0008-interconnect-snapshot-l3-init-floor.patch`, applied directly to the
same upstream `drivers/interconnect/core.c` as the old `0007` patch.
The two operation-44 alternatives are never applied together. The producer
checks the entire target before and after patching, the patch bytes, the
source-only target inventory, and the complete assembled-source retention.
The old `0007` patch is unchanged and remains selectable.

A source-only preflight for one transport cannot enter a build selecting
the other transport or no transport. Its explicit diagnostic profile,
exact operation receipt and retained target must match the build selection.
The memory profile additionally re-reads the actual retained baseline
configuration and its fixed debugfs dependency sources. It checks the
following four literals in both the baseline configuration and the effective
configuration produced by the existing `olddefconfig` step:

| Configuration symbol | Required explicit value |
| --- | --- |
| `CONFIG_DEBUG_FS` | `y` |
| `CONFIG_DEBUG_FS_ALLOW_ALL` | `y` |
| `CONFIG_DEBUG_FS_DISALLOW_MOUNT` | `n` |
| `CONFIG_DEBUG_FS_ALLOW_NONE` | `n` |

An absent symbol is unknown and fails this profile. Duplicate symbols,
module values, other choices and noncanonical substitute values also fail.
The profile does not enable debugfs, change its default access mode, add a
Kconfig request or relax the existing configuration-delta checks. The
preflight checks the actual baseline extracted from the already fixed
baseline Image; the build checks the actual effective `.config` before
kernel compilation. Both checks require the same four values. A failure
remains a failed source/build receipt, with no public bundle qualification.

The finite `l3_memory_snapshot` input receipt identifies the configuration
bytes and phase (`baseline` or `effective`), the explicit presence/value of
each option, and the actual retained source identities. The two source
contracts are fixed at Linux v6.12.114 commit
`85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e`:

| Source | Bytes | SHA-256 |
| --- | ---: | --- |
| `lib/Kconfig.debug` | 102474 | `34f3bbb0b347005aa63f04536a3acc61e1c973a2985992de3ee899b3e6744942` |
| `fs/debugfs/inode.c` | 28962 | `f1bd82eac1ef786cfb153db4a41b9cd16a7eaa949a42bd25dfdbf4f7528a255e` |

The first file defines the compile-time access choice. The second registers
the filesystem and handles the actual `debugfs=on`, `no-mount` and `off`
boot option. Their fixed identities are checked against extracted source in
both source-only and full assembly. They are additional observed dependency
files, not additional source operations. The existing full source inventory,
actual Image/config binding, same-build signing, module ABI and dependency
closure, private-key cleanup and public-leaf whitelist still apply unchanged.

These checks establish compiled capability and its default access mode
only. A producer cannot know a future kernel command line, mount result,
permission/lockdown result, actual snapshot contents or whether userspace
will execute. Accordingly, `runtime_cmdline_checked`,
`debugfs_mount_checked`, `snapshot_capture_observed`,
`consumer_extraction_qualified`, `synchronous_console_cause_proven` and
`physical_or_guest_qualification` are all false. The receipt lists the
remaining consumer checks instead of inventing successful runtime facts.
No actual value for these four configuration symbols is inferred from their
Kconfig defaults or from an earlier bundle's configuration hash.

The normal source/build invocations now explicitly select the memory
profile. To reproduce the old transport, select `--l3-icc-diagnostic` in
both invocations instead; all the remaining source, toolchain, output and
module-profile arguments retain their existing meaning. An older qualified
bundle does not acquire either transport by changing its label.

### Capture contract and exact payloads

The three sampling positions are the old observer's `before`, its matching
`after`, and the single budget-exhaustion notification. All their format
strings and arguments are unchanged, including
`TB371FC_L3_ICC_DIAGNOSTIC_V1`, the request device/tag, maximum device/tag,
raw and aggregate peaks, initial floor, synchronized state, scan completeness
and provider return value. The observation still selects only the existing
EPSS-L3 master 10000 to slave 10001 pair with `icc_std_aggregate`.
It leaves the original `p->set` call, return value and error path intact.

Each formatted payload is copied immediately into a static 72 KiB byte
pool while the caller holds the existing `icc_bw_lock`. No device, request
or name pointer is retained. There is no allocation, printk, tracepoint,
workqueue, userspace copy or explicit console operation in the new append
function. Formatting remains bounded: a 512-byte temporary buffer permits
at most 511 payload bytes including the final LF. The original two fixed
formats have upper bounds of 358 and 115 bytes, and the budget
line is 73 bytes. Thus 128 complete pairs plus that line require no more
than 60,617 payload bytes. The byte-pool limit is enforced independently.

The original limits remain 128 callback pairs, 257 committed records and
64 scanned requests per observation. The original name precision remains
24 bytes. Only complete formatted records are committed. Record, byte,
format-length, missing final LF or embedded LF failure sets a sticky
`capture_failed` flag and retains the earlier committed prefix; later
diagnostic appends stop. Provider calls and their original results continue.
No ring wraps, no record is overwritten, and no reader resets or clears
the capture budget.

This representation is a contiguous LF-delimited byte stream plus a
committed-record count, not an array of record descriptors. The append
function rejects embedded LF before committing a record. A future consumer
must independently check the header's exact bytes and record count against
the payload and physical LF count, and reject an embedded separator,
unterminated record or bound mismatch. Neither the header nor the byte
pool alone is a completion attestation.

An `after` payload is emitted only if the original callback returned.
Neither snapshot creation nor EOF manufactures a matching `after`, a
completion record, a synchronized state or a successful callback. If the
callback blocks while holding the ICC mutex, opening the snapshot can
report unavailable rather than waiting behind it.

### Read-only per-open snapshot

The patch registers only
`interconnect/tb371fc_l3_memory_snapshot` under the existing ICC debugfs
directory, with mode `0400` and no write operation. If the directory or
file cannot be created, the diagnostic endpoint is unavailable; the core
initialization and provider paths keep their original behavior. There is no
fallback to printk, tracefs or another filesystem.

Each open first allocates a private, bounded snapshot with `kvzalloc`
outside the ICC mutex. It then uses `mutex_trylock`, copies only the
committed payload prefix and its finite counters, and releases the mutex.
A busy lock returns `-EAGAIN`; allocation failure returns `-ENOMEM`.
Counters outside the fixed byte/record bounds return `-EIO` before any
copy. There is no lock wait and no allocation under `icc_bw_lock`.

The header is formatted after unlocking. It has the following fixed form,
where the three decimal values are observations from that open:

    TB371FC_L3_ICC_MEMORY_SNAPSHOT_V1 committed_records=N committed_bytes=B capture_failed=F

The header is followed immediately by the original payload bytes, in
capture order. The counters are bounded before formatting: `N <= 257`,
`B <= 73728`, and `F` is a boolean converted to 0 or 1. The largest header
is therefore exactly 95 bytes including LF, below its 256-byte buffer.
`F=1` marks a capture failure; `F=0` is not proof of complete execution or
a complete request history.

Debugfs inode `i_size` is not this per-open snapshot length. A future
consumer must perform a bounded read through EOF and validate the header's
actual payload bytes and records, rather than treating a stat size as proof.
Reads use `simple_read_from_buffer` on this private copy. They neither
hold nor acquire the ICC mutex, and later captures cannot change an
already open file's contents or EOF. Each release frees its own allocation
and clears its private pointer. The fixed upstream `nonseekable_open`
only removes seek/pread/pwrite modes and returns zero; there is no later
open-failure branch that abandons the allocated snapshot. A second open
may observe a later committed prefix, but cannot clear the global pool.
There is no write, clear, retry worker, event-budget reset or automatic
replay operation.

The 256-byte header buffer and the 72 KiB payload bound also bound each
open's private data. Read errors remain read errors. A reader must preserve
an incomplete or unavailable result rather than interpreting a short
history or EOF as complete execution.

### Future extraction boundary

No extraction program is implemented in this producer change. A future
consumer must explicitly select this transport, check its actual command
line and mount/access result, and bind the read bytes and the independent
diagnostic result to its retained inputs. It must also verify the snapshot
header, all bounds, `capture_failed`, pair completeness and exhaustion.

In particular, the payloads now contain neither original printk timestamps
nor original serial positions. Re-emitting them later with a userspace
timestamp would not recover their capture time. They must not be passed
to an existing contemporaneous kernel/CPU/MMIO window parser as if they
were live printk observations. A future format must identify the bytes as
a kernel-memory snapshot and keep capture order distinct from transport
order and from cross-CPU causality.

Boot calls can consume the finite budget before PID1; opening the file
does not grant a fresh budget. If the kernel never reaches a safe extraction
point, no snapshot has been observed. This change does not promise recovery
from a blocked boot, retained UART clocks, a synchronized ICC fabric, an
effective L3 clock, physical bandwidth, or an explanation for a historical
timeout.

### Source and host-test scope

Seven additional ordinary methods cover:

- Explicit default/old/new transport isolation, unchanged base operations
  and modules, and byte-exact old sampling payloads and callback placement.
- Actual temporary configuration/source files, all four missing or wrong
  configuration literals, duplicate symbols, source mutation and symlink
  rejection.
- Complete preflight/profile/operation/config/source binding, typed receipt
  facts, mode mismatch and later file mutations.
- Explicit CLI selection in both phases and rejection of combined selectors.
- Failed source/build receipts with original errors and no early qualification.
- The effective configuration gate before any kernel/module compilation.
- The actual new C functions compiled against small authored host
  allocation/lock/VFS/list/OF/provider interfaces.

The C method uses separate bounded processes for capture/budget behavior,
per-open snapshot consistency, allocation/trylock/read failure, line-length
failure, record exhaustion, byte-pool exhaustion, embedded LF and the
maximum header. It checks that the original callback still runs and returns
its error after a capture failure, that an unmatched before stays unmatched,
that names were copied at capture, that snapshots are released, and that
no user read happens with the fixture's ICC mutex held. The interfaces are
symbolic host fixtures, not kernel ABI, real debugfs, a mounted filesystem,
concurrency scheduling or a second guest run. A real host C compiler is
required; the method fails instead of skipping when `cc` is unavailable.

The old 131 methods remain byte-for-byte unchanged. The combined 138 methods
are authored at this checkpoint and have not been executed here. The normal
workflow retains its ordinary and optimized invocations of the same test
entrypoint. Only a later normal producer build can establish real kernel
compilation and a new signed bundle; source review or host fixtures alone
do not do so.

Primary implementation references at the same fixed Linux commit are
[ICC core](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/interconnect/core.c),
[debugfs API](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/linux/debugfs.h),
[debugfs access and registration](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/debugfs/inode.c),
[buffer reads](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/libfs.c),
[nonseekable open](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/fs/open.c),
[allocation declarations](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/linux/slab.h)
and [debugfs configuration](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/lib/Kconfig.debug).


## Explicit Venus-core installed-closure delivery

This extension has one explicit build selector, `--venus-core-modules`, and
one new module profile, `usb-qce-hash-bwmon-msm-venus-core-v1`. It starts from
the fixed MSM28 inventory and requests exactly this additional installed
root:

    kernel/drivers/media/platform/qcom/venus/venus-core.ko

The number of delivered modules is an output of the build. This profile
does not mean “MSM28 plus three Venus modules,” and it does not predict the
number of additional dependencies. `venus-dec.ko` and `venus-enc.ko` are
not additional requested roots. A file outside the fixed 28 is selected
only when it belongs to the observed Venus-core hard-dependency closure.

The first version requires the existing `--l3-icc-memory-snapshot` source
profile in the build and its source-check receipt. The original 43 source
operations and the exact operation 44 (`0008`) are retained. The recipe
JSON, old `0007` transport, and old 15/21/22/23/28 selectors are unchanged.
The new flag is mutually exclusive with all existing module flags. Calling
the old fixed-inventory function with the dynamic profile remains an error;
the common module qualifier accepts this profile only with a validated
selection discovered from the installed tree.

The intended normal producer invocation changes only the module selector:

```sh
python3 -B scripts/research/build/icc_kernel_bundle.py source-check \
  --l3-icc-memory-snapshot \
  --kernel-archive "$BUNDLE_WORK/linux-6.12.114.tar.xz" \
  --output "$BUNDLE_WORK/source-check"

python3 -B scripts/research/build/icc_kernel_bundle.py build \
  --l3-icc-memory-snapshot \
  --venus-core-modules \
  --kernel-archive "$BUNDLE_WORK/linux-6.12.114.tar.xz" \
  --toolchain-archive "$BUNDLE_WORK/toolchain.tar.xz" \
  --binutils-archive "$BUNDLE_WORK/binutils-2.44.tar.xz" \
  --source-check-receipt "$BUNDLE_WORK/source-check/prepared/prepared-source.json" \
  --output "$BUNDLE_WORK/build" \
  --jobs 2
```

The normal producer workflow selects this mode after the same source
preflight and retains its fixed public inputs and post-seal MSM inspection.
Source review alone does not qualify a new kernel/module bundle or artifact.

### Configuration and primary-source binding

The producer requires explicit `CONFIG_VIDEO_QCOM_VENUS=m` in both the
retained baseline and effective configurations. It never changes the value.
The effective invariant is added to the existing configuration checks; the
new root must also be absent from `modules.builtin`, accepting neither the
`drivers/...` nor `kernel/drivers/...` built-in spelling.

The new configuration recipe adds these three exact assembled-source
identities to the existing dependency-source check. The full-source
inventory is still rechecked before sealing.

| Fixed v6.12.114 source | Bytes | SHA-256 |
| --- | ---: | --- |
| `drivers/media/platform/qcom/venus/Kconfig` | 518 | `5071ad606f722c5ef50c1db799c6667366051dd261ec328fa119d74326eb862b` |
| `drivers/media/platform/qcom/venus/Makefile` | 511 | `819838fb7a556484f31ae00a60abe922d9eabca0edbc62b7d647c9875c142b66` |
| `drivers/media/platform/qcom/venus/core.c` | 25461 | `cf0dfba57615501ffd43e51367a6bc203402263b370fbc0ef9411b9701c69699` |

The fixed upstream commit is
[`85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e`](https://github.com/gregkh/linux/tree/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e).
Its [Kconfig](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/Kconfig)
and [Makefile](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/Makefile)
define the modular build. The module entry and probe are in
[`core.c`](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/core.c).
These source identities establish the build contract; they are not evidence
that a driver ran.

The existing source-only preflight still qualifies its original target set
and the memory transport. The added Venus files are checked in the complete
assembled source before compilation, through `config_dependency_sources`.
The preflight is not relabelled as having independently inspected those
additional files.

### Installed-tree discovery and common qualification

The ordinary build already runs `make Image modules` followed by a complete
`modules_install`. Discovery starts after that installation and before any
public module is qualified. It does not call the separate
`inspect-msm-installed` command, which requires an already sealed bundle
and a removed private signing key.

Discovery reads the same release's `modules.dep` once through the bounded,
no-follow file reader. It indexes canonical installed paths and normalized
module names. The fixed 28 filenames must each resolve uniquely, and the
MSM path remains exactly `kernel/drivers/gpu/drm/msm/msm.ko`.

For each newly reached Venus-core dependency, the producer:

1. Reads the installed file and retains its identity and directory/inode
   token.
2. Copies those exact bytes into a private temporary directory.
3. Runs the retained, previously identified host `modinfo` on that copy,
   reading only `name` and `depends` for discovery.
4. Resolves every dependency name uniquely in the same `modules.dep`
   index, and visits the union of the two graph edges.

The executable's resolved bytes and inode are retained while its original
pathname is used for execution. This preserves the existing `modinfo`
multicall alias contract.

The modinfo and depmod Venus-root reachable sets must be equal. Their
direct edges may differ: `modules.dep` can include transitive edges that
are not in the module's direct `depends` field. Both graphs remain in the
receipt. Their union must also be acyclic. A cycle formed only by combining
the two individually acyclic graphs is a rejection.

The resolved inventory is the old 28 filenames in their unchanged order,
followed by the new Venus closure paths in deterministic path order.
Dependencies of the original 28 are checked against this resolved
inventory; an unrelated outside dependency is rejected rather than used
to expand the public set. The public `load_order` is a separate,
dependency-first topological order over the **union of both graphs for
all selected modules**. Inventory order is not presented as load order.

Every selected file then goes through the existing common qualifier:

- AArch64 ELF64 little-endian `ET_REL`, release and exact vermagic.
- Real OpenSSL CMS verification against the newly generated certificate,
  with the original `-nointern` and certificate binding.
- All seven original modinfo fields and signature metadata.
- Modinfo and depmod closure within the selected set.
- Historical-byte rejection for the original 15, copy identity checks,
  and final installed/public retention.

The discovery `name`, dependency list and installed identity must agree
with that common qualification. The root and every dependency inherit the
same signature and ABI requirements. Successful discovery alone cannot
seal a public artifact.

Discovery uses the existing finite limits: at most 64 selected modules,
depth 32, and 512 combined graph edges; a `modules.dep` input of at most
16 MiB, 32,768 rows and 16,384 bytes per row; paths of at most 512 bytes;
individual modules of at most 64 MiB; and at most 256 MiB of installed
module reads in each discovery or retention phase. Each modinfo field is
bounded to 4,096 bytes, each command to 10 seconds, and a discovery/readback
phase to 240 seconds. These are rejection limits, not predictions about
the real module count. The selection receipt itself is limited to 256 KiB.

Temporary discovery copies are removed before the selection is returned.
Installed modules, `modules.dep`, the modinfo target and its alias
resolution are rechecked after discovery and again before public sealing.
A same-byte replacement with a different inode fails the retention gate.
The original build `finally` still removes the signing key on every
success/failure path. Failure leaves an unqualified diagnostic receipt and
cannot rename `public.pending` into the public artifact.

### Manifest and downstream admission

The outer bundle schema remains `tb371fc-icc-kernel-bundle-v1`, with the
new explicit module profile. Let `N` be the actually qualified module
count. `public_files` contains exactly `N + 6` regular leaves: the
`N` modules plus Image, config, public certificate, Module.symvers,
modules.builtin and modules.order. After the manifest is written, the
public directory has `N + 7` leaves. The manifest does not hash itself.

The additional `venus_core_inputs` receipt uses
`tb371fc-venus-core-build-inputs-v1`. It records:

- The exact requested root, actual resolved count and ordered filenames,
  and the additions beyond the original 28.
- Baseline/effective config and built-in inventory identities, explicit
  unchanged modular configuration, and the three retained source identities.
- The real qualified Venus-core module row, including its installed path,
  public/installed identities, dependencies, vermagic and CMS facts.
- A `tb371fc-venus-core-module-selection-v1` selection containing both
  complete selected graphs, both root reachable sets, the union load
  order, metadata-output identities, installed input identities and bounds.
- Final installed-file and modinfo executable retention.

For compatibility with existing receipt shapes, the QCE, BWMON and MSM
subreceipts retain their schemas and original input facts, while their
outer `module_profile`, `requested_module_count` and `requested_modules`
identify this same resolved cohort. In this profile those fields report
the discovered inventory, not a predeclared fixed count. The actual
request is separately fixed by `requested_root`.

The post-seal `inspect-msm-installed` command accepts the new profile only
after validating its resolved selection, public/config/source/retention
crosslinks, and all three subreceipts' outer cohort fields. It still
inspects the **MSM root** with its original bounded CMS/modinfo routine;
it does not change its root to Venus, rewrite the bundle, or claim a
second Venus probe. Old profile admissions and reports remain unchanged.

A future consumer must explicitly admit this new profile and its dynamic
inventory. Old 28-file admission must continue to reject an expanded
bundle. Built-in provider state, soft dependencies, device binding and
firmware availability are outside the two hard-dependency graphs.

### Input and runtime boundaries

No new external binary input is introduced. The normal source build uses
the existing fixed public kernel, GCC and binutils archives and the same
already-declared repository baseline/source inputs. The additional modules
are outputs of that build's installation. The fresh signing key is the
existing locally generated Kbuild key, removed under the original policy.
This extension neither locates nor downloads Venus firmware, accesses a
device, uses a private dump, or adds a firmware argument to the producer.

The receipt keeps all of these false:
`module_load_executed`, `native_probe_qualified`,
`firmware_loading_qualified`, `pas9_qualified`,
`hfi_initialization_qualified`, `video_session_qualified`, and
`physical_or_guest_qualification`. `external_firmware_input_added` is
also false. These flags describe this delivery operation.

The fixed [probe implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/core.c)
still has synchronous resource, firmware/PAS, HFI initialization and
runtime-PM gates. For SM8250's HFI6 path, the non-1XX codec-enumeration
shortcut does not eliminate those earlier and final probe gates. The
[firmware implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/firmware.c)
and [HFI implementation](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/media/platform/qcom/venus/hfi_venus.c)
remain independent follow-up work. A module's presence, metadata,
signature, registration or driver symlink is not a completed probe.

### Authored test coverage

The original 138 ordinary test methods are preserved verbatim. Fourteen
new independent methods bring the authored total to 152. They cover
explicit selection and memory-only admission, actual installed-file
discovery with different resolved counts, unequal direct edges with equal
root closures, union-only cycles, ambiguity/missing/symlink/budget
rejections, the old-28 boundary, typed selection tampering, actual
configuration/source reads, qualified receipt links, common signature/ABI
failure paths, late byte/inode/alias changes, and unchanged post-seal MSM
inspection scope.

One method exercises the real producer `build` control flow with authored
compilation/source/toolchain boundaries. It requires installation before
discovery and discovery before the common qualifier; performs real
configuration, Image IKCONFIG, module-file, graph, copy and retention
checks; checks `N + 6` and `N + 7` leaves; and proves that a same-byte late
inode replacement blocks sealing while the key cleanup still runs.
Another failure fixture preserves the original error and cleanup path.

These fixtures use ordinary temporary files and explicit command stubs.
They do not perform kernel compilation, real CMS authentication of the
authored signature bytes, a module load, firmware execution or a guest
probe. No test has been executed while preparing this candidate. The
existing normal and optimized test entrypoints must run in the later
normal source/build CI before any runtime claim is made.
