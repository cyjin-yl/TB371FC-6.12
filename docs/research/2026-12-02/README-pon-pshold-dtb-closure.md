# TB371FC Linux 6.12 PON/`PS_HOLD` Warm-Restart Lifecycle & 23-Region Physical DTB Closure

## Summary of verified results

Building strictly add-only on top of [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (`7bb009337616ee54e07480a887d38ec529d28984`) and paired with [`qemu-tb371fc` PR #115](https://github.com/cyjin-yl/qemu-tb371fc/pull/115) (`de9a574d92997c2902fad83e51a95cd336df862d`), this closure verifies the complete **3-boot Linux 6.12 `PS_HOLD` -> PM8150 `P_PON_A` warm-restart (`bootloader` -> `recovery`) + autonomous guest power-down lifecycle**, reconciles all **23** physical TB371FC static `/reserved-memory` regions with zero memblock overlaps, and eliminates the `sm8250-pinctrl f100000.pinctrl: error -EINVAL: pin-40 (880000.spi)` regression without recompiling or re-signing sealed `kernel02` (`b832c9f6…`).

This result qualifies the **explicit `qemu-tb371fc` reference-model diagnostic profile** (`tb371fc-pon-pshold-dtb-closure-v1`). It does **not** qualify the default `tb371fc` board profile (`default_board_profile_qualified: false`) or physical TB371FC Linux 6.12 boot (`physical_device_tested: false`).

| Run / artifact | UTC window | Outcome | Verdict |
|---|---|---|---|
| [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) baseline (`9528154f…`) | `2026-12-02 06:08:41–06:08:59Z` | Single boot, host QMP `quit` teardown, 19 static `/reserved-memory` nodes, 1 SPI `pin-40` `-EINVAL` line | Baseline anchor (unchanged) |
| Derived DTB `pon-rmem-spi-dt-03` (`980b38ac…`) | `2026-12-02 13:34:50Z` | `127,416 -> 128,113` bytes: 23 static `/reserved-memory` windows, stale `gpio-reserved-ranges = <0x28 0x04>` removed, `/soc@0/restart@c264000/reboot-pshold` (`priority = 192`) added | **PASS** |
| Lifecycle initrd `pon-pshold-initrd-08` (`dfd025c5…`) | `2026-12-02 17:04:19–17:04:24Z` | Static AArch64 PID1 (`96c0c244…`) + unchanged 84 signed modules (`pm8941-pwrkey.ko`, `autofs4.ko`, 6 early suppliers) + negative unsigned `autofs4` (`-EKEYREJECTED = -129`) | **PASS** |
| Intermediate `pon-pshold-closure-run-12` (`6cb4988c…`) | `2026-12-02 16:11:04–16:12:11Z` | Reached boot 2 (`24/37` markers, `0x8f=0x04` preserved), then hit strict `deferred-probe-settle-timeout` under host contention when `psci-cpuidle-reference=on` idled secondary vCPUs during `dsi_pll_7nm_lock_status` | Diagnostic intermediate (retained) |
| Final closure `pon-pshold-closure-run-13` (`03ead4da…`) | `2026-12-02 17:04:53–17:05:47Z` | **`37/37` markers**, **2** `PS_HOLD` warm resets (`0x8f: 0x00 -> 0x04 -> 0x02`, 2 QMP `RESET` events) + **1** autonomous guest power-off (`SHUTDOWN` `guest-shutdown`, `exit_code: 0`, `quit_requesteed: false`), **23** static rmem nodes (`0` overlaps), **`pin-40` X-EINVAL: `1 -> 0`**, **40** RPMh rails | **PASS** |

## 3-boot `PS_HOLD` & `P_PON_A` (`0x0800`) lifecycle ledger

Sealed `kernel02` has `CONFIG_POWER_RESET_QCOM_PON=y`, `CONFIG_INPUT_PM8941_PWRKEY=m`, `CONFIG_POWER_RESET_SYSCON=y`, `CONFIG_ARM_PSCI_FW=y`, and `CONFIG_POWER_RESET_MSM=n`:

1. **Boot 1 (`PON_SOFT_RB_SPARE 0x8f == 0x00`)**: PID1 verifies SHA-256 across all 84 sealed `.ko` payloads, rejects unsigned `autofs4` (`-129`), loads signed `autofs4.ko` + `pm8941-pwrkey.ko`, verifies all 5 newly reconciled `/reserved-memory` DT/iomem windows and `880000.spi` binding, and invokes `LINUX_REBOOT_CMD_RESTART2("bootloader")`. `qcom-pon` writes `0x8f = 0x04`, `pm8941-pwrkey` programs `0x5a = 0x01` (`WARM_RESET` under `reboot=w`) and `0x5b = 0x80` (`S2_RESET_EN`), and `syscon-reboot` (`priority = 192 > 129`) deasserts `0x0c264000`, triggering QEMU `P_PON_A` S2 warm reset #1.
2. **Boot 2 (`PON_SOFT_RB_SPARE 0x8f == 0x04`)**: QMP `qom-get` on `/machine/spmi/io` confirms `pshold-reset-count == 1` and `pon-a-soft-rb-spare == 4` while `0x5a/0x5b` self-cleared to `0x00`. PID1 re-verifies all 12 per-boot invariants and invokes `LINUX_REBOOT_CMD_RESTART2("recovery")`, writing `0x8f = 0x02` and triggering `PS_HOLD` warm reset #2.
3. **Boot 3 (`PON_SOFT_RB_SPARE 0x8f == 0x02`)**: QMP confirms `pshold-reset-count == 2` and `pon-a-soft-rb-spare == 2`. PID1 emits `passed-tb371fc-lifecycle` (`84`) and invokes `LINUX_REBOOT_CMD_POWER_OFF`. Signed `pm8941-pwrkey.ko` programs `0x5a = 0x04` (`SHUTDOWN`) + `0x5b = 0x80`, and `psci_sys_poweroff` issues `PSCI_0_2_FN_SYSTEM_OFF`, emitting QMP `SHUTDOWN` (`guest-shutdown`) and exiting QEMU autonomously with `exit_code: 0` (`qmp.quit_requested: false`).

## Physical TB371FC 23-region static `/reserved-memory` & SPI `pin-40` DTB reconciliation

Replacing the single placeholder `memory@9c000000` (`0x02400000`) with the 4 physical display/splash carveouts plus `res_xbl_uefi_log_region@80880000` and `boot_log_region@b0000000` brings Linux 6.12 static `/reserved-memory` from **19** to **23** nodes (matching physical TB371FC read-only forensics) while freeing `0x80894000–0x808fffff` back to `System RAM` and eliminating the donor `gpio-reserved-ranges = <0x28 0x04>` block on QUP14 SPI (`880000.spi`):

| Reconciled node / property | Guest physical window | Policy | Verified across 3 boots |
|---|---|---|---|
| `res_xbl_uefi_log_region@80880000` | `0x80880000..0x80893fff` (`80 KiB`) | `no-map`, `removed-dma-pool` (`80894000-808fffff` freed to `System RAM`) | `3 / 3` boots (`0` overlaps) |
| `disp_rdump_region@9c000000` | `0x9c000000..0x9c7fffff` (`8,192 KiB`) | `no-map` | `3 / 3` boots (`0` overlaps) |
| `cont_splash_region@9c800000` | `0x9c800000..0x9e2fffff` (`27,648 KiB`) | `no-map` | `3 / 3` boots (`0` overlaps) |
| `dfps_data_region@9e300000` | `0x9e300000..0x9e3fffff` (`1,024 KiB`) | mapped `reserved` in `/proc/iomem` | `3 / 3` boots (`0` overlaps) |
| `boot_log_region@b0000000` | `0xb0000000..0xb007ffff` (`512 KiB`) | `no-map`, `removed-dma-pool` | `3 / 3` boots (`0` overlaps) |
| `/soc@0/pinctrl@f100000` (`gpio-reserved-ranges` deleted) | QUP14 SPI `pins 40–43` (`880000.spi`) | Bound to `geni_spi` under `geni-spi-reference=on` | `pin-40 -EINVAL`: **`1 -> 0`** |

## Reproducible artifact identities

| Artifact | Bytes | SHA256 |
|---|---:|---|
| Unchanged `kernel02` `Image` | `41,236,488` | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Base runtime DTB (`board-model-geni-console-rpmh-cx-hwen-v1.dtb`) | `127,416` | `80e2d71e7c8294dfb0c07d22119359aed3eee7d2a4e019e96988067bc97eb476` |
| Derived closure DTB (`board-model-geni-console-rpmh-cx-hwen-pon-rmem-spi-v1.dtb`) | `128,113` | `980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc` |
| Lifecycle `initramfs.cpio.gz` (`pon-pshold-initrd-08`) | `2,811,132` | `dfd025c566bf2a4061e11335d19f00cdb62418995ede7f2262a8e560ee8636c2` |
| PR #115 `qemu-system-aarch64` board binary | `69,030,104` | `c859787217ad72102fd0eb8e0f6bfb8e331200d41ea6f0aad56fcf3143566cda` |
| Final closure `serial.log` (`pon-pshold-closure-run-13`) | `259,528` | `03ead4da076444fb475a8632fa2ef9c4812747c58a8ab48ec4a0eba7df668be9` |

See [`manifest.json`](evidence/pon-pshold-dtb-closure/manifest.json) and [`public-evidence.tar.gz`](evidence/pon-pshold-dtb-closure/public-evidence.tar.gz) for the deterministic (`0600`, `uid/gid/mtime = 0`), UTF-8 pure-text public evidence bundle (0 ELF/DTB/initrd binaries, 0 private keys, 0 tokens).
