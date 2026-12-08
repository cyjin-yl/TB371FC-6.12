# Round 7 Stock Live DT & Driver Binary Analysis -> Mainline Linux 6.12 Bring-Up Specifications

Date: 2026-12-08  
Scope: **Read-only live Android `/sys/firmware/devicetree/base/soc`, Huaqin `hw_info`, `/proc/kallsyms`, and offline read-only ELF/container inspection of `audio_tfa98xx.ko`, `audio_machine_kona.ko`, `tfa98xx_QS.cnt`, and `tfa98xx_YC.cnt` on the owner's physical TB371FC (`4.19.157-perf+`), cross-checked statically against pinned mainline Linux 6.12 DTS and backport driver anchors.** Zero vendor binaries or firmware files are committed, no device state was modified, and no physical Linux 6.12 boot or runtime peripheral bring-up is claimed.

## Executive Summary of Physical-Unit Mainline DTS Deltas

| Area | Base `sm8250-lenovo-tb371fc.dts` | Confirmed Live Physical TB371FC Hardware | Action Required for Mainline 6.12 |
| --- | --- | --- | --- |
| **Dual-DSI Panel** | Defaults to `lenovo,tb371fc-boe-nt36532` (`disabled`) | **Tianma NT36532** (`qcom,mdss_dsi_panel_spinel_tianma_nt36532_dsc_3k_video`, `ro.boot.lcm_otp_info=04`, `hw_info/lcm=panel-nt36532-dsi-vdo-tianma`) | Switch board DT to `lenovo,tb371fc-tianma-nt36532`; add `5.8 V` `pm8150l_lcdb` LAB/IBB & dual KTZ8866 backlight |
| **Quad TFA9894 Smart Amps** | `0x35` labeled `tfa9894_pri_r` (`Primary Right`), `0x37` labeled `tfa9894_sec_r` (`Secondary Right`) | **Swapped!** Stock `tfa98xx_QS.cnt` maps `0x37 = pri_r` (slot 1, right-up, reset GPIO 116) and `0x35 = sec_r` (slot 3, right-down, reset GPIO 117); fitted speaker variant is **`tfa98xx_QS.cnt`** (TLMM GPIO 71 = HIGH) | Fix `0x35`/`0x37` Primary/Secondary Right labels & TDM slots `0..3` on `PRI_TDM_RX_0`; load `QS` profile for GPIO 71 HIGH |
| **SSUSB / DP Redriver** | `&i2c15` `typec-mux@1c` (`onnn,nb7vpq904m`) | **`3-0028` (`&i2c9`, `0xa84000`, `0x28`, `hq_redriver,ps5169`)** bound to `ssusb redriver hq`; `6-001c` (`onnn,redriver`) is **UNBOUND** orphaned QRD remnant | Migrate base DTS from `&i2c15` `0x1c` (`nb7vpq904m`) to `&i2c9` `0x28` (`lenovo,tb371fc-ps5169`, `parade,ps5169`) |
| **Unported I2C Devices** | Absent from base DTS | `0-0028` (`&i2c1` `nxp,ctn730`), `7-0034` (`&i2c16` `qcom,smb1396`), `6-0064` (`&i2c15` `rtc6226` FM radio) are **live and bound** | Add DTS nodes + mainline drivers for CTN730, SMB1396 div2-CP, and RTC6226 |
| **Camera Power Rails** | `vreg_l13a_3p0` min `3.008 V`, `vreg_l7c_2p9` min `2.856 V`, `vreg_l2c_1p2` min `1.200 V` | Rear `ofilm_s5k4h7_rear_i` needs `pm8150_l13 = 2.8 V` (`cam_vana`) & `pm8150a_l7 = 2.8 V` (`cam_vaf`); front `txd_hi1339_front_i` needs `pm8150a_l2 = 1.1 V` (`cam_vdig`) | Lower regulator `regulator-min-microvolt` bounds before enabling CCI cameras |

---

## 1. Tianma NT36532 Dual-DSI 3K 144 Hz Panel (Live DT vs Mainline)

