# Round 8 Stock Kernel & Live DT Analysis: SPI14 NT36532 Touch/Stylus, Exact PS5169 Register Sequences, CTN730/SMB1396/Wakeup Sources & Add-Only Fixup DTS

Date: 2026-12-08  
Scope: **Strictly read-only live Android sysfs/proc/DT inspection and read-only extraction of `ps5169_*_seq` and driver strings/offsets from the uncompressed arm64 `4.19.157-perf+` kernel image in slot `_a`, paired with an add-only Linux 6.12 candidate fixup DTS overlay ([sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts](../../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts)).** Zero vendor binaries or sensitive identifiers are committed, no device partition or runtime state was modified, and no physical Linux 6.12 runtime bring-up is claimed.

---

## 1. Exact Stock PS5169 Register Sequences & USB3/DP Alt-Mode Path

Read-only lookup via `kallsyms_offsets` (`boot_a` offset `0x1824b00`, `121,415` symbols) located all 10 Huaqin `ssusb redriver hq` register sequence tables (`0x0228dfd0..0x0228e097`) and `ssusb_redriver_gen_dev_set` (`0x009f9588`). Every entry is a 3-byte tuple `{ u8 reg; u8 val; u8 delay_ms }`: when `delay_ms != 0`, the driver calls `msleep(delay_ms)`; otherwise it executes `regmap_write(regmap, reg, val)`.

### 1.1 `ps5169_default_seq` (28 tuples = 84 bytes @ `0x0228dfd0`, Board Init & EQ)

1. **I2C soft reset** (no hardware reset GPIO exists in stock DT): `0x9d = 0x80` -> `msleep(10)` (`00 00 0a`) -> `0x9d = 0x00`.
2. **Base safe state**: `0x40 = 0x80` (`CONFIG_REG` base), `0x04 = 0x44`, `0xa0 = 0x02` (`AUX_MONITORING` disabled).
3. **TB371FC board-specific EQ/gain tuning** (22 writes):
   - USB RX/TX & DP EQ: `0x51=0x87`, `0x50=0x20`, `0x54=0x11`, `0x5d=0x66`, `0x52=0x50`, `0x5e=0x06`, `0x77=0x00`, `0x78=0x7c`
   - Misc/gain clears & bias: `0x55..0x5b = 0x00`, `0x5f=0x00`, `0x60=0x00`, `0x61=0x03`, `0x65=0x40`, `0x66=0x00`, `0x67=0x03`, `0x75=0x0c`.

### 1.2 Exact Mode-Transition Sequences (`0x0228e024..0x0228e097`)

| Stock Sequence | `0x40` (`CONFIG`) | `0x8d` (`RX1_LFPS`) | `0x90` (`RX2_LFPS`) | `0xa0` (`AUX_MON`) | `0xa1` (`HPD_LVL`) | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `ps5169_USB_seq` | `0xc0` | `0x01` | `0x01` | — | — | USB3 normal + 50 Ω LFPS |
| `ps5169_USB_FLIP_seq` | `0xd0` | `0x01` | `0x01` | — | — | USB3 reversed + 50 Ω LFPS |
| `ps5169_USB_remove_seq` | `0x80` | `0x00` | `0x00` | — | — | USB3 detach |
| `ps5169_DP_seq` | `0xa0` | — | — | `0x00` | `0x04` | 4-lane DP normal + AUX/HPD |
| `ps5169_DP_FLIP_seq` | `0xb0` | — | — | `0x00` | `0x04` | 4-lane DP reversed + AUX/HPD |
| `ps5169_DP_remove_seq` | `0x80` | — | — | `0x02` | `0x00` | DP detach |
| `ps5169_USB_AND_DP_seq` | `0xe0` | `0x01` | `0x01` | `0x00` | `0x04` | 2L USB3 + 2L DP normal |
| `ps5169_USB_AND_DP_FLIP_seq` | `0xf0` | `0x01` | `0x01` | `0x00` | `0x04` | 2L USB3 + 2L DP reversed |
| `ps5169_USB_AND_DP_remove_seq` | `0x80` | `0x00` | `0x00` | `0x02` | `0x00` | Detach (`0x40`, `0xa0`, `0x8d`, `0x90`, `0xa1`) |

