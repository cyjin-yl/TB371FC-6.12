# TB371FC Linux 6.12 Zero-Error SPMI ADC5 / Thermal Lifecycle Closure & Live Sysfs Contract

## Summary of verified results

Building strictly add-only on top of [`cyjin-yl/TB371FC-6.12` PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) (`6a88659f20eb8243d2a6459ce092137213af6bd7`) and [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (`7bb009337616ee54e07480a887d38ec529d28984`), and paired with [`cyjin-yl/qemu-tb371fc` PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) (`387660e932c3582246f0e16039c60c73a745caea`, `adc5-reference=on`), this closure eliminates every remaining `qcom-spmi-adc5` `Invalid data:0x8000` and `thermal_zone0..2` `Temperature check failed (-22)` error (**`18 -> 0`** vs. single-boot PR #61; **`72 -> 0`** vs. 3-boot PR #62) across a full **3-boot `PS_HOLD` -> PM8150 `P_PON_A` warm-restart (`0x8f: 0x00 -> 0x04 -> 0x02`) + autonomous guest power-off (`exit_code: 0`)** run without recompiling or re-signing sealed `kernel02` (`b832c9f6…`). In parallel, it publishes the sanitized read-only live hardware `sysfs`/DeviceTree sensor and I2C peripheral contract captured from the online physical Lenovo TB371FC (`4.19.157-perf+`).

This result qualifies the **explicit `qemu-tb371fc` reference-model diagnostic profile** (`tb371fc-adc5-thermal-sysfs-closure-v1`). It keeps `physical_device_tested: false`, `default_board_profile_qualified: false`, and `pmic_analog_behavior_verified: false`, while recording physical Android read-only `sysfs` forensics separately under `owner_android_readonly_sysfs_observed: true`.

| Run / artifact | UTC window | Outcome | Verdict |
|---|---|---|---|
| [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) single-boot baseline (`9528154f…`) | `2026-12-02 06:08:41–06:08:59Z` | `15` `qcom-spmi-adc5` `0x8000` lines + `3` `thermal_zone0..2` `-22` lines = **`18` errors** | Baseline anchor (unchanged) |
| [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) 3-boot baseline (`03ead4da…`) | `2026-12-02 17:04:53–17:05:47Z` | `63` `qcom-spmi-adc5` `0x8000` lines (`21`/boot) + `9` `thermal_zone0..2` `-22` lines (`3`/boot) = **`72` errors** | 3-boot baseline (unchanged) |
| Lifecycle initrd `adc5-thermal-initrd-02` (`781a5b6f…`) | `2026-12-03 11:18:55–11:19:00Z` | Static AArch64 PID1 (`b08f1ff3…` source) + unchanged 84 signed `.ko` modules + negative unsigned `autofs4` (`-129`) | **PASS** |
| Intermediate `adc5-thermal-closure-run-01` (`ba96abd1…`) | `2026-12-03 11:19:40–11:26:41Z` | Reached **`43/43` markers** and **`0` ADC5/thermal errors**, then hit host TCG contention timeout during Boot 3 `dsi_pll_7nm` deferred-probe settle | Diagnostic intermediate (retained) |
| Final closure `adc5-thermal-closure-run-02` (`d46e90cb…`) | `2026-12-03 11:32:02–11:32:56Z` | **`43/43` markers**, **`0` ADC5 `0x8000` errors**, **`0` `thermal_zone` `-22` errors** (`18 -> 0` / `72 -> 0`), **2** `PS_HOLD` warm-reset cycles + **1** autonomous guest power-off (`exit_code: 0`, `stderr: 0` bytes) | **PASS** |

## Serial error elimination & QOM `/machine/spmi/adc5` conversion ledger

Enabling `adc5-reference=on` from [`qemu-tb371fc` PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) attaches `/machine/spmi/adc5` (`profile-id = 0x41444335`, `adc-delay-ns = 100000`, `synthetic-reference-only = true`) across APIDs `16..19` (`pm8150@0`, `pm8150b@2` usr+cal, `pm8150l@4`), delivering EOC IRQ `0x31` and deterministic ratiometric/absolute 16-bit codes on every conversion:

| Metric / channel | [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (1 boot) | [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) (3 boots) | `adc5-thermal-closure-run-02` (3 boots, `adc5-reference=on`) |
|---|---:|---:|---:|
| `qcom-spmi-adc5 ... Invalid data:0x8000` lines | `15` | `63` | **`0`** |
| `thermal_zone0..2: Temperature check failed (-22)` lines | `3` | `9` | **`0`** |
| **Combined ADC5 + thermal serial error lines** | **`18`** | **`72`** | **`0`** |
| Guest PID1 verified IIO channels per boot (`iio:device0..2`) | — | — | **`10 / 10`** (`ref_gnd = 0 uV`, `vref_1p25 = 1250021 uV`, `die_temp = 32007 m°C`, `chg_temp = 29993 m°C`) |
| Guest PID1 verified `thermal_zone0..2/temp` per boot | `-EINVAL (-22)` | `-EINVAL (-22)` | **`32007 m°C`** (`pm8150-thermal`, `pm8150b-thermal`, `pm8150l-thermal`, trips `95/115/145 °C`) |
| QMP `/machine/spmi/adc5` conversions (`pm8150 / pm8150b / pm8150l`) | — | — | `prelaunch: 0/0/0` -> `boot1: 5/6/5` -> `boot2: 5/6/5` -> `boot3: 5/6/5` (`16`/boot) |
| QMP `/machine/spmi/io` `PON_SOFT_RB_SPARE` (`0x8f`) & `pshold-reset-count` | — | `0->4->2`, `0->1->2` | `boot1: 0 (0)` -> `boot2: 4 (1)` -> `boot3: 2 (2)` + autonomous `guest-shutdown` (`exit_code: 0`) |

## Reproducible artifact identities

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| Unchanged `kernel02` `Image` | `41,236,488` | `b832c9f6b6b70bca16b4ac7d94a888a127856b3ae148664c80b11727e17f6490` |
| Unchanged [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) derived DTB (`board-model-geni-console-rpmh-cx-hwen-pon-rmem-spi-v1.dtb`) | `128,113` | `980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc` |
| [PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) `qemu-system-aarch64` (`387660e932c3582246f0e16039c60c73a745caea`) | `71,068,064` | `4aa9d0a12071ca74a37f1c88d752df0320784527023c391955faef6cd4cd95aa` |
| Lifecycle `initramfs.cpio.gz` (`adc5-thermal-initrd-02`) | `2,813,165` | `781a5b6f2cad8e4381513fe46c2360c9acc0e6648885bd66afb7146e6c6be9ee` |
| Live TB371FC sysfs contract [`tb371fc_live_sysfs_sensor_contract.json`](../../../scripts/research/system-kernel/research7-rpmh-clock/tb371fc_live_sysfs_sensor_contract.json) | `27,999` | `9d8ebe8c4e52fe50f5cf68d38dd9c1f860a4583129e8f4951ae2348de0f07481` |
| Final 3-boot `serial.log` (`adc5-thermal-closure-run-02`) | `254,441` | `d46e90cba5ef686932f4cef37e81cd19c6b695ae5614fb7add931a8bcca69e3a` |

See [`TB371FC_LIVE_SYSFS_SENSOR_PERIPHERAL_CONTRACT.md`](TB371FC_LIVE_SYSFS_SENSOR_PERIPHERAL_CONTRACT.md) for the live physical TB371FC sensor/peripheral forensics report, and [`manifest.json`](evidence/adc5-thermal-sysfs-closure/manifest.json) plus [`public-evidence.tar.gz`](evidence/adc5-thermal-sysfs-closure/public-evidence.tar.gz) for the deterministic (`0600`, `uid/gid/mtime = 0`), UTF-8 pure-text public evidence archive (`16` members, `0` ELF/DTB/initrd binaries, `0` private keys/tokens/MACs/serials).
