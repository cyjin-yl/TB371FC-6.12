# TB371FC Round 10 — Reproducible Linux 6.12 Firmware Staging Pipeline, Audio/Touch/Companion Readiness & Build/Boot-v2 Audit

**Date**: 2026-12-08  
**Provenance**: Strictly add-only on `cyjin-yl/TB371FC-6.12` (PR #62–#69 anchors untouched); read-only inspection on physical Lenovo TB371FC; zero proprietary firmware binaries, serials, MACs, tokens, or PII committed.

> **Non-claim**: No kernel image has been flashed onto the physical device (`boot_a`, `dtbo_a`, `vbmeta_a` untouched). All firmware blobs remain outside git; CI validates the pipeline using synthetic ELF32/ELF64 fixtures plus real `cpp`+`dtc` compilation.

---

## 1. Reproducible Linux 6.12 Firmware Staging Pipeline (`mainline-port/scripts/stage-tb371fc-firmware.py`)

`mainline-port/scripts/stage-tb371fc-firmware.py` transforms local read-only dumps of stock `/vendor/firmware_mnt/image`, `/vendor/firmware`, and `/vendor/bt_firmware/image` into the exact Linux 6.12 `/lib/firmware` tree with SHA-256 manifest verification (`--dry-run`, `--verify-only`, `--speaker-variant {QS,YC}`, `--panel-variant {tianma,boe}`) and a hard privacy guard that refuses to copy `wlan_mac.bin`, `bt_nv.bin`, or `persist/*`.

### Pure-Python ELF32/ELF64 `pil-squasher` Verification Against Real Stock Images

Verified in-memory against read-only stock images from physical TB371FC (temporary data discarded immediately; zero blobs stored in git):

| Firmware | ELF Format | Program Headers | Non-Zero / Zero `p_filesz` Segments | Squashed Bytes | Verification Result |
| --- | --- | --- | --- | --- | --- |
| `a650_zap` | ELF32 | 3 | 3 / 0 | 13,964 | **100% byte-for-byte SHA-256 match** (`9fa3242134d6070c4facba48bb5c5ef2206d92995035aec7daff01198e853299`) vs stock `/vendor/firmware/a650_zap.elf` |
| `ipa_fws` | ELF32 | 5 | 5 / 0 | 37,552 | **100% byte-for-byte SHA-256 match** (`9a6c81a9a8c57893b0cdcebbfee31b8d0fa8fe6dcd0168e9b0de00d27966c024`) vs stock `/vendor/firmware/ipa_fws.elf` |
| `adsp` | ELF32 (`0xa4`) | 20 | 19 / `b19` | 15,532,204 | 0 segment-size mismatches across all 19 segments |
| `cdsp` | ELF32 (`0xa4`) | 13 | 10 / `b07,b10,b12` | 6,088,468 | 0 segment-size mismatches across all 10 segments |
| `slpi` | ELF32 (`0xa4`) | 22 | 21 / `b21` | 7,300,196 | 0 segment-size mismatches across all 21 segments |
| `venus` | ELF32 (`0x5e`) | 20 | 12 / `b11..b18` | 1,978,244 | 0 segment-size mismatches across all 12 segments |

Critical implementation detail caught during verification: Qualcomm `.mdt` files pack `b00` (ELF header + phdrs) and `b01` (hash segment) back-to-back with no padding, whereas the squashed `.elf`/`.mbn` starts from a zero-filled buffer and places each non-zero segment at `p_offset`.

---

## 2. Audio (Quad TFA9894), Touch/Stylus (SPI14 NT36532) & Companion (CTN730/SMB1396) Readiness

Reviewable patch: `mainline-port/patches/round10/0001-arm64-dts-tb371fc-round10-audio-touch-companion-readiness.patch` (verified via `git apply --check` and real `cpp -nostdinc` + `dtc` compilation with 0 errors and 0 warnings):

- **Quad TFA9894 (`CONFIG_SND_SOC_TFA98XX=m`)**:
  - Downstream `tfa98xx.c` defaults to a single filename `tfa98xx.cnt` (`module_param(fw_name)`), bridged by `stage-tb371fc-firmware.py --speaker-variant QS|YC` copying `tfa98xx_QS.cnt` (TLMM GPIO 71 HIGH, fitted on this unit) or `tfa98xx_YC.cnt` (GPIO 71 LOW) to `tfa98xx.cnt`.
  - Aligns all four `&i2c15` amps with stock `PRI_TDM_RX_0` (4ch `S32_LE`, 48 kHz, `6.144 MHz` BCLK, TLMM `gpio138..141`) and exact slots: `0x34` = Primary Left (slot 0, GPIO 115, `speaker-id-gpios = <&tlmm 71>`), `0x37` = Primary Right (slot 1, GPIO 116), `0x36` = Secondary Left (slot 2, GPIO 118), `0x35` = Secondary Right (slot 3, GPIO 117).
- **SPI14 NT36532 Touch + AP500U Stylus (`CONFIG_TOUCHSCREEN_NT36523_SPI=m`)**:
  - Audited `0002-input-touchscreen-add-nt36523-spi-pen.patch` + backports `0013`/`0018`/`0019`/`0020`/`0021`: already implements `9.6 MHz`, `POINT_DATA_LEN = 108`, `PEN_DATA_LEN = 14` at byte offset 66, `novatek,super-resolution = <10>` (`18400x29440`), `IRQ_TYPE_EDGE_RISING` (GPIO 68), reset GPIO 56, and host command `0x7B` pen suppression.
  - Round 10 DTS patch pins `firmware-name = "lenovo/tb371fc/novatek_ts_tm_fw_6.bin"` (since stock DT omits `panel-id-gpios`), declares portrait physical dimensions `touchscreen-x-mm = <171>` / `touchscreen-y-mm = <274>` required by `0018`, and links `lenovo,pen-charger = <&ctn730_pen_charger>`.
- **CTN730 (`&i2c1 @ 0x28`) & SMB1396 (`&i2c16 @ 0x34`)**:
  - Adds `400 kHz` bus rate on `&i2c1` and stock SMB1396 `qcom,periph-map = <0x06 0x26 0x27>`, `qcom,parallel-input-mode = <1>`, `qcom,parallel-output-mode = <2>` (all unverified nodes kept `status = "disabled"`).

---

## 3. Linux 6.12 Cross-Compile Readiness & Safe Android `boot.img` v2 Checklist

### Audited Build Hosts
- **`doesworkstation`** (`x86_64`, 31 GiB RAM / 17 GiB avail, 7.6 TiB free): **ready now** (`aarch64-linux-gnu-gcc`, `clang`, `ld.lld`, `llvm-objcopy`, `make`, `bc`, `flex`, `bison`, `openssl`, `perl`, `python3`, `mkbootimg`, `gzip`, kernel `scripts/dtc/dtc`).
- **`doescontainer`** (`x86_64`, 32 vCPU, 24 GiB RAM / 14 GiB avail, 27 GiB free): has `make` + `openssl`; needs `apt-get install -y gcc-aarch64-linux-gnu clang lld device-tree-compiler bc flex bison libssl-dev libelf-dev`.

### Stock Android `boot_a` Header v2 Parameters (Read-Only Verified)
- Active slot: **`_a`** (`boot_a` -> `sde11`, `dtbo_a` -> `sde17`, `vbmeta_a` -> `sde16`), inactive slot: **`_b`** (`boot_b` -> `sde34`, `96 MiB` = `100,663,296` B each).
- `mkbootimg` parameters matching stock `boot_a`:
  ```bash
  mkbootimg \
    --header_version 2 \
    --pagesize 4096 \
    --base 0x00000000 \
    --kernel_offset 0x00008000 \
    --ramdisk_offset 0x01000000 \
    --tags_offset 0x00000100 \
    --dtb_offset 0x01f00000 \
    --kernel Image.gz \
    --ramdisk initramfs.cpio.gz \
    --dtb sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dtb \
    --cmdline "fw_devlink=permissive clk_ignore_unused pd_ignore_unused" \
    -o tb371fc-linux612-candidate.boot.img
  ```
- **Safe boot rule**: Validate first in **Round 11** via cross-compiled Linux 6.12 `Image.gz` + Round 8 DTB on `qemu-system-aarch64 -M tb371fc`, then on physical hardware **ONLY** via volatile `fastboot boot tb371fc-linux612-candidate.boot.img` (never flashing `boot_a`, `dtbo_a`, or `vbmeta_a`).
