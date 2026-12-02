# TB371FC Linux 6.12 Platform-Suppliers Reference Diagnostic Convergence

## Actual result

Using the unchanged sealed `kernel02` `Image` (`6.12.114-tb371fc-research7-rpmh-clock`),
the unchanged single-record PID1 `initramfs.cpio.gz` (`55d9dee9…`), the unchanged
runtime DTB (`80e2d71e…`), and the unchanged PR #111 `qemu-tb371fc` board binary
(`e73aa529…`), the new isolated diagnostic runner
[`run_fresh_minimal_record_platform_suppliers_reference.py`](run_fresh_minimal_record_platform_suppliers_reference.py)
converged all **28** platform-supplier probe error lines retained in
[PR #60](https://github.com/cyjin-yl/TB371FC-6.12/pull/60) (`reference/serial.log`
`04dfde3d…`) down to **0**, configured **40** RPMh regulator rails (`0 -> 40`),
verified all three paused QMP `pmemsave` synthetic firmware handoff regions
before `cont`, completed the full nine-marker `TB371FC_FRESH_MINIMAL_V1` ledger,
and reaped QEMU cleanly via QMP `quit` with exit code `0` and an empty owned
process group.

This is a **PASS for the Linux 6.12 record-PID1 diagnostic under explicit
`qemu-tb371fc` platform-supplier reference models**, paired with the sanitized
read-only physical TB371FC DeviceTree contract in
[`TB371FC_PHYSICAL_DT_SUPPLIER_CONTRACT.md`](../../../../docs/research/2026-12-02/TB371FC_PHYSICAL_DT_SUPPLIER_CONTRACT.md).
It does **not** qualify the default `tb371fc` board profile
(`default_board_profile_qualified: false`) or physical TB371FC Linux 6.12 boot
(`physical_device_tested: false`).

| Run | UTC window | Observation | Verdict |
|---|---|---|---|
| PR #60 baseline (`reference/serial.log` `04dfde3d…`) | `2026-12-01 13:28:24–13:28:36Z` | 9 markers passed, but 28 supplier failure lines (`cmd-db -22`, `aoss_qmp -22`, `smem -22`, `psci -12/-22`, SPMI GPIO/RTC/ADC5/temp-alarm/VBUS failures) and 0 RPMh regulators | Baseline anchor (unchanged) |
| Intermediate `platform-suppliers-ref-01` (`61e544e7…`) | `2026-12-02 06:06:56–06:07:11Z` | Paused firmware hashes + 40 RPMh regulators + 5 markers, then synchronous external abort at `geni_i2c_probe+0x2d8/0x630` because live RPMh/interconnect woke built-in GENI I2C while `geni-i2c-enabled` was off | Failed, retained unchanged |
| Converged `platform-suppliers-ref-02` (`834aff76…`) | `2026-12-02 06:08:41–06:08:59Z` | Paused firmware hashes verified, **0** targeted supplier failure lines, **40** RPMh regulators, both SMMUs + `rtc0` + empty UFS controller probed, 9 markers passed, QMP `quit` exit `0`, 145 inputs unchanged | **PASS** within explicit reference scope |

## Paused pre-resume QMP `pmemsave` verification

While QEMU is stopped in `prelaunch` before the sole QMP `cont`, the runner
captures and hashes all three synthetic firmware regions (`2,232,320` bytes
total), removes the temporary binary files immediately so no binary payloads
persist, and verifies that QEMU remained paused:

| Region | Guest physical base | Bytes | Verified SHA256 |
|---|---|---:|---|
| CommandDB (`cmd-db`) | `0x80860000` | `131,072` | `416efcf69817cc7b0465a33724bace31e576040b3ec775e0a184a2d051f8c6f8` |
| AOP message SRAM (`aop-msgram`) | `0x0c300000` | `4,096` | `7710db6e1ce6a491cfcc437385464af84fa2bcf272c65575171d88f7dd4fa2a4` |
| Shared memory (`smem`) | `0x80900000` | `2,097,152` | `ffb04af24ae4463ce841fee8f340ae0b1da5c7c72d102784a8689bc1cd904a3d` |

## Before vs. after serial probe convergence

