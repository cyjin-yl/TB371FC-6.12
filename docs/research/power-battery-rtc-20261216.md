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

## r35 hardware run (21:11 UTC): fuel gauge and Wi-Fi v2 cohort

Image `tb371fc-612-diag-recovery-r35.img` (19,222,528 B, sha256 `6be3179b…deb3f4d`):
signed cohort from run 49896969965 (Image sha256 `b88562e3…6776d80`, 47 modules, one
key), DTB from the platform diagnostic DTS (sha256 `a918dfea…e116322`), r34 command
line, QCA6390 firmware and signed regdb staged in the initramfs. The previous
`recovery_a` content was saved first (full partition sha256 `f98f2dff…869c05d`; its
first 19,230,720 bytes hashed `9616b066…`, which is **not** the Wi-Fi v1 image hash
in the handoff, so some other image had been written in between). Only `recovery_a`
was written; readback matched; slot stayed `_a`.

- `mm8013` bound on `i2c3`: capacity 21 %, voltage 3.669 V, current 1.005–1.010 A
  (driver sign convention not checked; status `Discharging`), charge_now 1782 mAh,
  charge_full 7918 mAh, design 10000 mAh, 589 cycles, 32.5 °C, health Good,
  time-to-empty 99 min. About 3.7 W drain with the panel on and USB attached,
  consistent with the charger being off.
- All 15 Wi-Fi closure modules loaded (`michael_mic` first). PCIe0: "Phy link never
  came up" at 11.36 s, then `17cb:1101` enumerated at 11.54 s; ath11k_pci QCA6390
  hw2.0, MHI power on, fw `0x10121492`, `wlan0` present. cfg80211 logged no
  regulatory.db error. Association not attempted yet (needs the owner's network).
- `qcom_geni_serial 998000.serial: Invalid line -19`: UART6 has no `hsuart` alias in
  the board DTS, so Bluetooth cannot probe; interconnect/rpmhpd `sync_state()` stay
  pending on it. Needs an alias in the board file.

## Open

1. Boot the platform DT and cohort; read `mm8013` capacity/voltage/current/temperature.
2. Load `rtc-pm8xxx`, check `/sys/class/rtc/rtc0` and `hwclock`.
3. Load `qcom_stats`, record `/sys/kernel/debug/qcom_stats/*` before/after s2idle.
4. Charging: confirm the register decode against vendor source, then decide between
   a minimal smb5 driver and a user-space enable for test sessions.
