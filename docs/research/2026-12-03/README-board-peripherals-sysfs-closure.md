# TB371FC Linux 6.12 On-Board GENI I2C & SPI Peripherals 3-Boot Zero-ENXIO/ENODEV Lifecycle Closure

## Summary of verified results

Building strictly add-only on top of [`cyjin-yl/TB371FC-6.12` PR #63](https://github.com/cyjin-yl/TB371FC-6.12/pull/63) (`af5b336e2965a943f9017cf90c9d8bb1cfac60e8`), [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) (`6a88659f20eb8243d2a6459ce092137213af6bd7`), and [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (`7bb009337616ee54e07480a887d38ec529d28984`), and paired with [`cyjin-yl/qemu-tb371fc` PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) (`387660e932c3582246f0e16039c60c73a745caea`), this milestone enables the five on-board GENI I2C and SPI reference peripheral models (`mm8013-reference=on`, `dio4480-reference=on`, `ps5169-reference=on`, `ktz8866-reference=on`, `nt36532-reference=on` with `geni-spi-reference=on`) against **unchanged sealed `kernel02`** (`b832c9f6…`), its **unchanged 84 PKCS#7 signed `.ko` modules** (including `tb371fc-ktz8866.ko` and `nt36523_ts.ko`), and the **unchanged PR #62 derived DTB** (`980b38ac…`).

Across a continuous **3-boot `PS_HOLD` -> PM8150 `P_PON_A` warm-restart (`0x8f: 0x00 -> 0x04 -> 0x02`) + autonomous guest power-down (`exit_code: 0`)** run (`board-peripherals-closure-run-04`), this closure eliminates every remaining GENI I2C missing-endpoint serial error (**`6 -> 0`** vs. [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) and [PR #63](https://github.com/cyjin-yl/TB371FC-6.12/pull/63): `fsa4480 19-0042 -ENODEV` `3 -> 0` and `mm8013 3-0055 -ENXIO` `3 -> 0`), preserves **`0` SPMI ADC5 `0x8000` and `thermal_zone0..2` `-22` errors**, reaches **`55 / 55` deterministic guest PID1 markers**, and cross-verifies guest `sysfs` / `i2c-dev` / `spidev` state against host QMP QOM registers and counters on every boot.

This result qualifies the **explicit `qemu-tb371fc` reference-model diagnostic profile** (`tb371fc-board-peripherals-lifecycle-closure-v1`). It keeps `physical_device_tested: false`, `default_board_profile_qualified: false`, `pmic_analog_behavior_verified: false`, `battery_electrochemical_accuracy_verified: false`, and `panel_optical_output_verified: false`, while recording sanitized read-only `sysfs` observations from the physical Lenovo TB371FC (`4.19.157-perf+`) separately under `owner_android_readonly_sysfs_observed: true`.

## Four-generation serial error elimination matrix

| Metric / serial error class | [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (1 boot) | [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) (3 boots) | [PR #63](https://github.com/cyjin-yl/TB371FC-6.12/pull/63) (3 boots) | `board-peripherals-closure-run-04` (3 boots) |
|---|---:|---:|---:|---:|
| `qcom-spmi-adc5 ... Invalid data:0x8000` | `15` | `63` | `0` | **`0`** |
| `thermal_zone0..2: Temperature check failed (-22)` | `3` | `9` | `0` | **`0`** |
| `fsa4480 19-0042: error -ENODEV: FSA4480 not found` | `1` | `3` | `3` | **`0`** |
| `mm8013 3-0055: error -ENXIO: MM8013 not found` | `0` | `3` | `3` | **`0`** |
| **Combined GENI I2C missing-endpoint errors (`-ENODEV` + `-ENXIO`)** | **`1`** | **`6`** | **`6`** | **`0`** |
| `sm8250-pinctrl ... error -EINVAL: pin-40 (880000.spi)` | `1` | `0` | `0` | **`0`** |
| `tb371fc-ktz8866` probe / write errors | — | — | — | **`0`** |
| Verified guest PID1 lifecycle markers | `12` | `37` | `43` | **`55 / 55`** |

## Per-peripheral guest <-> QMP bidirectional closure across Boots 1..3

| Peripheral & bus | Linux 6.12 driver / module | Guest PID1 verification (`boot1..boot3`) | Host QMP QOM verification (`prelaunch -> boot1..boot3`) |
|---|---|---|---|
| **DIO4480 / FSA4480** (`&i2c19` `19-0042` @ `0x00894000`, `dio4480-reference=on` + `firmware-powered=on`) | Built-in `CONFIG_TYPEC_MUX_FSA4480=y` | Zero `-ENODEV`; bound `/sys/bus/i2c/drivers/fsa4480/19-0042`; registered `19-0042-switch` & `19-0042-mux` under `/sys/class/typec_mux/` and `19-0042/typec_mux/` | `/machine/dio4480`: `device-id = 241 (0xf1)`, `enable = 0x98`, `select = 0x18`, `switch-status0 = 5`, `mic-slow-setting-valid: true -> false`, `register-writes: 0 -> 11/boot`, `tx/rx: 0/0 -> 23/1` |
| **MM8013** (`&i2c3` `3-0055` @ `0x0098c000`, `mm8013-reference=on` + `raw-samples`) | Built-in `CONFIG_FUEL_GAUGE_MM8013=y` + `/dev/i2c-3` (`I2C_RDWR`) | Bus `-ENXIO` eliminated (`3 -> 0`); explicit `REG_BATID` (`0x00 -> 0x0000 UNKNOWN`) boundary observed (`-EINVAL`); all 13 live-aligned SMBus words (`64%`, `29.5 °C`, `3863 mV`, `-1083 mA`, `10200 mAh`) + mutable `0x30` (`4430 -> 4450 mV`, restored to `4430` across `PS_HOLD`) verified | `/machine/mm8013` + `/machine/geni-i2c-se3`: `address = 0x55`, `bus-held = false`, `firmware-executed = false`, `tx/rx payload bytes: 0/0 -> 26/34` on each of Boots 1, 2, 3 |
| **Dual KTZ8866** (`&i2c5` `5-0011` @ `0x00994000` & `&i2c11` `11-0011` @ `0x00a8c000`, shared TLMM `GPIO54` HWEN) | Signed `tb371fc-ktz8866.ko` (`1688b7a4…`, `module.sig_enforce=1`) | Both halves initialized (`5-0011` primary, `11-0011` secondary); `/sys/class/backlight/tb371fc-panel-backlight` verified (`raw`, `linear`, `max=2047`, `128 -> write 1027 -> actual_brightness 1027`) | `/machine/ktz8866-se5` & `/machine/ktz8866-se11`: `hwen-high: false -> true`, `i2c-ready: false -> true`, `latched-brightness-code: 2047 -> 1027` (`msb=128, lsb=3, enable=0x7f`), `writes: 0 -> 6`, `tx: 0 -> 12` |
| **NT36532 / NT36523** (`&spi14` `spi14.0` @ `0x00880000`, `GPIO56` reset, `GPIO68` IRQ, `GPIO82` panel-id) | Signed `nt36523_ts.ko` (`cf9a8032…`) + `/dev/spidev14.0` | `nvt_ts_probe` identifies `trim=ff ff ff 32 65 03`, registers `NVTCapacitiveTouchScreen` & `NVTCapacitivePen`, and unwinds cleanly at `firmware-executed=false`; `pm8941_pwrkey` + `pm8941_resin` active in `/sys/class/input/`; `/dev/spidev14.0` verifies `0x1fb104` (`222514`), `0x1fb12c=1`, and SRAM `0x000100` (`a5 5a 37 1f`) | `/machine/nt36532`: `1840x2944`, `firmware-executed = false`, `reset-held = false`; QMP `input-send-event` drives `report-pending: false -> true` per boot and `PS_HOLD` S2 reset clears it back to `false` |
| **PS5169** (`0x28` on GENI SE9 `0x00a84000`, `ps5169-reference=on`) | `i2c@a84000` `disabled` in DTB `980b38ac…` | No synthetic 256-byte `handoff-file` fabricated; zero spurious I2C probes | `/machine/ps5169`: `powered = false`, `handoff-loaded = false`, `i2c-ready = false`, `writes = 0`, `tx/rx = 0/0` across all stages |

## Reproducible artifact identities

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Unchanged sealed `kernel02` `Image` | `41,236,488` | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Unchanged [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) derived DTB (`board-model-geni-console-rpmh-cx-hwen-pon-rmem-spi-v1.dtb`) | `128,113` | `980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc` |
| [PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) `qemu-system-aarch64` (`387660e932c3582246f0e16039c60c73a745caea`) | `71,068,064` | `4aa9d0a12071ca74a37f1c88d752df0320784527023c391955faef6cd4cd95aa` |
| Lifecycle `initramfs.cpio.gz` (`board-peripherals-initrd-03`) | `2,814,384` | `a76373f3da1ac5313a7a5082713a8bdf0c93f7c552bce19c8ee7346b612f8fcd` |
| Live peripheral sysfs contract [`tb371fc_live_board_peripherals_contract.json`](../../../scripts/research/system-kernel/research7-rpmh-clock/tb371fc_live_board_peripherals_contract.json) | `6,600` | `bb3fcd8c7d7239fd9599061ef459acd31e3bda2d97c57fd09b60ee17efdbc661` |
| Final 3-boot `serial.log` (`board-peripherals-closure-run-04`) | `264,882` | `5e459a371345d17fcefd3fc36d06e74aa40dcea10bbd94de7092e88c5d01b056` |

See [`manifest.json`](evidence/board-peripherals-sysfs-closure/manifest.json) and [`public-evidence.tar.gz`](evidence/board-peripherals-sysfs-closure/public-evidence.tar.gz) for the deterministic (`0600`, `uid/gid/mtime = 0`), UTF-8 pure-text public evidence archive (`18` members, `0` ELF/DTB/initrd/`.ko` binaries, `0` private keys/tokens/MACs/serials).
