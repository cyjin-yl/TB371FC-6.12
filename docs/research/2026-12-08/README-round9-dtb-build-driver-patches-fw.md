# TB371FC Round 9 — Real DTB Compilation, Mainline 6.12 Driver Fixup Patches & Stock Boot Firmware Inventory

**Date**: 2026-12-08  
**Provenance**: Strictly add-only on `cyjin-yl/TB371FC-6.12` (anchors PR #62–#68 preserved untouched); strictly read-only inspection on physical Lenovo TB371FC (`4.19.157-perf+`); zero vendor binaries, firmware blobs, serials, MACs, tokens, or PII committed.

> **Non-claim**: This round verifies real `cpp -nostdinc` + `dtc` compilation of the Round 8 fixup DTS, `git apply --check` + host C compilation/testing of two reviewable driver fixup patches, and a read-only inventory of stock firmware files required for Linux 6.12 boot. Physical 144 Hz scanout, live USB3/DP Alt-Mode switching, and Wi-Fi/BT boot qualification remain pending temporary `fastboot boot` testing.

---

## 1. Real `cpp -nostdinc` + `dtc` Compilation & FDT Audit of Round 8 Fixup DTS

Both `mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts` and `mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts` are preprocessed with `cpp -E -nostdinc -undef -D__DTS__ -x assembler-with-cpp` and compiled with `dtc -I dts -O dtb` (**0 errors, 0 warnings**) against a faithful Linux 6.12 SM8250 + PM8150x include tree.

The compiled binary `.dtb` files are parsed directly by our FDT v17 reader in `round9_dtb_and_patches_validators.py` and verified programmatically:

| Fixup Area | Compiled Base `.dtb` | Compiled Round 8 Fixup `.dtb` |
| --- | --- | --- |
| **Tianma NT36532 Panel** (`/soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0`) | `lenovo,tb371fc-boe-nt36532` | `lenovo,tb371fc-tianma-nt36532`, `novatek,nt36523`; `backlight` phandle -> `&backlight_a` (`&i2c5/@11`, GPIOs 54/77/78) + secondary `&i2c11/@11`; `pinctrl-0` -> `sde_te_active` (GPIO 66) + `sde_bl_active` (GPIOs 33/54/77/78) |
| **Quad TFA9894 0x35/0x37 Swap** (`&i2c15`) | `0x35 = Primary Right`, `0x37 = Secondary Right` | `0x35 = Secondary Right` (GPIO 117), `0x37 = Primary Right` (GPIO 116), `pri-tdm-active-state` (`gpio138..141`), `speaker-id-default-state` (`gpio71`, `input-enable`) |
| **PS5169 vs Orphaned NB7** (`&i2c9 @ 0x28`) | `&i2c15/typec-mux@1c` present | `&i2c15/typec-mux@1c` deleted; `&i2c9` `status="okay"` 400 kHz -> `typec-retimer@28` (`lenovo,tb371fc-ps5169`, `parade,ps5169`, `parade,fine-tune-lfps-swing`); bidirectional phandle links verified with `pm8150b_typec_mux_in` and `usb_1_qmpphy_out` |
| **Camera Regulator Floors** | `vreg_l13a_3p0` 3.008 V, `vreg_l7c_2p9` 2.856 V, `vreg_l2c_1p2` 1.200 V | `vreg_l13a_3p0` 2.800–3.008 V, `vreg_l7c_2p9` 2.800–3.104 V, `vreg_l2c_1p2` 1.100–1.304 V |
| **SPI14 NT36532 Touch** | no `interrupts` property | `interrupt-parent = <&tlmm>`, `interrupts = <68 1>` (`IRQ_TYPE_EDGE_RISING`), `9.6 MHz`, staged `disabled` |
| **Live-Bound Companions** | absent | Staged `disabled`: CTN730 (`&i2c1 @ 0x28`, IRQ `111/4`, en 160, rst 84, `wakeup-source`), SMB1396 (`&i2c16 @ 0x34`, PM8150B GPIO 6 IRQ `6/8`, min-ilim `750000`), RTC6226 (`&i2c15 @ 0x64`, IRQ `51/2`, `vreg_bob`/`vreg_s4a_1p8`) |

---

## 2. Mainline 6.12 Driver Fixup Patches (`mainline-port/patches/round9/`)

Both patches apply cleanly via `git apply --check` from repository root and are verified via real `cc -std=c11 -Wall -Wextra -Werror` host C tests on patched temporary copies:

1. **`mainline-port/patches/round9/0001-usb-typec-ps5169-tb371fc-lfps-and-soft-reset.patch`** (target: `mainline-port/drivers/usb/typec/mux/ps5169.c`, upstream `drivers/usb/typec/mux/ps5169.c`):
   - Moves `parade,fine-tune-lfps-swing` parsing outside `if (!ps5169->firmware_handoff)` so `lenovo,tb371fc-ps5169` writes `0x8d=0x01` and `0x90=0x01` on USB3 attach (`USB`, `USB_FLIP`, `USB_AND_DP`, `USB_AND_DP_FLIP`) and clears both to `0x00` on detach, matching stock `ps5169_*_seq`.
   - Adds opt-in DT property `parade,soft-reset` issuing the stock `ps5169_default_seq` I2C soft-reset (`0x9d=0x80`, 10 ms wait, `0x9d=0x00`) only after chip ID `0x6987` is verified.
   - Passes both existing `scripts/research/usb/ps5169_host_test.c` (zero regressions) and the Round 9 `ps5169_probe()` host C test.
2. **`mainline-port/patches/round9/0002-drm-panel-nt36523-tianma-144hz-b3-selector.patch`** (target: `mainline-port/backports/linux-6.12/panel-novatek-nt36523.c`, upstream `drivers/gpu/drm/panel/panel-novatek-nt36523.c`):
   - Adds explicit `tb371fc_tianma_modes[]` with verified 120 / 144 / 60 / 30 Hz timings (`2944x1840@144`, `htotal=3490`, `vtotal=2050`, `vfp=26`, `clock=1030248 kHz`).
   - Adds `tb371fc_tianma_b3_for_vrefresh()` and `tb371fc_tianma_select_refresh_multi()` emitting dual-DSI LP DCS long writes `0xff=0x10`, `0xfb=0x01`, `0xb3=0x00` (144 Hz) vs `0xb3=0x40` (30/60/120 Hz) for Tianma only (leaving BOE untouched).
   - Accepts optional DT property `lenovo,initial-refresh-hz` (30/60/120/144), defaulting to preferred 120 Hz.
   - Stacks with zero conflicts alongside `mainline-port/backports/linux-6.12/0022-drm-panel-tb371fc-tianma-off-sequence.patch` and passes Round 9 host C verification across all 4 refresh rates + BOE negative control.

---

## 3. Complete Stock Firmware Dependency Inventory for Linux 6.12 Boot

Read-only inventory of `/vendor/firmware_mnt/image/`, `/vendor/bt_firmware/image/`, `/vendor/firmware/`, `/sys/bus/msm_subsys/devices/subsys*`, `/sys/bus/pci/devices/`, and `/sys/firmware/devicetree/base/soc/qcom,cnss-qca6390@b0000000`:

- **Board variant**: Wi-Fi-only tablet (11 live `msm_subsys` remoteprocs `subsys0..subsys10`: `ipa_fws`, `ipa_uc`, `adsp`, `cdsp`, `venus`, `spss`, `cvpss`, `slpi`, `a650_zap`, `wlan`, `npu`; zero cellular `modem`/`mpss`).
- **QCA6390 Hastings Wi-Fi + BT hardware**: PCIe RC0 (`0000:00:00.0` `17cb:010b`, `1c00000.qcom,pcie`, `wlan-rc-num=0`) -> endpoint `0000:01:00.0` (`17cb:1101`, subsys `17cb:0108`), stock module `qca_cld3_qca6390.ko` (`5.2.022.11O`), BT SoC `hastings` (`&uart6`), CNSS DT GPIOs `wlan-en=20`, `bt-en=21`, `sw-ctrl=124`, rails `0.95 / 1.35 / 1.8 / 1.9 V`.

| Subsystem | Stock Partition Source (Read-Only Inventory) | Mainline Linux 6.12 `/lib/firmware/` Target | Packaging Transform |
| --- | --- | --- | --- |
| **ADSP** | `/vendor/firmware_mnt/image/adsp.{mdt,b00..b18}`, `adspr.jsn`, `adspua.jsn` | `qcom/sm8250/lenovo/tb371fc/adsp.mbn`, `adspr.jsn`, `adspua.jsn` | `pil-squasher` MDT+segments -> `.mbn` + JSON for `pd-mapper` |
| **CDSP** | `/vendor/firmware_mnt/image/cdsp.{mdt,b00..b06,b08,b09,b11}`, `cdspr.jsn` | `qcom/sm8250/lenovo/tb371fc/cdsp.mbn`, `cdspr.jsn` | `pil-squasher` MDT+segments -> `.mbn` + JSON |
| **SLPI** | `/vendor/firmware_mnt/image/slpi.{mdt,b00..b20}`, `slpir.jsn`, `slpius.jsn` | `qcom/sm8250/lenovo/tb371fc/slpi.mbn`, `slpir.jsn`, `slpius.jsn` | `pil-squasher` MDT+segments -> `.mbn` + JSON |
| **Adreno A650** | `/vendor/firmware/a650_zap.elf` (13,964 B), `a650_sqe.fw` (31,632 B), `a650_gmu.bin` (41,548 B) | `qcom/sm8250/lenovo/tb371fc/a650_zap.mbn`, `qcom/a650_sqe.fw`, `qcom/a650_gmu.bin` | Copy `a650_zap.elf` -> `.mbn`; direct copy SQE/GMU |
| **Venus 5.4** | `/vendor/firmware_mnt/image/venus.{mdt,b00..b10,b19}` | `qcom/venus-5.4/venus.mbn` | `pil-squasher` MDT+segments -> `.mbn` |
| **IPA v4.5** | `/vendor/firmware/ipa_fws.elf` (37,552 B), `ipa_uc.elf` (47,860 B) | `qcom/sm8250/ipa_fws.mbn` | Copy `ipa_fws.elf` -> `.mbn` |
| **QCA6390 Wi-Fi** | `/vendor/firmware_mnt/image/qca6390/amss20.bin` (4,384,928 B), `m3.bin` (266,684 B), `bdwlan.elf` + 27 `bdwlan.e*`, `regdb.bin`, `Data.msc` | `ath11k/QCA6390/hw2.0/{amss.bin,m3.bin,board-2.bin}` | Copy `amss20.bin`->`amss.bin`, `m3.bin`; pack `bdwlan.*` into `board-2.bin` |
| **QCA6390 BT** | `/vendor/bt_firmware/image/htbtfw20.tlv` (205,772 B), `htnv20.bin` (5,839 B) | `qca/htbtfw20.tlv`, `qca/htnv20.bin` | Direct copy |
| **NT36532 Touch+Pen** | `/vendor/firmware/novatek_ts_tm_fw_6.bin` (245,760 B, fitted Tianma), `novatek_ts_fw_boe_6.bin` (BOE) | `lenovo/tb371fc/novatek_ts_tm_fw_6.bin`, `novatek_ts_fw_boe_6.bin` | Direct copy |
| **Quad TFA9894 Amps** | `/vendor/firmware/tfa98xx_QS.cnt` (26,245 B, fitted GPIO 71=1), `tfa98xx_YC.cnt` (GPIO 71=0) | `tfa98xx_QS.cnt`, `tfa98xx_YC.cnt` | Direct copy |
| **Camera ICP** | `/vendor/firmware/CAMERA_ICP.elf` (3,866,456 B) | `qcom/sm8250/CAMERA_ICP.elf` | Optional direct copy for future ICP bring-up |
