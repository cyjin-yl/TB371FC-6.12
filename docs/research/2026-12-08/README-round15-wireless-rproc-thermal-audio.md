# Round 15 — QCA6390 Wireless (PCIe0 + BT UART6), 18/18 PIL Reserved-Memory & Metadata-Only Firmware Inventory, WCD938x Audio Capture UCM2, and 3-PMIC ADC5 Thermal/Sleep Closure

**Date:** 2026-12-08  
**Target:** Lenovo TB371FC (`SM8250 / kona`, Linux `6.12.114` `arm64`)  
**Provenance:** Strictly read-only stock Android DT/sysfs/XML/firmware-metadata audit on unmodified TB371FC + real upstream Linux `6.12.114` DTS compilation on ephemeral `tmpfs` (deleted cleanly right after capture). Zero physical writes/flashes, zero MAC/NV/persist/calibration reads, zero proprietary blobs or host/PII strings committed.

---

## 1. Round 15 Mainline DTS (`sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts`)

Stacks strictly add-only on Round 14 (`sm8250-lenovo-tb371fc-round14-bringup-6.12.dts`) and compiles cleanly against real upstream Linux `6.12.114` (`arch/arm64/boot/dts/qcom` + `0016` + Round 10 compat patches) with **0 `dtc` warnings** under BOTH Linux 6.12 Kbuild `DTC_FLAGS` AND strict `-Wunit_address_vs_reg` mode:

- **DTS Source:** [`mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts`](../../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round15-wireless-rproc-thermal-6.12.dts) (SHA-256 `0fb3e767e6a2abd078d4cbc671c0a32a41f6e145d139c297ecbc0ad9962ee7dc`)
- **Real Upstream `6.12.114` DTB Receipt:** `136,439` B, `1,140` nodes, `0` strict `dtc` warnings, `0` Kbuild `dtc` warnings, SHA-256 `78b316f1ff31850a49e56b2512a9459ccb13865b73f5ffaf89b249eeb42e567a` (also passes all Round 14 `tb371fc-bringup-preflight.py verify-dtb` invariants).

---

## 2. QCA6390 Wi-Fi (PCIe0) & Bluetooth (`&uart6`) Hardware Bug Caught & Fixed

Live read-only `/sys/bus/pci/devices` and `/sys/firmware/devicetree/base` inspection caught a critical wiring bug in the base `sm8250-lenovo-tb371fc.dts`:

- **Base DTS bug:** `sm8250-lenovo-tb371fc.dts` only configured `wake-gpios` on `&pcie1` and never enabled `&pcie0`, `&pcie0_phy`, or `&pcieport0 { wifi@0 }`.
- **Verified Physical PCIe Topology:**
  - `0000:00:00.0` (`17cb:010b`, `pci-msm-rc`) and `0000:01:00.0` (`17cb:1101`, `cnss_pci` -> mainline `ath11k_pci`) reside on **PCIe0 (`1c00000`, `qcom,wlan-rc-num = <0>`)** with `PERST# = TLMM 79`, `CLKREQ# = TLMM 80`, `WAKE# = TLMM 81`.
  - **PCIe1 (`1c08000`) has NO endpoint attached** (`status = "disabled"` in Round 15 DTS).
- **QCA6390 Power Rails & Control GPIOs (resolved from `/soc/rsc@18200000`):**
  - Rails: `S6A` (`vdd-wlan-aon`/`dig`, `950 mV`), `S4A` (`vdd-wlan-io`, `1.8 V`), `S5A` (`vdd-wlan-rfa1`, `1.9 V`), `S8C` (`vdd-wlan-rfa2`, `1.35 V`), `L5C` (`pm8150a_l5` `wlan-ant-switch-supply`, `1.8 V`).
  - GPIOs: `WLAN_EN = TLMM 20`, `BT_EN = TLMM 21`, `QCA_SW_CTRL = GPIO 124` (`0x7c`, wired as `swctrl-gpios` + `wlan_swctrl_state` on `qca6390-pmu`).
- **Bluetooth HS-UART (`&uart6` @ `0x998000`) & Debug Console (`&uart12` @ `0xa90000`):**
  - Stock BT UART6 uses GIC SPI `607` (`0x25f`), RX wakeup `TLMM 19` (`0x13`), `qcom,wakeup-byte = <0xfd>`, and `3200000` bps (`max-speed = <3200000>` + `wakeup-source` added on `&uart6/bluetooth`).
  - Stock debug console `&uart12` (`0xa90000`) is `status = "okay"`.

---

