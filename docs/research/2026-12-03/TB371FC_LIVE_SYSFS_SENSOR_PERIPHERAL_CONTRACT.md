# TB371FC Live Read-Only Sysfs Sensor, Thermal, Power, Backlight & Audio Peripheral Contract

Captured date: 2026-12-03 UTC (`owner-android-readonly-sysfs-and-dt-observation`).

This report records the sanitized, strictly read-only `sysfs` and `/sys/firmware/devicetree/base` topology observed on the physical Lenovo TB371FC tablet (`kona` / Snapdragon 870 / `SM8250`, running stock Android `Linux 4.19.157-perf+ aarch64`) and aligns those hardware contracts across all three sibling repositories:

1. [`cyjin-yl/TB371FC-6.12`](https://github.com/cyjin-yl/TB371FC-6.12) — Linux 6.12 mainline port, building on [PR #61](https://github.com/cyjin-yl/TB371FC-6.12/pull/61) (`7bb009337616ee54e07480a887d38ec529d28984`) and [PR #62](https://github.com/cyjin-yl/TB371FC-6.12/pull/62) (`6a88659f20eb8243d2a6459ce092137213af6bd7`, derived runtime DTB `980b38ac45e60aa45f1a3d2471e4381a200f52a20ac17c904df5585b8177d5cc`).
2. [`cyjin-yl/qemu-tb371fc`](https://github.com/cyjin-yl/qemu-tb371fc) — explicit board reference models from [PR #115](https://github.com/cyjin-yl/qemu-tb371fc/pull/115) (`de9a574d92997c2902fad83e51a95cd336df862d`, `pon-pshold-reference=on`) and [PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) (`387660e932c3582246f0e16039c60c73a745caea`, `adc5-reference=on`).
3. [`cyjin-yl/UniXNU-tb371fc`](https://github.com/cyjin-yl/UniXNU-tb371fc) — Route-A ARM64 PlatformExpert SPMI, thermal, and GENI I2C topology metadata.

The machine-readable companion specification is [`tb371fc_live_sysfs_sensor_contract.json`](../../../scripts/research/system-kernel/research7-rpmh-clock/tb371fc_live_sysfs_sensor_contract.json) (`27,999` bytes, SHA-256 `9d8ebe8c4e52fe50f5cf68d38dd9c1f860a4583129e8f4951ae2348de0f07481`).

## Scope and safety boundaries

- **Strictly read-only collection**: Only public topology and attribute metadata under `/sys/class/thermal`, `/sys/bus/iio`, `/sys/class/power_supply`, `/sys/class/leds`, `/sys/bus/i2c/devices`, and `/sys/firmware/devicetree/base` were inspected. Zero sysfs writes, zero I2C/SPMI register writes, and zero partition modifications were performed (`physical_device_modified: false`).
- **Complete identifier sanitization**: Serial numbers (`androidboot.serialno`), Wi-Fi/Bluetooth MAC addresses, UUIDs, IMEIs, signing keys, and per-unit calibration secrets are excluded (`sensitive_identifiers_included: false`).
- **Honest qualification boundary**: Live Android `4.19.157-perf+` read-only `sysfs` observation is tracked explicitly as `owner_android_readonly_sysfs_observed: true` and is never conflated with booting Linux 6.12 on physical hardware (`physical_device_tested: false`), qualifying the default QEMU board profile (`default_board_profile_qualified: false`), or validating real PMIC analog curves (`pmic_analog_behavior_verified: false`).

## 1. PMIC SPMI ADC5 IIO topology (`28` physical DT channels vs. `10` active Linux 6.12 channels)

Physical TB371FC exposes **3** `qcom,spmi-adc5` IIO devices across SPMI slave IDs `0`, `2`, and `4`, each declaring `qcom,adc-vdd-reference = <1875>` mV and end-of-conversion IRQ `0x31` (`49`). In [`qemu-tb371fc` PR #116](https://github.com/cyjin-yl/qemu-tb371fc/pull/116) (`adc5-reference=on`), APIDs `16..19` (`0x231`, `0x237`, `0x031`, `0x431`) service all **28** physical DT channels inside the 34-entry synthetic reference table:

| PMIC / SID | Android IIO node & `name` | Physical DT `reg` & EOC IRQ | Physical DT channels (`28` total) | Linux 6.12 DTB (`980b38ac…`) active channels (`10` total) | Companion `adc_tm@3500` & `temp-alarm@2400` |
|---|---|---|---|---|---|
| `pm8150` (`SID 0`) | `iio:device0`: `c440000.qcom,spmi:qcom,pm8150@0:vadc@3100` (`0x64c`) | `0x3100` (`APID 18`, `PPID 0x031`), IRQ `<0 49 0 1>` | **8**: `0x00` `ref_gnd` (1:1), `0x01` `vref_1p25` (1:1), `0x06` `die_temp` (1:1), `0x4c` `xo_therm` (ratiometric 200 us), `0x4d` `skin_therm` (ratiometric 200 us), `0x4e` `pa_therm1` (ratiometric 200 us), `0x83` `vph_pwr` (1:3), `0x85` `vcoin` (1:3) | **3**: `ref_gnd@0` (`0 uV`), `vref_1p25@1` (`1250021 uV`), `die_temp@6` (`32007 m°C`) | `adc_tm@3500` (`0x6c5`: `0x4c`, `0x4d`, `0x4e`); `temp-alarm@2400` (`0x64d` -> `tz64` `pm8150_tz` / 6.12 `thermal_zone0`) |
| `pm8150b` (`SID 2`) | `iio:device1`: `c440000.qcom,spmi:qcom,pm8150b@2:vadc@3100` (`0x64e`) | `0x3100` (`adc5-usr-base`, `APID 16`, `0x231`) + `0x3700` (`adc5-cal-base`, `APID 17`, `0x237`), IRQ `<2 49 0 1>` | **13**: `0x00` `ref_gnd`, `0x01` `vref_1p25`, `0x06` `die_temp`, `0x07` `usb_in_i_uv`, `0x08` `usb_in_v_div_16` (1:16), `0x09` `chg_temp`, `0x0e` `smb1390_therm`, `0x1e` `mid_chg_div6` (`chg_mid`, 1:6), `0x4b` `bat_id` (ratiometric), `0x4e` `smb1355_therm` (ratiometric), `0x4f` `conn_therm` (ratiometric), `0x83` `vph_pwr` (1:3), `0x99` `chg_sbux` (1:3) | **4**: `ref_gnd@0` (`0 uV`), `vref_1p25@1` (`1250021 uV`), `die_temp@6` (`32007 m°C`), `chg_temp@9` (`29993 m°C`) | `adc_tm@3500` (`0x6c4`: `0x4f`); `temp-alarm@2400` (`0x65a` -> `tz65` `pm8150b_tz` / 6.12 `thermal_zone1`) |
| `pm8150l` (`SID 4`) | `iio:device2`: `c440000.qcom,spmi:qcom,pm8150l@4:vadc@3100` (`0x65d`) | `0x3100` (`APID 19`, `PPID 0x431`), IRQ `<4 49 0 1>` | **7**: `0x00` `ref_gnd`, `0x01` `vref_1p25`, `0x06` `die_temp`, `0x4d` `camera_flash_therm` (ratiometric 200 us), `0x4e` `skin_msm_therm` (ratiometric 200 us), `0x4f` `pa_therm2` (ratiometric 200 us), `0x83` `vph_pwr` (1:3) | **3**: `ref_gnd@0` (`0 uV`), `vref_1p25@1` (`1250021 uV`), `die_temp@6` (`32007 m°C`) | `adc_tm@3500` (`0x6c6`: `0x4d`, `0x4e`, `0x4f`); `temp-alarm@2400` (`0x660` -> `tz75` `pm8150l_tz` / 6.12 `thermal_zone2`) |

## 2. Thermal zone & cooling topology (`98` Android zones vs. Linux 6.12 `thermal_zone0..2`)

Stock Android `4.19.157-perf+` registers **98** zones (`thermal_zone0..97`): TSENS SoC die sensors (`tz0..47`), **16** disabled cellular modem zones (`tz48..63` on Wi-Fi-only TB371FC), PMIC die/BCL zones (`tz64..81`), board thermistor `adc_tm5` zones (`tz82..95`), and `power_supply` zones (`tz96` `bms`, `tz97` `battery`):

| Android zone(s) | Android `type` & governor | Underlying sensor / channel | Trip points (m°C) & cooling consumer | Linux 6.12 counterpart (`980b38ac…`) |
|---|---|---|---|---|
| `thermal_zone64` | `pm8150_tz` (`step_wise`, `100 ms`) | `pm8150@0/qcom,temp-alarm@2400` (`0x64d` -> `0x06` `die_temp`) | `95000` / `115000` / `145000` (passive) | `thermal_zone0` (`pm8150-thermal`: `95000` passive, `115000` hot, `145000` critical; reads `32007 m°C`) |
| `thermal_zone65` | `pm8150b_tz` (`step_wise`, `100 ms`) | `pm8150b@2/qcom,temp-alarm@2400` (`0x65a` -> `0x06` `die_temp`) | `95000` / `115000` / `145000` (passive) | `thermal_zone1` (`pm8150b-thermal`: `95000` passive, `115000` hot, `145000` critical; reads `32007 m°C`) |
| `thermal_zone75` | `pm8150l_tz` (`step_wise`, `100 ms`) | `pm8150l@4/qcom,temp-alarm@2400` (`0x660` -> `0x06` `die_temp`) | `95000` / `115000` / `145000` (passive) | `thermal_zone2` (`pm8150l-thermal`: `95000` passive, `115000` hot, `145000` critical; reads `32007 m°C`) |
| `thermal_zone83`, `thermal_zone92` | `xo-therm-usr` (`user_space`), `xo-therm-step` (`step_wise`) | `pm8150@0/adc_tm@3500` (`0x6c5`) ch `0x4c` `xo_therm` | `tz83`: `125000`; `tz92`: `42000` / `46000` / `56000` | Candidate board DTS `adc-tm5` expansion |
| `thermal_zone87`, `thermal_zone91` | `skin-msm-therm-usr` (`user_space`), `skin-msm-therm-step` (`step_wise`) | `pm8150l@4/adc_tm@3500` (`0x6c6`) ch `0x4e` `skin_msm_therm` | `tz87`: `60000` / `125000`; `tz91`: `46000` -> `cooling_device15` (`panel0-backlight`, `max_state=2047`) | Candidate board DTS skin thermal throttling |
| `thermal_zone82`, `thermal_zone89` | `conn-therm-usr`, `chg-skin-therm-usr` (`user_space`) | `pm8150b@2/adc_tm@3500` ch `0x4f`; `pm8150l@4/adc_tm@3500` ch `0x4f` | `tz82`: `125000`; `tz89`: `38000..55000` -> `cooling_device14` (`battery`, `max_state=16`) | Candidate charger thermal mitigation |
| `thermal_zone96`, `thermal_zone97` | `bms`, `battery` (`step_wise`) | `1-0055` (`mm8013c06`) & `pm8150b@2:qcom,qpnp-smb5` | `power_supply` temperature mirrors | Mainline `power_supply` thermal registration |

## 3. On-board I2C peripherals (`mm8013`, dual `ktz8866`, quad `tfa98xx`, `smb1396`)

| Bus-addr | Physical DT node & controller | `compatible` & bound Android driver | GPIO / regulator / subsystem contract | Exported `sysfs` interface on physical TB371FC |
|---|---|---|---|---|
| `1-0055` | `/soc/i2c@98c000/mitsumi,mm8013@55` (`0x0098c000`) | `mitsumi,mm8013c06` -> driver `mm8013` (`name=mm8013c06`) | `10,200,000 uAh` (`10,200 mAh`) design capacity, `voltage_max = 4,400,000 uV` (`4.4 V`), thermal mirror `thermal_zone96` (`bms`) | `/sys/class/power_supply/bms` (`type=BMS`, 22 non-serial attributes: `capacity`, `charge_counter`, `charge_full`, `charge_full_design`, `current_avg`, `current_now`, `cycle_count`, `real_capacity`, `temp`, `voltage_now`, `voltage_ocv`, etc.) |
| `2-0011` | `/soc/i2c@994000/ktz8866@11` (`0x00994000`) | `ktz,ktz8866a` -> driver `ktz8866a` (`name=ktz8866a`) | Shares TLMM (`pinctrl@f000000`, `0x65`) `hwen-gpio = 54`, `enp-gpio = 77`, `enn-gpio = 78` with `4-0011` | **Zero** `/sys/class/leds/*` nodes (`leds_class_ktz8866_nodes = []`; 18 unrelated PMIC/MMC/HID LEDs exist); driven via DSI `qcom,mdss-dsi-bl-pmic-control-type = "bl_ctrl_external"` (`1..2047`) and `cooling_device15` (`panel0-backlight`) for `spinel_boe_nt36532` / `spinel_tianma_nt36532` |
| `4-0011` | `/soc/i2c@a8c000/ktz8866@11` (`0x00a8c000`) | `ktz,ktz8866b` -> driver `ktz8866b` (`name=ktz8866b`) | Shares TLMM (`pinctrl@f000000`, `0x65`) `hwen-gpio = 54`, `enp-gpio = 77`, `enn-gpio = 78` with `2-0011` | Coupled secondary WLED/LCD bias companion under `ktz8866a`/`ktz8866b` external DSI backlight control |
| `6-0034` | `/soc/i2c@884000/tfa98xx@34` (`0x00884000`) | `tfa,tfa98xx` -> driver `tfa98xx` | TLMM `reset-gpio = 115` | I2C device sysfs attributes `reg`, `rw`, `modalias`, `name`, `of_node`, `uevent` |
| `6-0035` | `/soc/i2c@884000/tfa98xx@35` (`0x00884000`) | `tfa,tfa98xx` -> driver `tfa98xx` | TLMM `reset-gpio = 117` | I2C device sysfs attributes `reg`, `rw`, `modalias`, `name`, `of_node`, `uevent` |
| `6-0036` | `/soc/i2c@884000/tfa98xx@36` (`0x00884000`) | `tfa,tfa98xx` -> driver `tfa98xx` | TLMM `reset-gpio = 118` | I2C device sysfs attributes `reg`, `rw`, `modalias`, `name`, `of_node`, `uevent` |
| `6-0037` | `/soc/i2c@884000/tfa98xx@37` (`0x00884000`) | `tfa,tfa98xx` -> driver `tfa98xx` | TLMM `reset-gpio = 116` | I2C device sysfs attributes `reg`, `rw`, `modalias`, `name`, `of_node`, `uevent` |
| `7-0034` | `/soc/i2c@888000/qcom,smb1396@34` (`0x00888000`) | `qcom,i2c-pmic` -> driver `i2c_pmic` | Companion charge pump | `/sys/class/power_supply/charge_pump_master` |
