# Round 12: CTN730 WLC-HCI Protocol, SMB1396/SMB5 Charging Bounds, NT36532 AP500U Stylus, Camera Topology, Wakeup Sources & Dry-Run Boot v2 Packager

> **Scope & Safety**: Extracted strictly **read-only** from the live Lenovo TB371FC `/sys/firmware/fdt`, stock `boot_a` `Image` `.text`/`.rodata`, `/vendor/lib64/camera/com.qti.sensormodule.AX6637_*.bin` headers, and safe read-only sysfs nodes. Never invoked `ctn730/cn_test`, never read `ctn730/mac`/serials/MACs/IMEI/GUID, never wrote to or flashed any tablet partition. Zero vendor binaries or kernel images committed.

## 1. NXP CTN730 Wireless Stylus Charger (`SE1 @ 0x28`)

Disassembled directly from stock `boot_a` `Image` (`0x8028e0..0x805b50`, 12,912 B; `.rodata` `0x1ad8e6e..0x1ada39f`; safe live sysfs reading: `version=1041`, `attached=1`, `charge_state=Full`, `status=detected`, `enable=1`, `level=100`):

- **GPIOs**: `enable-gpios` = TLMM **160** (`ven_gpio`), `rst-gpios` = TLMM **84**, `interrupt-gpios` = TLMM **111** (**active-HIGH**; IRQ handler skips I2C read if GPIO is LOW).
- **WLC-HCI I2C Framing**: 2-byte header `[HDR, LEN]` followed by `LEN` payload bytes (`0..255`), where `HDR = (MT << 6) | (INS & 0x3F)`:
  - `MT = 0x00` (**CMD**, Host → CTN730): `i2c_master_send()`; retries **once** after **`1 ms`** if return is `-ENOTCONN` (`-107`).
  - `MT = 0x40` (**RSP**, CTN730 → Host): 10 handled opcodes from jump table `0x175a7b0` (`INS = 0x03, 0x04, 0x05, 0x06, 0x07, 0x10, 0x11, 0x20, 0x21, 0x23`).
  - `MT = 0x80` (**EVT**, CTN730 → Host): 8 handled opcodes from jump table `0x175a78a` (`INS = 0x00, 0x11, 0x12, 0x14, 0x15, 0x22, 0x23, 0x24`).
- **Key Verified TX Command Frames**:
  - `HOST_CTRL_RESET`: `[0x00, 0x01, 0x00]`
  - `HOST_CTRL_WRITE_SESSION_PARAM` (charging info on/off): `[0x07, 0x02, 0x00, 0x01|0x00]`
  - `CHG_ENABLE` (500 ms LE16 period): `[0x10, 0x02, 0xF4, 0x01]`
  - `CHG_DISABLE`: `[0x11, 0x00]`
  - `APP_CTRL_CHN_ENABLE`: `[0x20, 0x00]`
- **Key Verified RX Events & Quirks**:
  - `EVT 0x80` (`INS=0x00`): `0x00` initialized (notifies touch driver to open pen mode), `0x01` download mode, `0x02` fault.
  - `EVT 0x91` (`INS=0x11`): `0x00` stop, **`0x01` over-temperature charging stop** (`disable_chg due to overtemp`).
  - `EVT 0x92` (`INS=0x12`): device/UID state; **watchdog quirk**: if `hdr == {0x92, 0x01}` and `payload[0] == 0x04` persists **`> 300 ms`**, schedules `ctn730_dev_hard_reset` (`ven_gpio` LOW **`2000 ms`** → HIGH).
  - `EVT 0x94` (`INS=0x14`): charging state (`Charging` / `Notcharging` uevent).
  - `EVT 0x95` (`INS=0x15`): battery level `0..100`, with **`0xFF` mapped to `-1`** (`cmp w8, #0xff; csinv w2, w8, wzr, ne`).
  - **Suspend wakeup**: `pm_wakeup_ws_event(ws, 10000, false)` + `msleep(50)` before active-HIGH IRQ check.

Delivered in:
- `mainline-port/drivers/misc/tb371fc-ctn730-proto.h` (dual-use Linux 6.12 / ISO C11 host-tested header, firmware flash & `cn_test` intentionally omitted)
- `mainline-port/patches/round12/0002-misc-add-ctn730-wireless-stylus-charger-skeleton.patch`

