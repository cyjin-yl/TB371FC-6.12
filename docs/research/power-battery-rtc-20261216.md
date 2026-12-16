# Battery, RTC and power management on the direct-ABL 6.12 kernel (2026-12-16)

Status of each item is **observed** on the tablet unless marked *inferred* or *plan*.
Kernel: `6.12.114-tb371fc-icc1` (Wi-Fi v1 recovery image, see
[direct-abl-handoff-20261217.md](direct-abl-handoff-20261217.md)). Readings were
taken over the USB ACM shell at 20:48–21:00 UTC without changing device state.

## RTC (PM8150 `rtc@6000`)

- The platform device `c440000.spmi:pmic@0:rtc@6000` exists; `pm8150.dtsi` enables it
  by default. No driver is bound: `CONFIG_RTC_DRV_PM8XXX=m` and the module was not in
  any signed cohort so far. `/sys/class/rtc` is empty and the clock starts at 1970.
- The counter itself runs. Raw SPMI registers read through regmap debugfs
  (`/sys/kernel/debug/regmap/0-00/registers`, 9 bytes per register line):
  `0x6046 = 0x80` (RTC enabled), `0x6048..0x604b = ad 51 07 00`, three seconds later
  `b0 51 07 00` → 0x000751ad → 0x000751b0, one count per second.
  Alarm registers `0x6140..0x6147` are all zero.
- *Inferred:* the counter (479,661 s ≈ 5.55 days) is time since the RTC was last
  reset, not wall time; Android keeps the offset elsewhere. `qcom,pm8941-rtc`
  without `allow-set-time` reads this raw value, so Linux needs an offset
  (`nvmem` cell or user space) to get wall time.
- *Plan:* `rtc-pm8xxx.ko` comes from the signed platform cohort
  (`.github/workflows/r34-signed-platform.yml`); no DT change needed.

## Battery and charging

- Stock DT: fuel gauge `mitsumi,mm8013c06` at 0x55 on `i2c@98c000` (mainline `i2c3`);
  charger `qcom,qpnp-smb5` (PM8150B) with `fv-max-uv` 4,490,000 and `fcc-max-ua`
  6,000,000; charge pumps SMB1390 (+slave), SMB1396 and SMB1398 are described.
- Kernel: `CONFIG_FUEL_GAUGE_MM8013=y` (built in). The board DTS already has
  `fuel-gauge@55` (`mitsumi,mm8013`) on `i2c3`; the diagnostic DT disabled `i2c3`,
  so only `nt36523-stylus-battery` shows under `/sys/class/power_supply`.
  The platform diagnostic DTS re-enables `i2c3`
  (`sm8250-lenovo-tb371fc-direct-abl-platform-diag-6.12.dts`). Not yet booted.
- PM8150B charger registers (SID 2, raw): `0x1006..0x100f = 47 08 00 50 00 80 00 00 44 00`,
  USB input `0x1306..0x130b = 01 00 00 00 00 00`, Type-C `0x1506..0x150d = 40 41 00 2c 19 28 00 06`.
- *Inferred (vendor smb5 register names, from memory, not re-checked against source):*
  `0x1006` bits 2:0 = 7 is `DISABLE_CHARGE`, i.e. the battery is **not charging**
  under this kernel although USB is connected. Mainline 6.12 has no PM8150B (smb5)
  charger driver; `qcom_pmi8998_charger` covers PMI8998/PM660 only. Until a driver
  exists, long sessions on 6.12 drain the battery.
- PON registers (raw): PM8150 `0x808..0x80f = 03 00 00 00 00 00 00 00`, same on PM8150B.
- PMIC revision bytes `0x103..0x105`: SID0 `03 51 1e`, SID2 `02 51 20`, SID4 `02 51 27`.

## Power-management baseline

- `/sys/power/state`: `freeze mem disk`; `mem_sleep`: `[s2idle]` only.
- cpuidle: WFI plus `cpu-sleep-0-0` (little) / `cpu-sleep-1-0` (big); PSCI domain idle built in.
- cpufreq (`qcom-cpufreq-hw`, schedutil): policy0 300000–1804800 kHz (17 OPPs),
  policy4 710400–2419200 (18), policy7 844800–2841600 (20).
- 28 thermal zones at 36–40 °C idle; cooling devices: three cpufreq, GPU devfreq, `ath11k_thermal`.
- 19 generic power domains on, 5 wakeup sources.
- `qcom_stats` (`=m`) was not loaded, so RPMh/AOSS sleep counters are unread. It is
  part of the platform cohort.
- Not yet tested: s2idle entry/exit, wake sources, suspend current, regulator
  state in idle, thermal throttling under load.

## Open

1. Boot the platform DT and cohort; read `mm8013` capacity/voltage/current/temperature.
2. Load `rtc-pm8xxx`, check `/sys/class/rtc/rtc0` and `hwclock`.
3. Load `qcom_stats`, record `/sys/kernel/debug/qcom_stats/*` before/after s2idle.
4. Charging: confirm the register decode against vendor source, then decide between
   a minimal smb5 driver and a user-space enable for test sessions.
