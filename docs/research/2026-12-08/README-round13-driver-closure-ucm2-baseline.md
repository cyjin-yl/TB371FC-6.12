# Round 13 — Linux 6.12 Driver Closure, Real Upstream ARM64 Build Proof, ALSA UCM2 Draft & Read-Only Stock A-Slot Baseline

**Date:** 2026-12-08  
**Target:** Lenovo TB371FC (`SM8250 / kona`, Linux `6.12.114` `arm64`)  
**Provenance:** Strictly read-only inspection of stock Android `/vendor` camera metadata, audio mixer XML, and A-slot partitions plus real Linux `6.12.114` ARM64 cross-compilation on ephemeral `tmpfs` (removed after receipt capture). Zero tablet writes, zero flashing, zero proprietary blobs, and zero PII/serials/MACs committed.

---

## 1. Driver Closure Summary

### 1.1 NT36523 Active Stylus Battery (`power_supply`)
- **Patch:** [`mainline-port/patches/round13/0001-input-nt36523-stylus-battery-power-supply.patch`](../../../mainline-port/patches/round13/0001-input-nt36523-stylus-battery-power-supply.patch)
- Exposes `point_data[78]` (`pen_battery`, `0..100%`) from the verified 14-byte AP500U active stylus packet via `devm_power_supply_register` (`nt36523-stylus-battery`, `POWER_SUPPLY_TYPE_BATTERY`, `POWER_SUPPLY_SCOPE_DEVICE`).
- Values `> 100` (including `0xff`) are ignored; before the first valid stylus report, `CAPACITY` returns `-ENODATA`, `STATUS` is `UNKNOWN`, and `ONLINE` is `0`. While actively reporting over the front digitizer, `STATUS` reports `DISCHARGING` (docked rear wireless charging is reported separately by `ctn730-stylus-charger`).
- Places `#include <linux/power_supply.h>` inside `nt36xxx.h` (fixing incomplete-type errors in `nt36xxx_fw_update.c` discovered during real ARM64 Kbuild) and avoids header adjacency conflicts with `0018-input-nt36523-use-declared-physical-dimensions.patch`. Applies cleanly on **both** the standalone stack (`0002` + Round 12 `0001`) and the full backport stack (`0002` + `0013` + `0018..0021` + Round 12 `0001`).

### 1.2 NXP CTN730 WLC-HCI State Machine & `power_supply` (Read-Safe Only)
- **Patch:** [`mainline-port/patches/round13/0002-misc-ctn730-wlc-power-supply-state-machine.patch`](../../../mainline-port/patches/round13/0002-misc-ctn730-wlc-power-supply-state-machine.patch)
- Completes the read-safe WLC-HCI state machine atop Round 12 `ctn730-wlc.c` (`SE1 &i2c1 @ 0x28`, `ven` GPIO 160, `rst` GPIO 84, `irq` GPIO 111):
  - `EVT 0x91 {0x01}` overtemp stops charging (`POWER_SUPPLY_HEALTH_OVERHEAT`, `POWER_SUPPLY_STATUS_NOT_CHARGING`); `{0x00}` clears to `GOOD`.
  - `EVT 0x92` tracks dock/undock (`PRESENT`, `ONLINE`, `CHARGING`/`FULL`/`DISCHARGING`) and enforces the stock `> 300 ms` stuck-state (`{0x04}`) watchdog triggering a `2000 ms` `ven_gpio` hard reset.
  - `EVT 0x95` reports `0..100%` capacity and maps `0xFF` to `-ENODATA`.
  - Declares explicit forward prototypes for exported `ctn730_wlc_register_notifier` / `ctn730_wlc_unregister_notifier` (caught by `-Werror=missing-prototypes` during real ARM64 Kbuild).
  - Strictly read-safe: **zero** flash-write opcodes and **zero** `cn_test` exposure.