## 2. SMB1396 / `SMB1398_V3` Charge Pump & PM8150B SMB5 Safety Profile

Verified from live stock `/sys/firmware/fdt` + `/sys/class/power_supply/charge_pump_master/uevent` (zero guessed limits):

- **SE16 `i2c@888000` @ `0x34`** (`qcom,smb1396-div2-cp-master`, bound via `smb1398_driver`, live `MODEL_NAME=SMB1398_V3`, `CHIP_VERSION=3`, `SLAVE_CHARGE_INFO=smb1395b`):
  - `qcom,periph-map = <0x06 0x26 0x27>`, `qcom,parallel-input-mode = <1>` (USBIN), `qcom,parallel-output-mode = <2>` (VBAT), IRQ = PM8150B `gpio6` (`smb_stat_default`, level-low).
  - **`qcom,div2-cp-min-ilim-ua = 750,000 uA`** (`750 mA`), live **`MIN_ICL = 1,500,000 uA`** (`1.5 A` = `2 × min_ilim`), `die_temp` = PM8150B VADC channel `0x0e`.
  - 7 sub-IRQs: `temp-shdwn (0x26,1)`, `div2-irev (0x26,3)`, `usbin-uv (0x26,5)`, `usbin-ov (0x26,7)`, `div2-ilim (0x27,5)`, `div2-win-uv (0x27,6)`, `div2-win-ov (0x27,7)`.
  - Verified registers in `smb1398` disassembly: `0x2603`, `0x2631`, `0x265b`, `0x267a`, `0x2680`, `0x2682`, `0x27c3`.
- **PM8150B `qcom,qpnp-smb5` & Battery (`10,200 mAh`, Mitsumi `mm8013` fuel gauge on SE3 `@ 0x55`)**:
  - `fv-max-uv` = **`4,490,000` uV** (`4.49 V`), `jeita-fv` = **`4,450,000` uV** (`4.45 V`, `0..50 °C`), `auto-recharge-vbat` = **`4,380` mV**.
  - `fcc-max-ua` = **`6,000,000` uA** (`6.0 A`), `jeita-fcc` = **`3,000,000` uA** (`3.0 A`, `0..15..45..50 °C`), `otg-cl-ua` = `1,800,000` uA, `hvdcp2-max-icl-ua` = `2,000,000` uA.
  - `charger-temp-max` = `800` (`80.0 °C`), `smb-temp-max` = `800` (`80.0 °C`), `wd-bark-time-secs` = `16 s`, `chg-control-gpio` = PM8150 GPIO 10.
  - Full 16-step `thermal-mitigation` (`4.0 A → 0.5 A`) and `pd-thermal-mitigation` (`6.0 A → 2.1 A`) recorded in the JSON contract.

## 3. Novatek NT36532 + AP500U 14-Byte Stylus Report (`SPI14`)

Verified from stock `nvt_ts_work_func` (`0xa5bc20..0xa5bd78`), `/proc/nvt_fw_version` (`fw_ver=26`, `x_num=60`, `y_num=40`), and live `getevent -p`:

- **10× super-resolution** (`18400 × 29440` for `1840 × 2944` panel; confirmed by stock ring-buffer reciprocal divide `umull * 0xcccccccd >> 35` = `/ 10` at `0xa5bda8`, matching `novatek,super-resolution = <10>` in base DTS!).
- **14-byte `point_data[66..79]` layout**:
  - `[66]`: `pen_format_id` (`0x01` active, `0xF0` pen ID → `input_sync()`, `0xFF` release, other → error)
  - `[67..68]`: `pen_x` (BE16, `0..18400`), `[69..70]`: `pen_y` (BE16, `0..29440`), `[71..72]`: `pen_pressure` (BE16, `0..4095`)
  - `[73]`: `pen_tilt_x` (**signed `int8_t`, ARM64 `ldrsb` @ `0xa5bc64`**, `-60..+60°`), `[74]`: `pen_tilt_y` (**signed `int8_t`, `ldrsb` @ `0xa5bc6c`**, `-60..+60°`)
  - `[75..76]`: `pen_distance` (BE16, `0..1`), `[77]`: buttons (`bit 0 = BTN_STYLUS`, `bit 1 = BTN_STYLUS2`), `[78]`: `pen_battery` (`u8`), `[79]`: tail/reserved.