## 3. Remoteproc (`ADSP`/`CDSP`/`SLPI`/`Venus`/`GPU`/`IPA`) & Metadata-Only Firmware Inventory

- **18/18 Upstream SM8250 PIL Reserved-Memory Match:** Every single PIL carveout in upstream Linux `6.12.114` `sm8250.dtsi` (`hyp_mem@80000000` through `cdsp_secure_heap@8bf00000`) matches physical TB371FC byte-for-byte — **0 `/delete-node/` overrides required** (unlike Xiaomi SM8250 tablets).
- **Extra Stock Carveout Reserved:** `res_xbl_uefi_log_region@80880000` (`0x80880000`, size `0x14000` / `80 KiB`, `no-map`, between `cmd_db` and `smem_mem`) added as `xbl_uefi_log_mem: memory@80880000`.
- **Subsystems Wired:** `&venus` (`qcom/sm8250/lenovo/tb371fc/venus.mbn`, `status = "okay"`) and `&gpu` `zap-shader` (`qcom/sm8250/lenovo/tb371fc/a650_zap.mbn`, `memory-region = <&gpu_mem>`). Stock `qcom,ipa@1e00000` is `status = "disabled"` (Wi-Fi-only SKU), matching upstream `sm8250.dtsi` omitting `&ipa`.
- **Metadata-Only Inventory (18 entries, ZERO blobs/MAC/NV/persist):** [`docs/research/2026-12-08/tb371fc-firmware-inventory-manifest.json`](./tb371fc-firmware-inventory-manifest.json) (SHA-256 `e218d075870da13da728f3ef77fea5fd14dae2f65c848b52493df06db34788b6`).

