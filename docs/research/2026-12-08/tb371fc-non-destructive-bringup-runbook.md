# Lenovo TB371FC (SM8250) Non-Destructive Linux 6.12 Physical Bring-Up & Recovery Runbook

> **STRICT PREFLIGHT DOCUMENT — ZERO FLASHING PERFORMED**  
> This runbook documents the turnkey, non-destructive (`fastboot boot` RAM-only) bring-up, headless debugging (`ramoops`/`pstore` + USB gadget CDC-ACM console), and instant rollback procedure for Lenovo Xiaoxin Pad Pro 12.7 (`TB371FC`, SM8250 / kona) once the device owner explicitly opts in to live hardware testing. Neither this repository nor its CI has flashed or booted Linux 6.12 on physical hardware (`device_flashed_or_modified = false`, `booted_on_physical_tb371fc = false`).

---

## 1. Hard Safety Rules

1. **RAM-Only Boot Only (`fastboot boot`)**: Always use `fastboot boot <image.img>`. **NEVER** run `fastboot flash`, `fastboot erase`, `fastboot format`, or `dd of=/dev/block/...` during bring-up.
2. **Untouched Stock A-Slot**: Because `fastboot boot` loads the kernel, initramfs, and DTB strictly into DRAM, the on-UFS stock partitions (`boot_a`, `dtbo_a`, `vbmeta_a`, `vbmeta_system_a`) remain bit-for-bit unmodified.
3. **Active Hardware Safety Bounds**:
   - **CTN730 wireless charger (`&i2c1 @ 0x28`)**: Read-safe telemetry only (`ctn730-wlc.ko`); firmware flash write commands and `cn_test` are deliberately omitted.
   - **PM8150L dual flash LED (`&pm8150l_flash`)**: Torch capped at `500 mA` (`led-max-microamp = <500000>`), flash capped at `1500 mA` (`1280 ms` timeout), verified by `tb371fc-bringup-preflight.py`.
   - **PM8150B USB-PD sink (`&pm8150b_typec`)**: Advertise only stock's 3 fixed PDOs (`5 V @ 3.0 A`, `9 V @ 3.0 A`, `12 V @ 2.25 A` — `27 W` max).
   - **SMB5 / SMB1396 charging**: Do not exceed stock `4.49 V` float / `4.45 V` JEITA / `6.0 A` FCC bounds.

---

## 2. Phase 0 — Stock A-Slot Backup & SHA-256 Baseline Checklist

Before entering `fastboot`, verify local read-only backups of the unmodified stock A-slot partitions against [`tb371fc-stock-a-slot-sha256-baseline.json`](./tb371fc-stock-a-slot-sha256-baseline.json):

| Partition | Expected Bytes | Expected SHA-256 |
| --- | ---: | --- |
| `boot_a` | `100,663,296` (96 MiB) | `78ba0f4f75bec85a80155a9e9ea8fa19546bbd88598a7923a16b069404899a9a` |
| `dtbo_a` | `25,165,824` (24 MiB) | `d82c51b5b85c8a9c7d8a163d4fc24e61f7abbd93f5728a7235dcfb809e3b8b17` |
| `vbmeta_a` | `65,536` (64 KiB) | `58f6a16ac40bed13555f9b8b0e67319b9921b9b9759d6dba5275053bbac53c05` |
| `vbmeta_system_a` | `65,536` (64 KiB) | `848f04a7cf01cbfc68640ece4895e1aa00c6ba5cbf385c81b395f51da0829fef` |

Run the automated read-only preflight check:

```bash
python3 mainline-port/scripts/tb371fc-bringup-preflight.py verify-backup-dir ./stock-backups/
```

---

## 3. Phase 1 — Pack & Preflight Candidate Android Boot v2 Image

Pack the ARM64 Linux `6.12.114` `Image.gz`, signed-module `initramfs.cpio.gz`, and compiled `sm8250-lenovo-tb371fc-round14-bringup-6.12.dtb` using exact stock v2 offsets (`pagesize=4096`, `header_version=2`, `header_size=1660`, `kernel_offset=0x00008000`, `ramdisk_offset=0x01000000`, `tags_offset=0x00000100`, `dtb_offset=0x01f00000`):

```bash
python3 mainline-port/scripts/pack-tb371fc-boot-v2.py pack \
  --kernel Image.gz \
  --ramdisk initramfs-bringup.cpio.gz \
  --dtb sm8250-lenovo-tb371fc-round14-bringup-6.12.dtb \
  --cmdline "console=ttyGS0,115200n8 pstore.backend=ramoops clk_ignore_unused pd_ignore_unused ignore_loglevel" \
  --output ./tb371fc-linux612-ramboot.img

python3 mainline-port/scripts/tb371fc-bringup-preflight.py verify-boot-v2 ./tb371fc-linux612-ramboot.img
```

`verify-boot-v2` asserts:
- Valid `ANDROID!` header v2, exact TB371FC load offsets, valid AOSP SHA-1 `boot_id`, total size `< 100,663,296` B (`boot_a` capacity).
- Embedded Round 14 DTB contains collision-free `/reserved-memory/ramoops@b0100000` (`4 MiB`, `no-map`), preserves stock `/reserved-memory/boot-log@b0000000` (`512 KiB`) and `memory@9c000000` (`35 MiB` `cont_splash`), enforces `pm8150l_flash` (`<= 500 mA` torch, `<= 1500 mA` flash), enforces 3 fixed USB-PD sink PDOs (`27 W` max), and carries `giantec,gt9772`.