### 1.3 Camera Subsystem Closure (`gt9772.c`, `hi1339.c`, `s5k4h7.c` 6.12 Compat)
- **Giantec GT9772 10-bit VCM driver:** [`mainline-port/drivers/media/i2c/gt9772.c`](../../../mainline-port/drivers/media/i2c/gt9772.c) (`giantec,gt9772`, 7-bit I2C `0x0c` / 400 kHz, 10-bit DAC `0..1023` at reg `0x03`, paired with rear main `samsung,s5k4h7 @ 0x10`). Grounded in read-only stock `gt9772_ofilm_s5k4h7` metadata with exact 6-step `initSettings`:
  1. `0xed = 0xab` (unlock, `1000 us`)
  2. `0x06 = 0x88` (AAC mode)
  3. `0x07 = 0x01` (prescaler)
  4. `0x08 = 0x28` (timing, `300 us`)
  5. `0x03 = 0x01`, `0x04 = 0x5e` (initial DAC position `0x015e = 350`)
  *(Note: rear aux `dw9718p_qtech_gc08a3` also uses 7-bit I2C `0x0c`, 400 kHz, 10-bit DAC and aligns with the mainline `dw9714`/`dw9719` actuator family.)*
- **SK Hynix HI-1339 13 MP Front Sensor Probe/Identity Skeleton:** [`mainline-port/drivers/media/i2c/hi1339.c`](../../../mainline-port/drivers/media/i2c/hi1339.c) (`hynix,hi1339`, 7-bit I2C `0x20`, EEPROM `0x51`, chip ID `0x1339` at `0x0716`, `4208 x 3120` 10-bit RAW, 4 MIPI lanes, `24 MHz` XCLK). Clean-room probe/identity skeleton only: `set_stream(1)` intentionally returns `-EOPNOTSUPP` pending clean-room mode register tables (no vendor init blobs copied).
- **Linux 6.12.114 Kbuild Wiring Patch:** [`mainline-port/patches/round13/0003-media-i2c-wire-gt9772-vcm-and-hi1339-skeleton.patch`](../../../mainline-port/patches/round13/0003-media-i2c-wire-gt9772-vcm-and-hi1339-skeleton.patch) generated directly against upstream Linux `6.12.114` `drivers/media/i2c/{Kconfig,Makefile}`.
- **Real Linux 6.12 Backport Bug Caught & Fixed (`s5k4h7.c`):** During real ARM64 Linux `6.12.114` compilation, existing [`mainline-port/drivers/media/i2c/s5k4h7.c`](../../../mainline-port/drivers/media/i2c/s5k4h7.c) line 639 failed with implicit declaration of Linux 6.13+ `devm_v4l2_sensor_clk_get`. Fixed strictly add-only via [`mainline-port/patches/round13/0004-media-i2c-s5k4h7-linux-6.12-clk-get-compat.patch`](../../../mainline-port/patches/round13/0004-media-i2c-s5k4h7-linux-6.12-clk-get-compat.patch) (`devm_clk_get(sensor->dev, NULL)`).

---

## 2. Real Linux `6.12.114` ARM64 Cross-Compile Receipts

Compiled against real upstream Linux `6.12.114` (`ARCH=arm64`, `aarch64-linux-gnu-gcc (GCC) 16.2.1 20260819`) on ephemeral `tmpfs` (deleted immediately after receipt capture):

### 2.1 Real Upstream Round 12 Peripherals DTB (`0` warnings)
- **DTB:** `sm8250-lenovo-tb371fc-round12-peripherals-6.12.dtb`
- **Size:** `131,021` bytes | **Nodes:** `1,082` | **FDT version:** `17` | **Warnings:** `0`
- **SHA-256:** `af35bebe6a53a2a60a68726cdf7881ad4418b47edee2a457272e1c77668923a0`
- Verified upstream node resolution for `s5k4h7@10`, `gc08a3@31`, `hi1339@20`, `eeprom@51`, `hall@18`, `pen-charger@28`, `pmic@34`, `/fingerprint`, and `/battery`.

### 2.2 Five Real ARM64 `.ko` Modules (`vermagic: 6.12.114-tb371fc-round13 SMP preempt mod_unload aarch64`, `-Werror` clean)

| Module | Bytes | OF / Bus Alias | SHA-256 |
| --- | ---: | --- | --- |
| `ctn730-wlc.ko` | `17,128` | `of:N*T*Cnxp,ctn730` | `3a57fe53e647a6eb9265d67206427229f3bc898b08e81b8f90102202a2b366c0` |
| `gt9772.ko` | `12,624` | `of:N*T*Cgiantec,gt9772` | `bfa167ff39f895e73853d44e3796c5d35d98504cefacef3422573747c1f5813f` |
| `hi1339.ko` | `14,528` | `of:N*T*Chynix,hi1339` | `71526beea0c66431f91179bf4692461dceaa1983b70c38e4575bffd97f6e42f4` |
| `s5k4h7.ko` | `22,176` | `of:N*T*Csamsung,s5k4h7` | `5c9f9b30014f2237edf3d339767ebb939b07114950a6f2aee9d8923b8c0f3964` |
| `nt36523_ts.ko` | `77,912` | `of:N*T*Cnovatek,NVT-ts-spi` | `9cb30bf137474d295caee478f0725586993282ce9d5cbc240fb62afd093d7b39` |

