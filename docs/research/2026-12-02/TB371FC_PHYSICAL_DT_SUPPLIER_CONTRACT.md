# TB371FC Physical DeviceTree Reserved-Memory and Platform-Supplier Contract

Captured date: 2026-12-02 UTC (`owner-android-readonly-dt-observation-and-cross-project-comparison`).

This document records the sanitized, strictly read-only DeviceTree and `sysfs`
driver-binding facts observed on the physical Lenovo TB371FC tablet (`kona` /
Snapdragon 870 / `SM8250`, running Android `Linux 4.19.157-perf+ aarch64`) and
aligns them against:

1. [`TB371FC-6.12`](https://github.com/cyjin-yl/TB371FC-6.12) sealed runtime DTB
   `board-model-geni-console-rpmh-cx-hwen-v1.dtb` (`127,416` bytes, SHA256
   `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476`),
2. [`qemu-tb371fc`](https://github.com/cyjin-yl/qemu-tb371fc) explicit reference
   supplier models (sealed [PR #111](https://github.com/cyjin-yl/qemu-tb371fc/pull/111)
   board runtime `e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8`),
3. `UniXNU-tb371fc` Route-A ARM64 physical memory and IOKit provider invariants.

The machine-readable companion contract is
[`tb371fc_physical_dt_supplier_contract.json`](../../scripts/research/system-kernel/research7-rpmh-clock/tb371fc_physical_dt_supplier_contract.json)
(`27,976` bytes, SHA256 `88d1e052cdbbc30167f6029255866acb8287f1479ab70888fd6adc1ac53e8ce9`).

## Scope and safety boundaries

- **Read-only sysfs/procfs collection only**: Only `/sys/firmware/devicetree/base`
  nodes and `/sys/bus/*/drivers` bindings were read. No partition writes,
  bootloader changes, or direct `/dev/mem` MMIO register reads were performed.
- **Zero sensitive identifiers**: Serial numbers, Wi-Fi/Bluetooth MAC addresses,
  IMEIs, attestation keys, accounts, and raw firmware payloads are excluded.
- **Honest qualification boundary**: Observing DT structure on Android `4.19.157-perf+`
  does not prove Linux `6.12.114` booting on physical TB371FC hardware
  (`physical_linux_612_boot_tested: false`), nor does it turn synthetic QEMU
  reference tables into captured silicon firmware (`physical_firmware_payloads_dumped: false`).

## Root board identity and system RAM

| Property | Physical TB371FC (`4.19.157-perf+`) | Sealed Linux 6.12 DTB (`80e2d71e…`) | Cross-project rule |
|---|---|---|---|
| `model` | `Qualcomm Technologies, Inc. kona QRD` | `Lenovo TB371FC (Linux 6.12 display and input integration)` | Do not infer non-TB371FC QRD peripherals from the generic vendor `model` string |
| `compatible` | `qcom,kona-qrd`, `qcom,kona`, `qcom,qrd` | `lenovo,tb371fc`, `qcom,sm8250` | Bind board quirks to `lenovo,tb371fc` while retaining `qcom,sm8250` SoC suppliers |
| `qcom,msm-id` | `<0x00000164 0x00020001>` | Omitted in mainline-style root | SoC ID `0x164` (`SM8250` v2.1 / Snapdragon 870) |
| `qcom,board-id` | `<0x0000000b 0x00000000>` | Omitted in mainline-style root | QRD board type `0x0b` |
| `/memory/reg` bank 0 | `0x0000000080000000` (`0x3bb00000`) | `0x0000000080000000` (`0x3bb00000`) | Identical lower DRAM window (`0x80000000..0xbbafffff`) |
| `/memory/reg` bank 1 | `0x00000000c0000000` (`0x1c0000000`) | `0x00000000c0000000` (`0x1c0000000`) | Identical upper DRAM window (`0xc0000000..0x27fffffff`) |

## Reserved-memory comparison (35 physical nodes vs. 19 Linux 6.12 nodes)

Physical TB371FC declares **35** child nodes under `/reserved-memory`: **23**
static `reg`-addressed regions (20 non-overlapping `no-map` carveouts plus 3
bootloader display/FPS mapped regions, where `disp_rdump_region@9c000000` aliases
the first 8 MiB of `cont_splash_region@9c000000`) and **12** dynamic `size`-based
`shared-dma-pool` allocations.

### Static `reg`-addressed regions

| Physical DT node | Base | Size | Physical `no-map` | Linux 6.12 DTB node (`80e2d71e…`) | 6.12 `no-map` | Engineering role and cross-repo note |
|---|---:|---:|---|---|---|
| `hyp_region@80000000` | `0x80000000` | `0x00600000` | `true` | `memory@80000000` | `true` | EL2 HYP carveout; never allocate in Linux or UniXNU |
| `xbl_aop_region@80700000` | `0x80700000` | `0x00160000` | `true` | `memory@80700000` | `true` | XBL / AOP firmware RAM |
| `reserved-memory@80860000` | `0x80860000` | `0x00020000` | `true` | `memory@80860000` | `true` | `qcom,cmd-db` (128 KiB); QEMU `rpmh-profile=reference` populates `416efcf6…` |
| `res_xbl_uefi_log_region@80880000` | `0x80880000` | `0x00014000` | `true` | *Absent* | — | XBL UEFI log buffer (`removed-dma-pool`); reserve in future physical DTS / UniXNU |
| `smem_region@80900000` | `0x80900000` | `0x00200000` | `true` | `memory@80900000` | `true` | SMEM 2 MiB heap; QEMU `smem-profile=reference-empty` populates `ffb04af2…` |
| `removed_region@80b00000` | `0x80b00000` | `0x05300000` | `true` | `memory@80b00000` | `true` | 83 MiB TZ / secure firmware carveout |
| `pil_camera_region@86200000` | `0x86200000` | `0x00500000` | `true` | `memory@86200000` | `true` | Camera ICP PIL |
| `pil_wlan_fw_region@86700000` | `0x86700000` | `0x00100000` | `true` | `memory@86700000` | `true` | QCA6390 WLAN firmware region |
| `pil_ipa_fw_region@86800000` | `0x86800000` | `0x00010000` | `true` | `memory@86800000` | `true` | IPA microcontroller firmware |
| `pil_ipa_gsi_region@86810000` | `0x86810000` | `0x0000a000` | `true` | `memory@86810000` | `true` | IPA GSI firmware |
| `pil_gpu_region@8681a000` | `0x8681a000` | `0x00002000` | `true` | `memory@8681a000` | `true` | Adreno A650 zap shader PIL |
| `pil_npu_region@86900000` | `0x86900000` | `0x00500000` | `true` | `memory@86900000` | `true` | NPU PIL |
| `pil_video_region@86e00000` | `0x86e00000` | `0x00500000` | `true` | `memory@86e00000` | `true` | Venus video PIL |
| `pil_cvp_region@87300000` | `0x87300000` | `0x00500000` | `true` | `memory@87300000` | `true` | CVP PIL |
| `pil_cdsp_region@87800000` | `0x87800000` | `0x01400000` | `true` | `memory@87800000` | `true` | CDSP PIL |
| `pil_slpi_region@88c00000` | `0x88c00000` | `0x01500000` | `true` | `memory@88c00000` | `true` | SLPI PIL |
| `pil_adsp_region@8a100000` | `0x8a100000` | `0x01d00000` | `true` | `memory@8a100000` | `true` | ADSP PIL |
| `pil_spss_region@8be00000` | `0x8be00000` | `0x00100000` | `true` | `memory@8be00000` | `true` | SPSS PIL |
| `cdsp_secure_heap@8bf00000` | `0x8bf00000` | `0x04600000` | `true` | `memory@8bf00000` | `true` | CDSP secure heap (`0x8bf00000..0x904fffff`) |
| `cont_splash_region@9c000000` | `0x9c000000` | `0x02300000` | `false` | `memory@9c000000` | `true` | 35 MiB continuous splash / `simple-framebuffer` aperture |
| `disp_rdump_region@9c000000` | `0x9c000000` | `0x00800000` | `false` | *Absent* | — | Downstream display ramdump alias inside `0x9c000000` |
| `dfps_data_region@9e300000` | `0x9e300000` | `0x00100000` | `false` | *Absent* | — | Dynamic FPS bootloader handoff region |
| `boot_log_region@0` | `0xb0000000` | `0x00080000` | `true` | *Absent* | — | Bootloader log carveout (`removed-dma-pool`); reserve before physical boot |

### Dynamic `shared-dma-pool` allocations on physical TB371FC

`adsp_region` (`0xc00000`), `cdsp_region` (`0x400000`), `cnss_wlan_region`
(`0x1400000`), `linux,cma` (`0x2000000`), `mailbox_region` (`0x20000`, `no-map`),
`mem_dump_region` (`0x2800000`), `qseecom_region` (`0x1400000`),
`qseecom_ta_region` (`0x1000000`), `sdsp_region` (`0x800000`),
`secure_display_region` (`0xa400000`), `sp_region` (`0x1000000`), and
`user_contig_region` (`0x1000000`).

## Platform-supplier DT and QEMU model alignment

| Supplier | Physical TB371FC DT & driver | Linux 6.12 DTB (`80e2d71e…`) | `qemu-tb371fc` explicit opt-in | PR #60 baseline -> Converged 6.12 outcome |
|---|---|---|---|---|
| Command DB | `/reserved-memory/reserved-memory@80860000` (`qcom,cmd-db`, `0x80860000/0x20000`, bound to `cmd-db`) | `/reserved-memory/memory@80860000` (`qcom,cmd-db`, `0x80860000/0x20000`) | `rpmh-profile=reference,rpmh-boot-configured=on` | `error -22` (`Invalid Command DB Magic`) -> Clean probe (`416efcf6…`) |
| SMEM | `/soc/qcom,smem` (`qcom,smem`, `smem_region@80900000`, `hwlocks=<... 3>`, bound to `qcom-smem`) | `/smem` (`qcom,smem`, `memory@80900000`, `hwlocks=<... 3>`) | `smem-profile=reference-empty` + `qcom-tcsr-mutex.boot-unlocked-reference=on` | `error -22` (`SMEM is not initialized by SBL`) -> Clean v12 allocator probe (`ffb04af2…`) |
| TCSR Mutex | `/soc/hwlock` + `/soc/syscon@1f40000` (`0x01f40000/0x20000`, `qcom_hwspinlock`) | `/soc@0/hwlock@1f40000` (`qcom,tcsr-mutex`, `0x01f40000/0x40000`) | `-global qcom-tcsr-mutex.boot-unlocked-reference=on` | Unseeded lock state -> Explicit boot-unlocked reference |
| AOSS QMP | `/soc/qcom,qmp-aop@c300000` (`0x0c300000/0x1000`, `qmp_mbox`) + `qcom,aopclk` | `/soc@0/power-management@c300000` (`qcom,sm8250-aoss-qmp`, `0x0c300000/0x400`) | `aop-profile=reference-qdss-vote` | `error -22` (`QMP magic doesn't match`) -> Clean MAIL-v1 probe (`7710db6e…`) |
| IPCC | `/soc/qcom,ipcc@408000` (`0x00408000/0x1000`, `qcom-ipcc`) | `/soc@0/mailbox@408000` (`qcom,sm8250-ipcc`, `0x00408000/0x1000`) | Always present on `tb371fc` | Clean probe -> Active AOP doorbell transport |
| RPMh RSC | `/soc/rsc@18200000` (`drv-0..2` `0x18200000..0x1822ffff`, `drv-id=2`; PM8009 camera rails unbound on 4.19) | `/soc@0/rsc@18200000` (`drv-0..2` `0x18200000..0x1822ffff`, `regulators-0..2`) | `rpmh-profile=reference` + `qcom-sm8250-rpmh.reference-wait-mask-reserved=on` | Blocked by `cmd-db -22` (0 rails) -> Configures all 40 `vreg_*` rails |
| PDC | `/soc/interrupt-controller@b220000` (`0x0b220000/0x30000`, `0x17c000f0/0x60`) | `/soc@0/interrupt-controller@b220000` (`qcom,sm8250-pdc`) | `-global qcom-pdc.reference-version=0x20000` | Clean probe -> Retained clean probe |
| LLCC | `/soc/cache-controller@9200000` (`0x09200000/0x1d0000`, `0x09600000/0x50000`, `kona-llcc`) | `/soc@0/system-cache-controller@9200000` (4 banks `0x9200000..0x9380000` + `0x9600000`) | `-global qcom-sm8250-llcc.enabled-reference=on` | Clean probe -> Retained clean probe |
| SPMI PMIC Arb | `/soc/qcom,spmi@c440000` (5 windows; 10 PMIC SIDs `0,1,2,3,4,5,8,9,a,b` including unused `pmxprairie@8,9`) | `/soc@0/spmi@c440000` (same 5 windows; 8 PMIC SIDs `0,1,2,3,4,5,a,b`) | `spmi-profile=reference,usb-reference=on` + `qcom-spmi-pmic-arb.io-reference=on` | 4x GPIO `read 0x4 failed`, VBUS `-19`, 7x IRQ `-19`/`-ENXIO` -> All digital probes clean (`rtc0` registered; ADC5 retains honest `0x8000` analog boundary) |
| PSCI CPU-idle | `/psci` (`arm,psci-1.0`) | `/psci` (`0x40000004` CPU + `0x4100c244` cluster states) | `psci-cpuidle-reference=on` | Domain `-12` & cpuidle `-22` -> Clean standby-downgrade probe |
| QFPROM | `/soc/qfprom@780000` (`0x00780000/0x5000`, `qcom,qfprom`) | `/soc@0/efuse@784000` (`0x00784000/0x8ff`) | Unseeded default (`qfprom-gpu-enabled=off`) | Clean probe -> Retained clean probe without synthetic fuse words |