| Group | Stock Source | Size (B) | Magic4 | Segments / Variants | Linux 6.12 Destination |
| --- | --- | ---: | --- | --- | --- |
| PIL `adsp` | `/vendor/firmware_mnt/image/adsp.mdt` | `8,220` | `0x7f454c46` | `19` `.b*` + `adspr.jsn`, `adspua.jsn` | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/adsp.mbn` |
| PIL `cdsp` | `/vendor/firmware_mnt/image/cdsp.mdt` | `7,660` | `0x7f454c46` | `10` `.b*` + `cdspr.jsn` | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/cdsp.mbn` |
| PIL `slpi` | `/vendor/firmware_mnt/image/slpi.mdt` | `8,380` | `0x7f454c46` | `21` `.b*` + `slpir.jsn`, `slpius.jsn` | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/slpi.mbn` |
| PIL `venus` | `/vendor/firmware_mnt/image/venus.mdt` | `8,220` | `0x7f454c46` | `12` `.b*` | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/venus.mbn` |
| PIL `ipa_fws` | `/vendor/firmware/ipa_fws.mdt` | `7,020` | `0x7f454c46` | `5` `.b*` (SKU disabled) | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/ipa_fws.mbn` |
| GPU `a650_zap` | `/vendor/firmware/a650_zap.mdt` | `6,860` | `0x7f454c46` | `3` `.b*` | `/lib/firmware/qcom/sm8250/lenovo/tb371fc/a650_zap.mbn` |
| GPU SQE/GMU | `/vendor/firmware/a650_{sqe.fw,gmu.bin}` | `31,632` / `41,548` | `0x00000000` | flat | `/lib/firmware/qcom/a650_{sqe.fw,gmu.bin}` |
| Wi-Fi QCA6390 | `/vendor/firmware_mnt/image/qca6390/{amss20,m3,regdb}.bin` | `4,384,928` / `266,684` / `19,348` | ELF / `0xa7ec0400` | + `bdwlan.elf` (`57,976` B) & `28` `bdwlan.e*` | `/lib/firmware/ath11k/QCA6390/hw2.0/{amss,m3,regdb,board-2}.bin` |
| BT QCA6390 | `/vendor/bt_firmware/image/htbtfw{20,10}.tlv` | `205,772` / `129,964` | `0x01c82303` / `0x01a8fb01` | NV files excluded | `/lib/firmware/qca/htbtfw{20,10}.tlv` |
| Audio / Touch | `tfa98xx_{QS,YC}.cnt`, `novatek_ts_tm_fw_6.bin` | `26,245` / `245,760` | `0x504d335f` / `0x00020000` | GPIO 71 HIGH = QS | `/lib/firmware/tfa98xx_{QS,YC}.cnt`, `/lib/firmware/lenovo/tb371fc/novatek_ts_tm_fw_6.bin` |

---

## 4. Audio Topology (`PRI_TDM_RX_0` + WCD938x SoundWire Capture/Headset)

Grounded in read-only inspection of stock `/vendor/etc/mixer_paths_qrd.xml`, `/vendor/etc/audio_platform_info_qrd.xml`, and `/sys/bus/soundwire/devices`:

- **Quad Speaker Playback (`PRI_TDM_RX_0`, `&q6afedai/dai@18` = port `24`):** 4ch `S32_LE` 48 kHz (24-bit width) driving quad TFA9894 on `&i2c15` in verified Round 7/8 slot order (`0x34` Primary Left -> `0x37` Primary Right -> `0x36` Secondary Left -> `0x35` Secondary Right), wired to draft `/sound` (`qcom,sm8250-sndcard`, `status = "disabled"` until ADSP + UCM2 bring-up).
- **Internal Dual Analog Microphones (`TX_CDC_DMA_TX_3`, `&q6afedai/dai@78` = port `120`):** WCD938x SoundWire codec (`wcd938x-slave.d01170223` on `tx_swr_ctrl/swr2`), `Two` channels `SWR_MIC` (`DEC0 -> ADC0 -> ADC1_MIXER`, `DEC1 -> ADC3 -> ADC4_MIXER -> INP5`, `ADC_HIFI`, `ADC1/ADC4 Volume = 6`).
- **USB-C Analog Headset (`RX_CDC_DMA_RX_0`):** WCD938x (`wcd938x-slave.d01170224` on `rx_swr_ctrl/swr1`) routed through FSA4480 (`8-0042` on `&i2c19`).
- **Add-Only UCM2 Capture/Headset Companion:** [`mainline-port/ucm2/Lenovo/TB371FC/HiFi-capture-wcd938x-draft.conf`](../../../mainline-port/ucm2/Lenovo/TB371FC/HiFi-capture-wcd938x-draft.conf) (SHA-256 `f8ee957693ae822810e92fafafeb76d01684b8333e21f89aee5f451d1fb18a90`).

---

## 5. Thermal Zones (98 Stock Zones), 7 PMIC ADC5 Thermistors & `s2idle`/PDC Wakeup Audit

- **Wired in Round 15 DTS (7 PMIC ADC5 thermistors + `adc_tm` + `thermal-zones`):**
  - `pm8150` (`0x4c` `xo_therm` `42/46/56 C`, `0x4d` `skin_therm` `62/65/72 C`, `0x4e` `pa_therm1` `44/48/56 C`)
  - `pm8150b` (`0x4f` `conn_therm` `125 C`; charger ADC also monitors `0x09 chg_temp` stepped `36/40/42/44/46/50/55 C`, `0x0e smb1390_therm`, `0x4e smb1355_therm`)
  - `pm8150l` (`0x4d` `camera_flash_therm` `125 C`, `0x4e` `skin_msm_therm` `46/60 C`, `0x4f` `pa_therm2` `42/46/56 C`)
- **Cooling Devices & PMIC Die Zones:** `pm8150_tz`, `pm8150b_tz`, `pm8150l_tz` (`95/115/145 C`), `thermal-cpufreq-{0,4,7}`, `thermal-devfreq-0`, `battery`, `panel0-backlight`, `cdsp`, `hvx`, `npu`.
- **Sleep & Wakeup Sources:** `/sys/power/state = freeze mem`, `/sys/power/mem_sleep = s2idle [deep]`; PDC wakeup IRQs `6` (`adsp`), `9` (`slpi`), `11` (`eud_irq`), `12/13/16` (`usb2`), `14/15/17` (`usb1`); PMIC wakeups `pon_kpdpwr`, `pon_resin`, `volume_up` (PM8150 GPIO 6), `pm8xxx_rtc_alarm`, `qcom,temp-alarm` (x3), `bcl-lvl0..2`.

---

## 6. Explicit Non-Claims (Anti-Overclaim Guard)

- Physical TB371FC was **not** flashed, modified, or booted (`device_flashed_or_modified = false`, `booted_on_physical_tb371fc = false`).
- Wi-Fi/BT, ADSP/CDSP/SLPI remoteproc, audio playback/capture, and `s2idle` suspend have **not** yet been runtime-tested on mainline Linux (`wifi_or_bt_runtime_tested_on_mainline = false`, `adsp_cdsp_slpi_booted_on_mainline = false`, `audio_capture_or_playback_tested_on_mainline = false`, `s2idle_suspend_tested_on_mainline = false`).
- Zero calibration/MAC/NV/persist files (`wlan_mac.bin`, `bt_nv.bin`, `htnv*.bin`, `/persist/*`) and zero proprietary firmware blobs were read or committed (`calibration_mac_or_nv_files_read_or_committed = false`, `proprietary_firmware_blobs_committed = false`).
