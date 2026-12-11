# Separate ICC kernel and signed module bundle

This recipe builds a new Linux 6.12.114 Image with OSM L3 interconnect support
built in, plus a matching set of 15 newly built and signed modules. It leaves
the existing Image, modules, initramfs, device trees, consumer profiles and
their receipts unchanged. A build result is an input for later consumers:
it does not qualify ICC probe, CPUFreq policies, physical frequencies,
power management, module loading, or any QEMU/physical guest.

The exact recipe is [icc_kernel_bundle.json](icc_kernel_bundle.json).
Its fixed source repository commit is
[920e1db2525283d98831803c4be2ee217c396aa6](https://github.com/cyjin-yl/TB371FC-6.12/tree/920e1db2525283d98831803c4be2ee217c396aa6).
Every original ingredient is read from that Git object and checked by blob
identity, SHA256 and byte count. The current helper, recipe, test, workflow,
README and both context patches have their own before/after identities in each
receipt; they are not described as a recovery of the interrupted local draft.

## Source assembly

The recipe has 41 ordered operations: ten explicit copies and 31 checked
patches. It preserves the original operation 1-40 IDs/order and appends the
fixed CTN730 protocol-header copy as operation 41. R11 and subsequent patch
order remain unchanged.

| Stage | Operations |
| --- | --- |
| R11 base | Five copied sources, then the 21 listed R11 patches |
| TFA 6.12 compatibility | Separate R11 compatibility patch; the original large TFA patch excludes only its incompatible codec Makefile |
| R12/R13 drivers | Touch/pen and CTN730 patches in their recorded order |
| Camera source integration | GT9772, HI1339, S5K4H7 and its binding are copied; explicit S5K4H7 context patch, GT9772/HI1339 wiring and S5K4H7 clock API patch follow |
| R14/R16 | Display-helper dependency and CTN730 GPIO/IRQ corrections |
| Required CTN730 include | Operation 41 copies the fixed protocol header before configuration or compilation |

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

The R17 whole-source assembler is not established by the historical receipts.
In particular, its repository config-fragment patch is not applied to upstream
source as though it were a kernel patch. This recipe extracts the complete,
fixed IKCONFIG from the sealed R17 Image and qualifies its exact hash instead.

## Config and toolchain contract

The source archive is the official linux-6.12.114.tar.xz, 148,721,296 bytes,
SHA256 7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3.
The full baseline config is 297,075 bytes, SHA256
fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30.
The old Image is only an authenticated source for this config; no old Image
or module is reused as a newly built output.

Only these functional config differences are allowed:

- CONFIG_INTERCONNECT_QCOM_OSM_L3 changes from m to y.
- CONFIG_LOCALVERSION changes from "-tb371fc-round17" to "-tb371fc-icc1".

CONFIG_CC_VERSION_TEXT, CONFIG_AS_VERSION and CONFIG_LD_VERSION may reflect
the recorded toolchain. Every other effective olddefconfig difference fails
the gate and is retained in config-delta.json for source review. The recipe
does not silently add, remove or infer capability settings to make a build pass.

The kernel.org GCC 14.2.0 nolibc AArch64 toolchain archive is fixed by URL and
SHA256 53deb48c660f1453ca79fa224d44de1145c8c5377d90040934af063d1b726b29;
the official checksum URL is recorded in the recipe. Compiler target/version,
compiler/binutils files, host tools, package versions, hosted-image metadata
and config differences are recorded. This is a pinned input recipe, not a claim
that Ubuntu package resolution or a fresh signing key is bit reproducible.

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
same options. Its receipt identifies all 41 operations, raw/effective patch
hashes, copied-source prior identities and the resulting target inventory.

The full build requires that successful receipt from the same producer and
checks the retained source-only files. It independently assembles the complete
verified source archive and requires the same operation receipts and target
inventory before compiling. Source, producer, archives and retained outputs
are checked again at final qualification.

The build runs normal in-tree Kbuild Image and modules targets, followed by
normal modules_install with INSTALL_MOD_STRIP=1. It does not synthesize
modules.order or reuse Module.symvers from the old kernel. The final 15 modules
are selected from that official installation, not from pre-existing artifacts.
The complete baseline has 1,118 config symbols set to m; that count is not a
prediction of the number of resulting .ko files or of build time.

The new Image must contain the effective IKCONFIG and the generated public
certificate. modules.builtin must identify icc-osm-l3 exactly once. Every
selected module must have the new exact vermagic, the AArch64 relocatable ELF
header, a PKCS#7 SHA512 signature verified with that exact generated public
certificate, and new bytes distinct from its old sealed counterpart.
Both modinfo and depmod dependency lists must close over the selected set.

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
      --source-check-receipt /absolute/new-source-check/prepared/prepared-source.json \
      --output /absolute/new-build \
      --jobs 2

The GHA job has a 240-minute limit and uses two compilation jobs. Capacity,
duration, compilation, module signatures and closure must be assessed from
the actual run. An unmet source/config/compiler/signature/dependency condition
is a failed attempt with preserved diagnostics.

## Outputs, workflow scope and later use

The successful public artifact has exactly:

- Image, config, Module.symvers, modules.builtin and modules.order.
- signing-certificate.der, containing only the public certificate.
- modules/ with the 15 required signed filenames.
- bundle.json with source, build, config, key-policy and output identities.

The always-retained diagnostic artifact includes ordinary-test stdout/stderr/
exit records, source/build command stdout/stderr and argument receipts, prepared
source receipts, effective config, config differences and the final build result.
It excludes public.pending, source trees, full build/install directories,
signature payload scratch, firmware and every private key. There is no QEMU,
module loading, physical getter, flashing or guest execution in this workflow.

The new workflow's path filters cover only its implementation, recipe,
ordinary tests and dedicated context patches. README-only edits do not initiate
a full kernel build. Feature branches are checked via pull_request; push
builds are limited to main, avoiding a second build for an ordinary branch
push followed by its pull request. Existing workflows and guards are unchanged.
The seven recipe-owned source files do not match the existing R7 or MM8013/KTZ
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