- **Fitted identity**: `msm_drm.dsi_display0=qcom,mdss_dsi_panel_spinel_tianma_nt36532_dsc_3k_video`, `ro.boot.lcm_otp_info=04`, `hw_info/lcm=panel-nt36532-dsi-vdo-tianma`, touch `hw_info/ctp=[Vendor]:TIANMA, [TP-IC]:NT36532, [fw]:0x1A`.
- **Dual-DSI Link Geometry**: Video burst mode (`dsi_video_mode`, `burst_mode`), controllers `0 + 1` (`0xae94000`, `0xae96000`), PHYs `0 + 1`, 4 data lanes per link, broadcast & sync-wait broadcast enabled, PLL0 clocks (`mux_byte_clk0`, `mux_pixel_clk0`), physical size `274 × 171 mm`.
- **Horizontal Timings (per link / combined)**: `hactive = 1472` (`2944` combined), `hfp = 201`, `hpw = 12`, `hbp = 60`, `htotal = 1745` (`3490` combined). Under 3:1 DSC (`8 bpp / 24 bpp`), compressed active width per link is `ceil(1472 / 3) = 491`, yielding `compressed_htotal_per_link = 764`.
- **Vertical & DFPS Timings (`dfps_immediate_porch_mode_vfp`, `vactive = 1840`, `vpw = 2`, `vbp = 182`)**:

| Refresh | VFP | Vtotal | Uncompressed Dual PCLK | Compressed Dual PCLK | Exact Bit Clock / Lane | Live DRM Mode String | Pen/Refresh DCS `0xb3` |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| **120 Hz** | 26 | 2050 | 858,540 kHz | 375,888 kHz | 1,127.664 MHz (DT base: **1,130 MHz**, byte clk **141.25 MHz**) | `2944x1840x120x375888vid` | `0x40` |
| **144 Hz** | 26 | 2050 | 1,030,248 kHz | 451,066 kHz | 1,353.197 MHz | `2944x1840x144x375888vid` | **`0x00`** |
| **60 Hz** | 2076 | 4100 | 858,540 kHz | 375,888 kHz | 1,127.664 MHz (base 1,130 MHz) | `2944x1840x60x375888vid` | `0x40` |
| **30 Hz** | 6176 | 8200 | 858,540 kHz | 375,888 kHz | 1,127.664 MHz (base 1,130 MHz) | `2944x1840x30x375888vid` | `0x40` |