| Subsystem / driver | PR #60 `serial.log` (`04dfde3d…`) | Converged `serial.log` (`9528154f…`) | Enabling reference option |
|---|---|---|---|
| `cmd-db 80860000.memory` | 2 error lines (`Invalid Command DB Magic`, `error -22`) | **0 errors** (98 reference resources active) | `rpmh-profile=reference,rpmh-boot-configured=on` |
| `psci-cpuidle-domain` & `psci-cpuidle` | 2 probe failures (`-12` on `0x4100c244`, `-22` on `0x40000004`) | **0 errors** (extended StateID standby policy active) | `psci-cpuidle-reference=on` |
| `qcom_aoss_qmp c300000.power-management` | 2 error lines (`QMP magic doesn't match`, `error -22`) | **0 errors** (MAIL-v1 QDSS vote peer active) | `aop-profile=reference-qdss-vote` |
| `qcom-smem smem` | 2 error lines (`SMEM is not initialized by SBL`, `error -22`) | **0 errors** (empty SMEM v12 allocator active) | `smem-profile=reference-empty` + `qcom-tcsr-mutex.boot-unlocked-reference=on` |
| `qcom-spmi-gpio` (`pmic@0,2,4,a`) | 4 error lines (`read 0x4 failed`) | **0 errors** | `qcom-spmi-pmic-arb.io-reference=on` |
| `usb_vbus` / `qcom-usb-vbus-regulator` | 2 error lines (`-19`) | **0 errors** | `spmi-profile=reference,usb-reference=on` |
| `rtc-pm8xxx` (`pmic@0:rtc@6000`) | `xlate rc = -19` + `error -ENXIO` | **0 errors** (`registered as rtc0`) | `spmi-profile=reference,usb-reference=on` |
| `spmi-temp-alarm` (`pmic@0,2,4`) | 3x `xlate rc = -19` + 3x `error -ENXIO` | **0 errors** | `qcom-spmi-pmic-arb.io-reference=on` |
| `qcom-spmi-adc5` (`pmic@0,2,4`) | 3x `xlate rc = -19` + 3x `error -ENXIO` | **0 IRQ/probe errors** (retains `Invalid data:0x8000` without analog samples) | `spmi-profile=reference,usb-reference=on` |
| `qcom-rpmh-regulator` | **0** rails configured | **40** rails configured (`vreg_bob` .. `vreg_l7f_1p8`) | `rpmh-profile=reference` |
| `arm-smmu` (`3da0000` & `15000000`) | Only `15000000.iommu` probed | **Both** `3da0000.iommu` (8 CBs) and `15000000.iommu` (96 CBs) probed | `qcom-smmuv500.enabled-reference=on` + GPU CX/GDSC references |
| `ufshcd-qcom 1d84000.ufshc` | Unmapped (`ufs-enabled=off`, unreached) | Probed `scsi host0: ufshcd` (well-known LUNs only, `disk_attached: false`) | `ufs-enabled=on,ufs-qref-handoff=on,ufs-smmu-handoff=on` |
| Early clock gating (`clk_disable_unused`) | Gated unused clocks while GCC lacked RPMh parent | `clk: Not disabling unused clocks` preserves boot UART across `late_initcall` | `clk_ignore_unused` |

## Retained honest boundaries in `serial.log`

The converged run deliberately avoids faking unmodeled firmware or analog
sensors. Its serial log and receipt explicitly retain and quantify:

1. `qcom_scm firmware:scm: failed to set download mode: -1` (1 line): no EL3 /
   TrustZone download-mode SMC implementation is enabled (`secure-el3=off`).
2. `coresight-tmc 6048000.etr: probe with driver coresight-tmc failed with error -13`
   (2 lines): ETR AXI debug authentication remains intentionally disabled in QEMU.
3. `qcom-spmi-adc5 ... Invalid data:0x8000` (15 lines) and
   `thermal thermal_zone0..2: Temperature check failed (-22)` (3 lines): digital
   SPMI ADC5 registers and IRQs now probe cleanly, while synthetic `adc-samples`
   analog voltages remain disabled (`pmic_adc_analog_samples_injected: false`,
   `pmic_analog_behavior_verified: false`).
4. `sm8250-pinctrl f100000.pinctrl: error -EINVAL: pin-40 (880000.spi)` (1 line):
   pin-group request on the sealed `80e2d71e…` DTB when `geni-spi-reference` is off.
5. `Warning: unable to open an initial console.` (1 line): `qnoc-sm8250.ko` is
   inserted by PID1 `/init` inside `initramfs` after `console_on_rootfs()` runs.

## Reproducible identities

| Artifact | Bytes | SHA256 |
|---|---:|---|
| `run_fresh_minimal_record_platform_suppliers_reference.py` | `53,552` | `1b64c8da1d080d290e177d7eca3385731dffb6f6e683d93072a360bdcea366d0` |
| `tb371fc_physical_dt_supplier_contract.json` | `27,976` | `88d1e052cdbbc30167f6029255866acb8287f1479ab70888fd6adc1ac53e8ce9` |
| Failed intermediate receipt (`failed-without-geni-i2c/guest-result.json`) | `98,612` | `61e544e785f555ec76cdbb9e92de77366bc8af73041bc3faaa6651b4e3c7229a` |
| Failed intermediate serial (`failed-without-geni-i2c/serial.log`) | `55,975` | `512df203cf203fdb11f73f96f5b72504a55a759546e3be6059a1e9a314ab0d7f` |
| Converged guest receipt (`converged-reference/guest-result.json`) | `184,229` | `834aff76b50f4421ea3feb65e32c94a418a2170fc98a538989c528538148b78d` |
| Converged serial log (`converged-reference/serial.log`) | `54,862` | `9528154f578ff901313bd98f2724bbd95d2aefee7d01b58809b820678455e11a` |
| Unchanged `kernel02` `Image` | `41,236,488` | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Unchanged record `initramfs.cpio.gz` | `2,808,927` | `55d9dee967569a8ba376b16114d1b5507f7ff2c016fa489a045ef5aab22f5692` |
| Unchanged runtime DTB | `127,416` | `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Unchanged PR #111 board QEMU | `68,988,816` | `e73aa529d263c5e6e243679a74c0d994d110fcd4e7f115cb6bb14b7ebd68e1d8` |

See [`manifest.json`](../../../../docs/research/2026-12-02/evidence/platform-suppliers-reference/manifest.json)
and [`public-evidence.tar.gz`](../../../../docs/research/2026-12-02/evidence/platform-suppliers-reference/public-evidence.tar.gz)
for the normalized (`0600`, uid/gid/mtime `0`), UTF-8 text-only public evidence
bundle. No ELF binaries, kernel images, initrds, DTB blobs, private keys, or
device identifiers are included.