- Delivered fix in `mainline-port/patches/round12/0001-input-nt36523-explicit-signed-tilt-and-pen-id-sync.patch`: replaces misleading `(int32_t)point_data[73..74]` cast with explicit `(int8_t)` and mirrors stock `input_sync()` on `0xF0` pen ID frames.

## 4. Camera Topology & Wakeup Sources

| Slot | Sensor SKU(s) | CCI / CSIPHY | 7-bit I2C (8-bit) | Chip ID (Reg) | MCLK / Reset | Rails | Actuator / Flash |
|---|---|---|---|---|---|---|---|
| Rear 8 MP (`cam-sensor0`, yaw 180°, roll 90°) | `AX6637_ofilm_s5k4h7_main` | `cci0` (`ac4f000`) / `csiphy0` (`ac6a000`) | `0x10` (`0x20`) | `0x487b` (`0x0000`) | MCLK0 GPIO 94 (24 MHz) / GPIO 93 | `L5C` 1.8V, `L13A` 2.8V, `L3C` 1.2V | `gt9772` (`L7C` 2.8V), PM8150L flash `d300` (1.5 A max) |
| Rear 8 MP 2nd-source | `AX6637_qtech_gc08a3_main` | `cci0` (`ac4f000`) / `csiphy0` (`ac6a000`) | `0x31` (`0x62`) | `0x08a3` (`0x03f0`) | MCLK0 GPIO 94 (24 MHz) / GPIO 93 | `L5C` 1.8V, `L13A` 2.8V, `L3C` 1.2V | `dw9718p` (`L7C` 2.8V), PM8150L flash `d300` |
| Front 13 MP (`cam-sensor2`, yaw 0°, roll 270°) | `AX6637_{ofilm,txd}_hi1339_front` | `cci1` (`ac50000`) / `csiphy1` (`ac6c000`) | `0x20` (`0x40`) | `0x1339` (`0x0716`) | MCLK1 GPIO 95 (24 MHz) / GPIO 92 | `L5C` 1.8V, `L4C` 2.8V, `L2C` 1.1V | Fixed focus; EEPROM `@ 0x51` (`0xa2`) |

- **Keyboard dock** (`SE13 i2c@a94000 @ 0x60`): `Lenovo Keyboard Pack for Spinel` (`i2c_hid`, VID:PID **`17EF:6175`**, IRQ GPIO 110, reset GPIO 114, wake/resume GPIO 108, active `wakeup39`).
- **Digital Hall sensor** (`SE9 i2c@a84000 @ 0x18`): `isentek,OCH8801-0` (IRQ GPIO 158) — present in stock DT but **unbound** (`3-0018` has no driver symlink on live reference unit), kept `status = "disabled"`.
- **Goodix fingerprint**: IRQ GPIO 23, reset GPIO 85, VDD `L11C` (`fp_wakelock`).
- **System wakeup sources**: `pm8150{,b,l}:power-on@800`, `pm8150_rtc`, `alarmtimer`, `gpio_keys` (vol_up PM8150 GPIO 6), `ctn730` (`wakeup33`), `5-0060` (`wakeup39`), `qca6390` WLAN/BT (`b0000000.cnss-qca6390`, `1c00000.pcie`, `998000.qup_uart`), `a600000`/`a800000.ssusb`, `usbpd0`, `pm8150b:qpnp-smb5`, `charge_pump_master` (`smb1396@34:div2_cp`), `NVTCapacitivePen` (`wakeup59 input9`).

Staged conservatively (`status = "disabled"`) in `mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round12-peripherals-6.12.dts` (verified 0 errors, 0 warnings with `cpp -nostdinc` + `dtc`).

## 5. Strictly Dry-Run Android `boot.img` v2 Packager

`mainline-port/scripts/pack-tb371fc-boot-v2.py` builds & verifies stock-compatible AOSP `boot_img_hdr_v2` images (`1,660`-byte header, `4,096`-byte pages, `dtb_offset=0x01f00000`, `96 MiB` limit, SHA-1 `id[32]`) in pure Python, **refuses any `/dev/*` or block/char output path**, and includes read-only `verify-stock-sha256` support. Verified **byte-for-byte identical** to system `/bin/mkbootimg` on synthetic inputs (`20,480` B, SHA-256 `1a5952f1bda7b14a4be6bf17d53d54d86bd431f250f94d7862a3e0e2f04b45bc`).