*(No `.ko` or `.dtb` binaries are committed to git; source files and patches are verified in CI.)*

---

## 3. ALSA UCM2 Quad-TFA9894 Draft

- **Files:** [`mainline-port/ucm2/Lenovo/TB371FC/TB371FC.conf`](../../../mainline-port/ucm2/Lenovo/TB371FC/TB371FC.conf) and [`mainline-port/ucm2/Lenovo/TB371FC/HiFi.conf`](../../../mainline-port/ucm2/Lenovo/TB371FC/HiFi.conf)
- Derived directly from stock `/vendor/etc/mixer_paths_qrd.xml` (`PRI_TDM_RX_0`, `Four` channels, `S32_LE`, `48000 Hz`, `PRI_TDM_RX_0 Audio Mixer MultiMedia1 = 1`) and Round 7 physical hardware verification:
  - Slot 0: `0x34` (Primary Left, reset GPIO 115)
  - Slot 1: `0x37` (Primary Right, reset GPIO 116 — hardware `0x35/0x37` swap)
  - Slot 2: `0x36` (Secondary Left, reset GPIO 118)
  - Slot 3: `0x35` (Secondary Right, reset GPIO 117)
  - Speaker-ID TLMM GPIO 71: `HIGH -> tfa98xx_QS.cnt`, `LOW -> tfa98xx_YC.cnt`.
- Complements Round 9/10/11 readiness for QCA6390 Wi-Fi/BT (`amss.bin` / `htbtfw20.tlv` staging) and Tianma NT36532 144 Hz display (`0xb3 = 0x00` selector).

---

## 4. Read-Only Stock A-Slot Partition SHA-256 Baseline

- **Manifest:** [`docs/research/2026-12-08/tb371fc-stock-a-slot-sha256-baseline.json`](./tb371fc-stock-a-slot-sha256-baseline.json)
- Captures unmodified stock A-slot sizes and SHA-256 digests (`blockdev --getsize64` + `sha256sum`, strictly read-only) for rollback integrity checks via `mainline-port/scripts/pack-tb371fc-boot-v2.py verify-stock-sha256`:

| Partition | Bytes | Size | SHA-256 |
| --- | ---: | ---: | --- |
| `boot_a` | `100,663,296` | `96 MiB` | `78ba0f4f75bec85a80155a9e9ea8fa19546bbd88598a7923a16b069404899a9a` |
| `dtbo_a` | `25,165,824` | `24 MiB` | `d82c51b5b85c8a9c7d8a163d4fc24e61f7abbd93f5728a7235dcfb809e3b8b17` |
| `vbmeta_a` | `65,536` | `64 KiB` | `58f6a16ac40bed13555f9b8b0e67319b9921b9b9759d6dba5275053bbac53c05` |
| `vbmeta_system_a` | `65,536` | `64 KiB` | `848f04a7cf01cbfc68640ece4895e1aa00c6ba5cbf385c81b395f51da0829fef` |

---

## 5. Explicit Non-Claims (Anti-Overclaim Guard)

- Physical TB371FC was **not** flashed, modified, or booted with Linux 6.12 (`device_flashed_or_modified = false`, `booted_on_physical_tb371fc = false`).
- CTN730 flash writes and `cn_test` are **not** implemented or invoked (`ctn730_flash_write_enabled = false`, `ctn730_cn_test_invoked = false`).
- `hi1339.c` is a clean-room probe/identity skeleton only (`hi1339_streaming_implemented = false`); camera streaming has **not** been tested on hardware (`camera_streaming_verified_on_hardware = false`).
- ALSA UCM2 configs are syntax-checked drafts not yet runtime-tested on mainline TB371FC (`ucm2_runtime_verified_on_mainline_tb371fc = false`).
- Zero proprietary firmware blobs, kernel binaries, serial numbers, MAC addresses, or host paths are committed.