---

## 4. Phase 2 — Headless Debug Channels (`ramoops`/`pstore` + USB Gadget CDC-ACM)

### 4.1 Persistent `ramoops` / `pstore` Ring (`0xb0100000..0xb04fffff`)
Stock TB371FC Android ships **without** `/sys/fs/pstore`, and XBL/ABL reserves `boot_log_region@0` at `0xb0000000..0xb007ffff` (`512 KiB`, `no-map`). Placing `ramoops` at `0xb0000000` (as on Xiaomi SM8250 tablets) would collide with TB371FC's XBL boot log.

Round 14 reserves `boot-log@b0000000` (`512 KiB`) and places `ramoops@b0100000` (`4 MiB`: `console-size = 2 MiB`, `record-size = 64 KiB`, `ftrace-size = 128 KiB`, `pmsg-size = 256 KiB`, `ecc-size = 16`, `no-map`) inside verified free Bank-0 System RAM (`0xb0080000..0xbbafefff`).

If an early boot hangs or panics before USB enumerates:
1. Perform a **warm reboot** (keep DRAM powered via PMIC reset or fastboot reboot; avoid full battery disconnect).
2. Boot a pstore-enabled recovery or second RAM-boot initramfs mounting `pstore`:
   ```sh
   mount -t pstore pstore /sys/fs/pstore
   ls -la /sys/fs/pstore/
   cat /sys/fs/pstore/console-ramoops-0
   cat /sys/fs/pstore/dmesg-ramoops-*
   ```

### 4.2 USB Gadget CDC-ACM Serial Console (`&usb_1 @ 0xa600000`)
- Enable `CONFIG_USB_DWC3=y`, `CONFIG_USB_DWC3_QCOM=y`, `CONFIG_USB_GADGET=y`, `CONFIG_USB_CONFIGFS=y`, `CONFIG_USB_CONFIGFS_ACM=y`, `CONFIG_USB_G_SERIAL=y` (or ConfigFS `acm.GS0` + `rndis.usb0` in initramfs).
- Attach from host Linux via `picocom -b 115200 /dev/ttyACM0` (or `tio /dev/ttyACM0`) once `usb_1` enumerates on the primary Type-C port (`ssusb@a600000`).

---

## 5. Phase 3 — Non-Destructive Execution & Staged Subsystem Bring-Up

Print and inspect the preflight-verified command plan first:

```bash
python3 mainline-port/scripts/tb371fc-bringup-preflight.py print-plan
```

1. Enter fastboot cleanly: `adb reboot bootloader`, confirm `fastboot getvar current-slot` returns `a`.
2. Execute RAM-only temporary boot:
   ```bash
   fastboot boot ./tb371fc-linux612-ramboot.img
   ```
3. **Staged bring-up sequence** (enable one subsystem per RAM-boot iteration):
   - **Stage 0 (Core + Console)**: `simple-framebuffer` (`0x9c000000`, `2944x1840`), `ramoops@b0100000`, USB gadget CDC-ACM console, verify `/proc/interrupts`, `rpmh`, UFS read-only mount, and firmware staging via `mainline-port/scripts/stage-tb371fc-firmware.py`.
   - **Stage 1 (Display + Backlight + Touch/Stylus)**: Enable dual-DSI Tianma NT36532 (`0xb3 = 0x00` 144 Hz selector), dual KTZ8866 backlights (`hwen` shared ownership), and SPI14 `nt36523_ts` (`nt36523-stylus-battery`).
   - **Stage 2 (Audio + USB-C / DP Alt-Mode + CTN730)**: Load `snd-soc-tfa98xx` with `tfa98xx_QS.cnt` (GPIO 71 HIGH) and `mainline-port/ucm2/Lenovo/TB371FC/`, verify `ps5169` (`3-0028` LFPS swing) + `fsa4480` (`8-0042` on `&i2c19`) 4-lane DP Alt-Mode, verify read-safe `ctn730-stylus-charger` telemetry.
   - **Stage 3 (Cameras & Flash)**: Verify `s5k4h7` (`devm_clk_get`) + `gt9772` VCM (`0x0c`), `hi1339` chip ID (`0x1339 @ 0x0716`) probe, and `pm8150l_flash` dual-channel torch (`<= 500 mA`).

---

## 6. Phase 4 — Instant Recovery & Rollback

Because `fastboot boot` never writes to UFS:
- **Normal exit from Linux**: Run `reboot` from `/dev/ttyACM0` -> boots unmodified stock Android `boot_a`.
- **Hard hang recovery**: Hold **Power** for ~10 seconds until the tablet resets -> boots unmodified stock Android `boot_a`.
- **Fastboot bootloader recovery**: Hold **Volume Down + Power** to enter fastboot, confirm `fastboot getvar current-slot` is `a`, and run `fastboot reboot`.
- **Post-session integrity check**: Confirm stock Android boots cleanly and (optionally, read-only) verify `boot_a`/`dtbo_a`/`vbmeta_a`/`vbmeta_system_a` SHA-256s remain identical to the Round 13 baseline.