- **Mainline `ps5169.c` Driver Gap Identified**: Every mode-transition register and bit (`0x40`, `0x8d`, `0x90`, `0xa0`, `0xa1`) matches `mainline-port/drivers/usb/typec/mux/ps5169.c` **100% identically**, **except** that in `firmware_handoff` mode (`lenovo,tb371fc-ps5169`), `ps5169.c` skips reading `parade,fine-tune-lfps-swing`, leaving `tune_lfps = false` and omitting the `0x8d = 0x01` / `0x90 = 0x01` writes that stock TB371FC performs on every USB3 attach. The Round 8 fixup DTS adds `parade,fine-tune-lfps-swing;` to `&i2c9` `typec-retimer@28`, and a follow-up driver patch should honor `parade,fine-tune-lfps-swing` even under `firmware_handoff`.
- **PM8150B PDPHY / QMP PHY / DP Display Live Graph**:
  - `qcom,usb-pdphy@1700` (`extcon4`, PD rev `3`, Type-C rev `1.3`, `default-sink-caps = 5V/3A, 9V/3A, 12V/2.25A`) feeds `ssusb@a600000` (`dwc3` `super-speed-plus`, `200 MHz` core clk), `ssphy@88e8000` (`qcom,usb-ssphy-qmp-dp-combo`, `vdd = 912 mV`), `qcom,dp_display@ae90000` (`qcom,dp-aux-switch = fsa4480@42`, `usbplug-cc-gpio = TLMM 65`, `max-pclk = 675 MHz`, `MST`/`DSC`/`FEC`/`widebus`, `aux-cfg0..9 = 2000 2413 28a4 2c00 300a 3426 380a 3c03 40b7 4403`), and `hq_redriver@28` (`PS5169`).

---

## 2. SPI14 Novatek NT36532 Touch & AP500U Active Stylus

- **Live DT & Firmware**:
  - Controller `/soc/spi@880000` (`qcom,spi-geni`, `spi-max-frequency = 50 MHz`), child `novatek@0` (`novatek,NVT-ts-spi`, bound to `NVT-ts` on `spi0.0`, `spi-max-frequency = 9.6 MHz`, `reset = TLMM 56`, `irq = TLMM 68` with flags `0x2001` edge-rising, `panel = <&boe &tianma>`, no `panel-id-gpios` in stock DT).
  - `/proc/nvt_fw_version`: **`fw_ver=26` (`0x1A`), `x_num=60`, `y_num=40`, `button_num=0`**; `/proc/nvt_fw_status`: **`0xA3`**.
  - Stock kernel embeds exact firmware filenames **`novatek_ts_tm_fw_6.bin`** (Tianma, 245,760 B) and **`novatek_ts_fw_boe_6.bin`** (BOE, 245,760 B).
- **Live Input Axis Contract (`getevent -lp`, read-only ioctl)**:
  - **`NVTCapacitiveTouchScreen`** (`/dev/input/event8`, `BUS_SPI 0x001c`, `INPUT_PROP_DIRECT`): `ABS_MT_SLOT 0..9` (10 fingers), `ABS_MT_POSITION_X 0..18400`, `ABS_MT_POSITION_Y 0..29440` (`10x` super-resolution), `ABS_MT_TOUCH_MAJOR 0..255`, `ABS_MT_TRACKING_ID 0..65535`, `ABS_MT_PRESSURE 0..1`, keys `KEY_POWER`, `BTN_TOUCH`.
  - **`NVTCapacitivePen`** (`/dev/input/event9`, `BUS_SPI 0x001c`, `INPUT_PROP_DIRECT`): `ABS_X 0..18400`, `ABS_Y 0..29440`, `ABS_PRESSURE 0..4095` (12-bit), `ABS_DISTANCE 0..1`, `ABS_TILT_X -60..60`, `ABS_TILT_Y -60..60`, keys `BTN_TOOL_PEN`, `BTN_TOUCH`, `BTN_STYLUS`, `BTN_STYLUS2`.