- **DSC 1.1 Contract**: `qcom,display-topology = <2 2 2>` (2 LM, 2 DSC, 2 INTF), `version = 0x11` (1.1, `scr = 0`), `bpc = 8`, `bpp = 8`, `slice_width = 736` (2 slices/link, 4 across 2944 px), `slice_height = 20`, `slice_per_pkt = 1`, `block_pred_enable = true`.
- **DCS ON / OFF, Reset, PHY & Power Rails**:
  - **ON sequence (`dsi_lp_mode`)**: Tianma live DT carries **88 DCS packets (800 bytes)** ending in `51 07 ff`, `53 2c`, `55 01`, `11 00` (120 ms), `29 00` (100 ms) — **0 mismatches (88/88 byte-for-byte match)** against `tb371fc_tianma_init_sequence` in `mainline-port/backports/linux-6.12/panel-novatek-nt36523.c`. (By contrast, stock BOE DT carries 38 packets / 365 bytes without Tianma's 50-packet page-`0x23` CABC block.)
  - **OFF sequence (`dsi_hs_mode`)**: 2 packets (18 bytes): DCS `0x28` Display Off + `15 ms`, DCS `0x10` Enter Sleep + `60 ms`.
  - **Reset & TE**: `TLMM GPIO 69`, 5-stage raw-level reset `[1 10, 0 10, 1 10, 0 10, 1 10]` (10 ms each); TE on `TLMM GPIO 66` (`mdp_vsync`) with `te_signal_check`.
  - **DSI PHY**: `phy-timings = [00 25 0a 0a 1b 18 0a 0a 0a 02 04 00 1f 0f]`, `lane-config = <0xa0a 0xa0a 0xa0a 0xa0a 0x20008a8a>`, `regulator-settings = [1d 1d 1d 1d 1d]`, `strength-ctrl = [55 03 55 03 55 03 55 03 55 00]`.
  - **Power & Backlight**: `dsi_panel_pwr_supply_lab_ibb`: `vddio = 1.8 V` (62 mA, post-on 20 ms), `lab = pm8150l lcdb_ldo 5.8 V`, `ibb = pm8150l lcdb_ncp -5.8 V` (post-on 20 ms); DSI ctrl `vdda-1p2 = pm8150_l9`, PHY `vdda-0p9 = pm8150_l5`. External backlight (`bl_ctrl_external`, range `1..2047`, peak `420 nits`) driven by dual KTZ8866 (`2-0011 ktz8866a` on `i2c@994000`, `4-0011 ktz8866b` on `i2c@a8c000`) sharing `hwen = GPIO 54`, `enp = GPIO 77`, `enn = GPIO 78`.

---

## 2. Quad TFA9894 Smart Amps (`6-0034..6-0037`) — Fitted `QS` Variant & TDM Routing

- **Speaker-ID Selection (`audio_tfa98xx.ko` + `hw_info`)**:
  - `f000000.pinctrl` exports Linux `gpiochip1100` (`base = 1100`, `ngpio = 180`).
  - `tfa98xx_i2c_probe` requests Linux global GPIO **`1171`** (`1100 + 71` = **`TLMM GPIO 71`**), configures input, reads raw level, and frees the GPIO (`spk_gpio %d exit ,flag = %d` with `w2 = 71`).
  - `tfa98xx_probe` branches on `spk_flag`: **`0` (LOW) -> `fw_name_first = tfa98xx_YC.cnt`** (`spinel_230418Speaker_yc.speaker`); **`1` (HIGH) -> `fw_name_second = tfa98xx_QS.cnt`** (`spinel_230418Speaker_qs.speaker`), and registers the chosen name via `hq_register_hw_info(0x83, fw_name)`.
  - Live `/sys/class/huaqin/interface/hw_info/tfa98xx` reports **`tfa98xx_QS.cnt`** -> **TLMM GPIO 71 is `1` (HIGH)** on this physical tablet.
- **PRI_TDM Bus & Pinmux (`audio_machine_kona.ko`, `mixer_paths_qrd.xml`, `msm_cdc_pinctrl_pri`, `tfa98xx_QS.cnt`)**:
  - Playback BE DAI link: **`PRI_TDM_RX_0`** (`msm-dai-q6-tdm.36864`, AFE port `0x9000`) bound to 4-codec `tfa98xx_dai` (`tfa98xx.0034..0037` / `tfa98xx-aif-34..37`); capture link `PRI_TDM_TX_0` (`0x9001`).
  - Format: **4 channels (`Four`), `S32_LE` (32-bit slot `TDMSLLN=31`, 32-bit sample `TDMSSIZE=31`), `48 kHz`, `128 BCK/fs` (`TDMNBCK=4`, `BCLK = 6.144 MHz`), 4 slots (`TDMSLOTS=3`, `pri_tdm_dev_config` byte offsets `0, 4, 8, 12`)**.
  - TLMM `PRI_MI2S/TDM` pins (`msm_cdc_pinctrl_pri`): `GPIO 138` (`mi2s0_sck`), `GPIO 141` (`mi2s0_ws`), `GPIO 139` (`mi2s0_data0`), `GPIO 140` (`mi2s0_data1`).
- **Per-Amp Mapping & Mainline DTS `0x35`/`0x37` Swap Discovery**:

| I2C Addr | Stock `.cnt` Name | Stock Codec DAI | `mixer_paths_qrd.xml` Path (`TFA_CHIP_SELECTOR`) | Reset GPIO | TDM RX Sinks `0x23[3:0]/[7:4]` | Unique Slot `0x24[15:12]` | Mainline Base DTS Label | Status |
| --- | --- | --- | --- | ---: | --- | ---: | --- | --- |
| `0x34` | `pri_l` | `tfa98xx-aif-34` | `left-up-speaker` (`1`) | TLMM 115 | `0 / 1` | `0` | `tfa9894_pri_l` (`Primary Left`) | Matches |
| **`0x37`** | **`pri_r`** | `tfa98xx-aif-37` | **`right-up-speaker` (`2`)** | TLMM 116 | `0 / 1` | **`1`** | `tfa9894_sec_r` (`Secondary Right`) | **SWAPPED** |
| `0x36` | `sec_l` | `tfa98xx-aif-36` | `left-down-speaker` (`3`) | TLMM 118 | `2 / 3` | `2` | `tfa9894_sec_l` (`Secondary Left`) | Matches |
| **`0x35`** | **`sec_r`** | `tfa98xx-aif-35` | **`right-down-speaker` (`4`)** | TLMM 117 | `2 / 3` | **`3`** | `tfa9894_pri_r` (`Primary Right`) | **SWAPPED** |

---

## 3. Fitted PS5169 (`3-0028`) vs Unbound `6-001c`, CTN730, SMB1396, RTC6226 & Cameras

- **SSUSB / DP Redriver — `3-0028` (`ps5169`) vs Unbound `6-001c` (`onnn,redriver`)**:
  - **`3-0028`** (`/soc/i2c@a84000/hq_redriver@28`, GENI SE9 = mainline `&i2c9`, `gpio125/126`, `qup9`, `compatible = "hq_redriver,ps5169"`) is **BOUND** to `ssusb redriver hq`. Its `extcon` points to `/soc/qcom,spmi@c440000/qcom,pm8150b@2/qcom,usb-pdphy@1700` and it defines **no reset GPIO and no regulator in DT** (explaining why `sm8250-lenovo-tb371fc-ps5169-test-6.12.dts` uses `"lenovo,tb371fc-ps5169"` firmware-handoff mode). `/proc/kallsyms` confirms Huaqin's `ssusb_redriver` embeds `ps5169_{default,USB,USB_FLIP,USB_remove,DP,DP_FLIP,DP_remove,USB_AND_DP,USB_AND_DP_FLIP,USB_AND_DP_remove}_seq`.
  - **`6-001c`** (`/soc/i2c@884000/redriver@1c`, `compatible = "onnn,redriver"`) is **UNBOUND** because no `onnn,redriver` driver is registered in `/sys/bus/i2c/drivers`; it is a leftover Qualcomm Kona QRD DT node.
  - Note `3-0018` (`dhall@18`, `isentek,OCH8801-0`, `irq = GPIO 158`) on the same `&i2c9` bus is also **UNBOUND** (`hw_info/och_hall = Not support`).
- **NXP CTN730 Pen Wireless Charger (`0-0028`)**: `/soc/i2c@984000/ctn730@28` (`&i2c1`, `gpio4/5`, `compatible = "nxp,ctn730"`, bound to `ctn730`): `enable = TLMM 160`, `rst = TLMM 84`, `irq = TLMM 111` (`nfc_irq`). Stock `kallsyms`: `ctn730_{probe,read_reg,write_reg,i2c_send,dev_irq_handler,drm_notifier_callback,uevent}`. Absent from base `&i2c1`.
- **Qualcomm SMB1396 Charge Pump (`7-0034`)**: `/soc/i2c@888000/qcom,smb1396@34` (`&i2c16`, `gpio48/49`, `compatible = "qcom,i2c-pmic"`, bound to `i2c_pmic`): SPMI PM8150B GPIO 6 IRQ `<2 0xc5 0 8>` (`smb_stat_default`), `periph-map = <0x06 0x26 0x27>`; active child `qcom,div2_cp` (`qcom,smb1396-div2-cp-master`, driver `qcom,smb1398-charger`, `min-ilim = 750 mA`, `parallel-input-mode = 1`, `parallel-output-mode = 2`, `die_temp` on PM8150B VADC ch `0x0e`). Siblings `@35` and `@36` are `disabled`. Absent from base `&i2c16`.
- **Richwave RTC6226 FM Radio (`6-0064`)**: `/soc/i2c@884000/nq@64` (`&i2c15`, sharing the bus with quad TFA9894, `compatible = "rtc6226"`, bound to `rtc6226`, exposes `video4linux`): `fmint-gpio = TLMM 51`, `vdd = pm8150a_bob` (`3.296 V`), `vio = pm8150_s4` (`1.8 V`). Absent from base `&i2c15`.
- **Mitsumi MM8013 Fuel Gauge (`1-0055`)**: `/soc/i2c@98c000/mitsumi,mm8013@55` (`&i2c3`, `compatible = "mitsumi,mm8013c06"`, bound to `mm8013`), already staged in base `&i2c3`.
- **Cameras — `S5K4H7` Rear & `HI1339` Front (Phandle-Resolved Supplies & Regulator Conflicts)**:

| Camera | `hw_info` ID | Live DT Node | CSIPHY | MCLK / Reset | Stock Supplies -> Mainline Label | Mainline Regulator Conflict |
| --- | --- | --- | ---: | --- | --- | --- |
| **Rear (S5K4H7)** | `ofilm_s5k4h7_rear_i` | `qcom,cci@ac4f000/qcom,cam-sensor0` | 0 | `GPIO 94` (24 MHz) / `GPIO 93` | `vio=pm8150a_l5` (`1.8 V`), `vana=pm8150_l13` (`2.8 V`), `vdig=pm8150a_l3` (`1.2 V`), `vaf=pm8150a_l7` (`2.8 V`), `clk=titan_top_gdsc` | **`vreg_l13a_3p0`** min `3.008 V` > `2.8 V`; **`vreg_l7c_2p9`** min `2.856 V` > `2.8 V` |
| **Front (HI1339)** | `txd_hi1339_front_i` | `qcom,cci@ac50000/qcom,cam-sensor2` | 1 | `GPIO 95` (24 MHz) / `GPIO 92` | `vio=pm8150a_l5` (`1.8 V`), `vana=pm8150a_l4` (`2.8 V`), `vdig=pm8150a_l2` (`1.1 V`), `clk=titan_top_gdsc` | **`vreg_l2c_1p2`** min `1.200 V` > `1.1 V` |

## Verification

```bash
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_stock_dt_driver_analysis_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_stock_dt_driver_analysis_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_stock_dt_driver_analysis_contract.py --verify-git-add-only
```