- **Protocol vs Upstream `novatek-nvt-ts`**:
  - Uses SPI page-select (`0xFF` + 2-byte upper address), 108-byte touch buffer (`POINT_DATA_LEN = 108`) + 14-byte pen subpacket at offset 66 (`PEN_DATA_LEN = 14`, `format_id = 0x01` coords / `0xF0` pen ID / `0xFF` absent), WDT recovery markers `0xFD`/`0xFE`, and host command `0x7B` to disable pen reporting when docked/charging on CTN730.
  - Upstream Linux 6.12 `drivers/input/touchscreen/novatek-nvt-ts.c` is **I2C-only** and cannot drive TB371FC; the out-of-tree SPI no-flash driver (`mainline-port/patches/0002-input-touchscreen-add-nt36523-spi-pen.patch`) is required.

---

## 3. CTN730 (`0-0028`), SMB1396 (`7-0034`) Dual-Charger & Suspend/Wakeup Sources

- **CTN730 (`0-0028` on `&i2c1`)**: Requires `I2C_FUNC_I2C`, GPIOs `enable=160`, `rst=84`, `irq=111`, registers wakeup source `ctn730`, coordinates with `NVT-ts` via `ctn730_notifier_*` (`TP is ready!` / `nvt_support_pen_set_nfc`) and display power via `ctn730_drm_notifier_callback`, and reports dock/charging updates via `ctn730_uevent`.
- **Dual-Charger Architecture (`qpnp-smb5` + `SMB1396`)**:
  - PM8150B `qcom,qpnp-smb5`: `fastchg-current-ma = 6000`, `fcc-max-ua = 6000000`, `fv-max-uv = 4490000`, `lenovo,jeita_enable = 1` (`0..50 °C`: `3.0 A` main / `4.45 V` FV), `charger-temp-max = 80.0 °C`.
  - Parallel divide-by-2 charge pump `7-0034` (`charge_pump_master`): reports `MODEL_NAME=SMB1398_V3` (`CHIP_VERSION=3`, `SLAVE_CHARGE_INFO=smb1395b`), `PARALLEL_MODE=1`, `PARALLEL_OUTPUT_MODE=2`, `MIN_ICL=1.5 A` (DT `min-ilim=750 mA`), PM8150B GPIO 6 IRQ.
- **Sleep States & Wakeup Sources**:
  - `/sys/power/state = freeze mem`, `/sys/power/mem_sleep = s2idle [deep]`, 150 registered wakeup sources.
  - `/sys/power/rpmh_stats/master_stats` tracks `APSS`, `ADSP`, `CDSP`, `SLPI`, and `SLPI_ISLAND`; `/sys/power/system_sleep/stats` tracks `aosd`, `cxsd`, and `ddr`.
  - Key hardware wakeup sources: `pm8150_rtc`, `alarmtimer`, `ctn730`, `lenovo_jeita`, `qpnp-smb5`, `charge_pump_master`, `smb1396@34:div2_cp`, `usbpd0`, `gpio_keys`, `event8` (touch), `event9` (pen), `qcom_rx_wakelock` (QCA6390), `bluetooth_timer`.

---

## 4. Round 8 Add-Only Fixup DTS Overlay

`mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts` includes unchanged `sm8250-lenovo-tb371fc.dts` and consolidates all 6 verified fixup groups cleanly (Tianma NT36532 compatible + dual KTZ8866, TFA9894 `0x35`/`0x37` swap fix + `pri_tdm_active` + `speaker_id_default` GPIO 71, PS5169 `&i2c9 @28` + `parade,fine-tune-lfps-swing` replacing unbound `&i2c15 @1c`, camera regulator floors for `vreg_l13a_3p0`/`vreg_l7c_2p9`/`vreg_l2c_1p2`, SPI14 NT36532 rising-edge IRQ metadata, and disabled staged nodes for CTN730, SMB1396, and RTC6226).

## Verification

```bash
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_round8_hw_fixups_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round8_hw_fixups_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round8_hw_fixups_contract.py --verify-git-add-only
```
