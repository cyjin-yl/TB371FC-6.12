# Lenovo TB371FC hardware reference (OS-neutral)

Written 2026-12-17 UTC from the records in this repository. It is meant for
anyone bringing the tablet up on another Linux distribution, another kernel
version or another operating system (an XNU port, Windows on ARM).

This file collects facts that are already recorded elsewhere. It adds no new
measurement. Every row names its source. When two sources disagree, both are
given, together with the one that is newer.

## How to read this file

Each subsystem section has up to four parts:

- **Hardware.** Facts about the board: buses, addresses, GPIOs, rails, clocks,
  chip IDs, timings, firmware names. These are the same for any OS.
- **Linux 6.12 here.** How the current kernel drives it: driver, DT node,
  patch number, module, kernel parameter.
- **Debian/GNOME glue.** Files under `rootfs/peripherals-overlay/` and other
  userspace settings. These must be redone for another distribution.
- **Device-local.** Firmware or calibration that comes from the owner's own
  Android install. None of it is in the repository, and none of it may be.

Status words:

- **observed**: read on the tablet, with the date.
- **stock**: read on stock Android (ZUI) on this unit.
- **inferred**: a conclusion without a direct reading.
- **Unknown**: no record found in the repository.

### Source keys

| Key | Repository path |
| --- | --- |
| PB | `docs/research/peripherals-bringup-20261217.md` (§ = section) |
| HM | `docs/research/HANDOFF-2026-12-17-media.md` |
| H16 | `docs/research/HANDOFF-20261216-2300UTC.md` |
| DAB | `docs/research/direct-abl-boot-20261216.md` |
| DAH | `docs/research/direct-abl-handoff-20261217.md` |
| FACTS | `docs/evidence/2026-12-16-direct-abl-hardware-facts.json` (by fact id) |
| PWR | `docs/research/power-battery-rtc-20261216.md` |
| ASP | `docs/research/audio-speaker-prep-20261216.md` |
| ASG | `docs/research/audio-speaker-gates-20261217.md` |
| R7 | `docs/research/2026-12-08/README-round7-stock-dt-driver-analysis.md` |
| AUD | `docs/AUDIO_PORT.md` |
| PAN | `docs/PANEL_PORT.md` |
| CAM | `docs/CAMERA_PORT.md` |
| INV | `docs/HARDWARE_INVENTORY.md` |
| MAT | `docs/HARDWARE_MATRIX.md` |
| FW | `docs/FIRMWARE.md` |
| PINV | `docs/research/2026-11-23/android-peripheral-inventory.md` |
| PEN | `docs/research/nt36523-pen-protocol-20261216.md` |
| GD | `docs/research/gnome-display-r36-20261216.md` |
| SPD | `docs/research/tb371fc-wired-sink-pd-readiness.md` |
| BDTS | `mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts` (board DTS) |
| DDTS | `mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-direct-abl-display-diag-6.12.dts` and the files it includes |
| BP | `mainline-port/backports/linux-6.12/` (patch `00NN-*.patch`) |
| OV | `rootfs/peripherals-overlay/` |
| PKG | `scripts/package-stock-firmware.sh` |
| MEDIA | `scripts/research/r47/dtb_media.py` |
| SPK | `scripts/research/r39/dtb_enable_speakers.py` |
| PACK | `scripts/research/r40/pack-image.sh`, `scripts/research/r40/devbuild.sh` |
| CAMX | `rootfs/peripherals-overlay/usr/local/lib/tb371fc/camx-init.py` (`tools/tb371fc-camx-regs.py` lists every table of a module) |

The task brief named `scripts/research/r47/dtb_enable_speakers.py`. The file
is actually `scripts/research/r39/dtb_enable_speakers.py`.

## Status overview

The state is the tablet running image r49 from `recovery_a`, kernel
`6.12.114-tb371fc-icc1`, with a Debian 13 + GNOME 48 root on the microSD card
(PB header, HM "Tablet state now").

| Subsystem | State | Evidence date | Source |
| --- | --- | --- | --- |
| Boot from stock ABL (`recovery_a`) | working | 2026-12-16 | DAB "Result" |
| CPUs (8), cpufreq, cpuidle | working | 2026-12-16 | DAB r18; PWR "Power-management baseline" |
| microSD (SDR104) | working | 2026-12-16 | FACTS `storage.microsd` |
| UFS | partial: reads work only with an early-boot workaround | 2026-12-16 | FACTS `storage.ufs`; DAH open problem 2 |
| Display, native DPU/DSI/DSC | working; first enable after probe is dark until one blank/unblank | 2026-12-16 | FACTS `display.panel-pipeline` |
| Refresh 120/144/60/30 Hz, seamless | working | 2026-12-17 (r45/r46) | PB §10 |
| Screen off/on via power key | working (stopgap, not real suspend) | 2026-12-17 (r40) | PB status table, §6 |
| Backlight (2 x KTZ8866) | working | 2026-12-16 | FACTS `display.panel-pipeline` |
| GPU Adreno 650 | working (kmscube 120 fps; GNOME runs) | 2026-12-16 | FACTS `gpu.a650`; GD |
| Touch (NT36532) | working, also after screen off/on | 2026-12-17 (r40) | PB status table |
| Pen | working, panel held at 120 Hz while pen is near | 2026-12-17 (r45) | PB §1, §10 |
| Keyboard cover (keys + touchpad) | working | 2026-12-17 | PB §2 |
| Volume Up / Volume Down / Power keys | working | 2026-12-17 | PB status table |
| Speakers (4 x TFA9894) | working; physical slot-to-speaker map not checked by ear | 2026-12-17 | PB §4.4 |
| Internal microphone | working | 2026-12-17 | PB §4.5, §4.6 |
| Headset / USB-C analog audio (FSA4480) | not done | — | MAT (node staged only) |
| Wi-Fi (QCA6390, ath11k) | working (5 GHz HE with internet) | 2026-12-16 (r36) | H16 "What works on r36" |
| Bluetooth (QCA6390) | working | 2026-12-17 | PB §3 |
| Video codec (Venus) H.264 decode/encode | working via GStreamer | 2026-12-17 (r47) | PB §11 |
| Rear camera S5K4H7 | streams; colours uncalibrated | 2026-12-17 (r48/r49) | PB §11 |
| Front camera HI-1339 | streams, but frames almost all white | 2026-12-17 (r49) | PB §11 "Front camera"; HM open 1 |
| Rear focus (GT9772) | not done | — | PB §11 "Still to do" |
| Flash LED | partial: class devices exist, never lit | 2026-12-17 (r42) | PB status table |
| Fuel gauge (MM8013) | working | 2026-12-16 (r35) | PWR "r35 hardware run" |
| Charging (PM8150B) | not done: driver written (patch 0030), not run on the tablet | 2026-12-16 | PWR; H16 r37 |
| RTC | partial: `rtc0` exists; no wall-time offset | 2026-12-16 | H16; PWR "RTC" |
| Suspend (s2idle) | not done | — | PWR "Power-management baseline"; PB §6 |
| Cover-close (hall) | not done | 2026-12-17 | PB §8 |
| Accel / gyro / magnetometer / light sensors | not done | — | MAT; PINV |
| USB device mode (gadget shell) | working | 2026-12-16 | DAB "Result" |
| USB host, Type-C roles, PD, DP Alt Mode | not done | — | MAT; SPD |
| Pen charging (CTN730) | not done | — | MAT |
| FM tuner (RTC6226) | not done | — | MAT |
| Modem | none in this record | — | Unknown |

## 1. SoC and memory map

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| SoC | Qualcomm SM8250 (Snapdragon 870), Adreno 650 | MAT |
| DT `qcom,msm-id` | `<0x164 0x20001>` | BDTS |
| Stock board id | `0xb` (the board DTS uses `<0 0>`, generic match) | BDTS comment |
| CPUs | 8 online: 4 x MIDR `0x51df805e`, 4 x `0x411fd0d0` | DAB r18 |
| Boot CPU ID registers | MIDR `0x51df805e`, MPIDR `0x81000000`, PARange 40 bit, no pointer authentication, CNTFRQ 19.2 MHz | FACTS `cpu.boot-core-id` |
| Firmware interfaces | PSCI 1.1 over SMC (OSI supported; "failed to set PC mode: -3"), GICv3 with 928 SPIs, CPU0 redistributor at `0x17a60000` | FACTS `cpu.firmware-interfaces` |
| Exception level at entry | EL1 only (no EL2 reachable on the ABL path) | FACTS `boot.abl-entry` |
| Watchdog | APSS watchdog resets the board about 35 s after entry unless `/dev/watchdog` is fed (left armed by the bootloader: inferred) | FACTS `cpu.firmware-interfaces`; DAB "What was wrong" |
| RAM total seen by Linux | `MemTotal` 7,749,688 kB | DAB "Result" |
| System RAM ranges | `0x80600000-0x806fffff`, `0x80880000-0x808fffff`, `0x85e00000-0x861fffff`, `0x8681c000-0x868fffff`, `0x90500000-0x9bffffff`, `0x9e300000-0xbbafffff`, `0xc0000000-0x27fffffff` | FACTS `mem.ram-map` |
| RAM retention across reset | none (no log carry-over; ramoops headers invalid) | FACTS `mem.ram-map`; DAB "Open after this run" |
| Boot framebuffer | `0x9c000000`, 2944x1840, stride 11776, XRGB8888, `0x2300000` bytes, left lit by the bootloader | FACTS `display.bootloader-framebuffer`; BDTS `framebuffer@9c000000` |
| ADSP carve-out | `adsp_mem` `0x8a100000`, size `0x1d00000` (matches stock) | ASP "What the hardware is" |
| Venus carve-out | stock `pil_video_region@86e00000` matches mainline `video_mem` | PB §11 |
| Secure-owned GPIOs | TLMM 28-31: touching them hangs the SoC (TrustZone ownership inferred) | DAB "What was wrong"; FACTS `tlmm.reserved` |
| PMIC revisions (bytes `0x103..0x105`) | SID0 `03 51 1e`, SID2 `02 51 20`, SID4 `02 51 27` | PWR "PM8150B charger" |

### Linux 6.12 here

- TLMM needs `gpio-reserved-ranges = <28 4>;` and nothing else. The board
  DTS still carries `<40 4>`, which is wrong: GPIO 40-43 are the touch SPI
  pins and reserving them makes `880000.spi` fail (DAB "Board DTS follow-up";
  DDTS sets `<28 4>`).
- Do not use `fw_devlink=permissive`: it lets `sync_state()` drop the
  bootloader's display votes (DDTS header comment; DAB r17).
- Command line in use: `clk_ignore_unused pd_ignore_unused` (DDTS `chosen`),
  plus `nt36523_ts.tb371fc_pen_version=1` (PB §1). The complete r49 command
  line file is not in the repository (see Gaps).
- arm64 early page tables needed board-specific patches 0017 and 0023 (BP).
- Interconnect fixes 0025 and 0029 (BP, `icc-rpmh.c`).
- `kexec` works only after every cpufreq policy leaves `schedutil`
  (FACTS `boot.kexec-entry`).

## 2. Boot chain and flashing rules

### Hardware and firmware facts (observed)

| Fact | Source |
| --- | --- |
| Bootloader unlocked, critical partitions locked, secure boot on; slot `_a` active, slot B marked unbootable | DAB "Device state and rules" |
| ABL rejects `fastboot boot` even when unlocked | DAB "Facts about this ABL" |
| ABL accepts in `recovery_a`: Android boot image header v2, page size 4096, one DTB, no recovery DTBO, no AVB footer (unlocked state) | DAB "Facts about this ABL"; FACTS `boot.abl-entry` |
| Power + Volume Down forces a reboot; Power + Volume Up enters fastboot | DAB; FACTS `input.keys` |
| `fastboot reboot recovery` / Android `reboot recovery` write `boot-recovery` to `misc`, so every later boot re-enters recovery until something clears it | DAB "Facts about this ABL" |
| A direct `reboot(RESTART2, "recovery")` syscall (magic `0xfee1dead`, `672274793`, `0xA1B2C3D4`, argument `recovery`) enters recovery once and writes nothing to `misc` | DAB "Facts about this ABL" |
| UFS: Samsung KLUDG4UHGC-B0E1, LUNs sda-sdf, boot LUN 1 | FACTS `storage.ufs` |

### Rules (do not break these)

- Write only `recovery_a`. Check PARTNAME and size first (HM "Rules that
  still hold").
- Back up the partition before each write; read back and compare SHA-256
  over the whole partition (HM; DAH "Restoring stock recovery").
- Enter recovery only through the Android `rb-recovery` helper (the direct
  syscall above), not `fastboot reboot recovery` (HM; DAB).
- Never write `abl`, `xbl`, `tz`, `hyp`, `devcfg`, `modem`, `boot`, `super`,
  `misc` or userdata; never change the active slot; never use
  `flashing unlock_critical` (DAB "Device state and rules").
- Do not poke TLMM registers through `/dev/mem`: it hung or panicked the
  tablet (PB §2 "Warning"; DAH "Pitfalls"; FACTS `tlmm.reserved`).
- Stock `recovery_a` backup and later backups are kept on the tablet in
  `/data/local/tmp/tb371fc-bak-20261216/`; restore stock only when the owner
  asks (HM "Tablet state now"; DAH).

### Linux 6.12 here

- The kernel and DTB are packed into a v2 boot image by `pack.py`, which
  lives on the workstation (`~/tb371fc-612-test/pack.py`) and is **not in
  this repository** (DAH "How to resume"; PACK).
- The kernel enforces module signatures; every module must come from the
  same build as the Image (PB §4.3, §9; PACK).
- Source build: CI-prepared 6.12.114 tree plus patches, built by
  `scripts/research/r40/devbuild.sh` in a pinned container (gcc 14.2,
  binutils 2.44); `LOCALVERSION=` keeps the release `6.12.114-tb371fc-icc1`
  (PB §9). The tree recipe is `scripts/research/build/icc_kernel_bundle.json`
  (ASP "Where `SND_SOC_TFA98XX` comes from"; PEN).
- The root filesystem is `tb371fc-linux/root.img` on the microSD,
  loop-mounted by the initramfs, then `switch_root` to systemd (H16; GD
  "What works"). It can be grown online (PB §4.8).

### Porting note

Another OS must start the same way: a v2 boot image in `recovery_a` with
the kernel at EL1, one DTB, and a watchdog pet within about 35 s
(FACTS `boot.abl-entry`, `cpu.firmware-interfaces`).

## 3. Display

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| Panel | 2944x1840 LCD, Novatek NT36532 controller; BOE and Tianma variants exist; this unit is Tianma | PAN; FACTS `display.panel-pipeline` |
| Stock DT node | `qcom,mdss_dsi_panel_spinel_tianma_nt36532_dsc_3k_video` | PB §10 |
| Physical size | 274 x 171 mm | PAN |
| Link | two DSI links (DSI0/DSI1), 4 lanes each, 1472x1840 per link | PAN |
| Compression | DSC 1.1, 8 bpc, 8 bpp, block prediction; two 736x20 slices per link, one slice per packet | PAN |
| DSI link clock | 1.13 Gbps (`qcom,mdss-dsi-panel-clockrate`), constant for all rates | PB §6, §10 |
| Per-link timing at 120 Hz | HFP 201, HPW 12, HBP 60; VFP 26, VPW 2, VBP 182 | PB §10; PAN |
| Panel reset | TLMM 69 (active low in BDTS) | PAN; BDTS |
| TE | TLMM 66 | PAN |
| Other display GPIOs | TLMM 33, 77, 78 (77/78 = bias enables) | PAN; DDTS (`display_active`) |
| Backlight | two KTZ8866 at I2C 0x11 on `i2c5` and `i2c11` (Linux names 5-0011 and 11-0011), shared HWEN on TLMM 54 | FACTS `display.panel-pipeline`; PAN; DDTS |
| Panel AVDD | 5.5 V rail `display_panel_avdd` must not be switched off after boot | PAN (V37-V45 records) |
| DSI PHY | REFGEN must be voted (`PWRDWN_CTRL5` at `0x088e7080` read 0 before the fix) | GD "Root cause of the flashing" |
| Panel ID line | TLMM 82 (`panel-id-gpios` on the touch node) | BDTS; FACTS `input.touch` |

Stock mode list (read with `DRM_IOCTL_MODE_GETCONNECTOR` on stock Android;
PB §6):

| Hz | h: display / sync start / sync end / total | v: display / sync start / sync end / total |
| --- | --- | --- |
| 120 | 2944 / 3346 / 3370 / 3490 | 1840 / 1866 / 1868 / 2050 |
| 144 | 2944 / 3090 / 3114 / 3234 | 1840 / 1866 / 1868 / 2050 |
| 60 | 2944 / 3346 / 3370 / 3490 | 1840 / 3916 / 3918 / 4100 |
| 30 | 2944 / 3346 / 3370 / 3490 | 1840 / 8016 / 8018 / 8200 |

How stock switches without a flash (PB §10):

- Stock has one timing (`timing@0`) plus `qcom,dsi-supported-dfps-list`
  120/144/60/30 and `qcom,mdss-dsi-pan-fps-update =
  "dfps_immediate_porch_mode_vfp"`.
- 144 Hz shortens the horizontal front porch from 201 to 73 per link.
  60 and 30 Hz lengthen the vertical front porch (vtotal 4100 / 8200).
- With DSC 8 bpp a link carries 491 DSI pixels of active line
  (`DIV_ROUND_UP(1472*8, 24)`), so the line is 764 pixels at 120 Hz and 636
  at 144 Hz; 764/636 = 144/120. The clock never changes.
- Per rate the panel also gets `FF=10, FB=01, B3=0x00` (144 Hz) or
  `B3=0x40` (all others). This byte is the stock
  `qcom,mdss-dsi-dispparam-pen-<rate>hz-command`, the in-cell touch/pen
  scan rate (PB §6, §10).
- The touch controller follows the line timing. Running 120 Hz on the
  144 Hz line made the touch firmware reset every 0.35 s (PB §10 "What did
  not work").

### Linux 6.12 here

| Piece | Where | Source |
| --- | --- | --- |
| DSC bonded-DSI fixes | patches 0010, 0011, 0012 | BP |
| TB371FC DSI PHY settings | 0002, 0003 (`dsi_phy_7nm_tb371fc_cfgs`, V56 DPHY values) | BP |
| Panel driver | `panel-novatek-nt36523.c` extended (BP copy `panel-novatek-nt36523.c`; 0022 OFF sequence; 0035 stock timings and `B3` per mode) | BP; PB §6 |
| Seamless switch and pen rate lock | 0038: one DSI pixel clock (375888 kHz) for all four modes; DPU `atomic_check` keeps porch-only changes out of modeset; `atomic_flush` rewrites the INTF timing; DSI writes only `DSI_TOTAL` through the timing double buffer (`TIMING_DB_MODE`/`TIMING_FLUSH`); new `drm_panel_set_refresh()` and `drm_panel_lock_refresh()`; r44 stops leftover bootloader timing engines at KMS init | PB §10 |
| Backlight | `tb371fc-ktz8866.c` (`lenovo,tb371fc-ktz8866`), 0014, 0024 (shared HWEN regulator) | BP; `mainline-port/drivers/video/backlight/tb371fc-ktz8866.c` |
| DT compatibles | panel `lenovo,tb371fc-tianma-nt36532`, `novatek,nt36523`; DPU `lenovo,tb371fc-dpu`; PHY `lenovo,tb371fc-dsi-phy-7nm` | `sm8250-lenovo-tb371fc-display-test.dts` |
| REFGEN | `refgen` regulator node + `refgen-supply` on both DSI hosts, `qcom_refgen_regulator` loaded before display modules (r37 onward) | H16 r37; GD |
| DP | must be disabled when the USB combo PHY is disabled, or MDSS never binds | FACTS `display.panel-pipeline` |

Observed results (PB §10): GNOME switches 144/60/30/120 measured 144.07 /
59.97 / 29.99 / 119.97 Hz with `DRM_IOCTL_WAIT_VBLANK` over 60 frames, no
modeset and no touch firmware reload.

Open: dark first enable after probe (DAH open 1; FACTS
`display.first-enable-cause`, inferred causes only); lowering the rate when
idle (PB §10).

### Debian/GNOME glue

- `MUTTER_DEBUG_USE_KMS_MODIFIERS=0` in `/etc/environment` (stops the
  `E2BIG` atomic flood). This file is not in the overlay (GD "Observed
  display problems").
- GNOME keeps the chosen mode in `~/.config/monitors.xml` (PB §6).
- `tb-powerkey` (OV `usr/local/bin/tb-powerkey`, user unit
  `etc/systemd/user/tb-powerkey.service`) toggles Mutter `PowerSaveMode`
  0/3 on a short press of the power key; GNOME's own power-key action stays
  `nothing` (PB §6).

## 4. Touch and pen

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| Controller | Novatek NT36532, in-cell, shares the display IC | FACTS `input.touch`; PB §10 |
| Bus | QUP SE14 SPI (`spi14.0`), 9.6 MHz, pins TLMM 40-43 | FACTS `input.touch`; BDTS |
| Reset / IRQ / panel ID | TLMM 56 active low / TLMM 68 rising / TLMM 82 | FACTS `input.touch` |
| Firmware | no flash: downloaded at every panel reset; Tianma `novatek_ts_tm_fw_6.bin` (BOE `novatek_ts_fw_boe_6.bin`) | FACTS `input.touch`; BDTS |
| Firmware facts | fw_ver `0x1A`, 60x40 channels, PID 6068 (as printed by the driver), download 212 ms | FACTS `input.touch` |
| Touch range | 10 contacts, logical 18400x29440 | INV; MAT |
| Pen | AP500U / Precision Pen: pressure 0-4095, tilt +/-60, hover, two side buttons | INV |
| Pen generation | 1 on this unit (0 = old, 1 = new) | PB §1 |
| Pen enable command | `50 7b <support> <generation>`, 20 ms wait, four-byte status read, 5 attempts | PEN "Why change the command" |
| Pen state report | ID 30 / page 5: leave (0), detect (1), enter (2) | PEN |
| Pen and refresh | stock drops the panel to 120 Hz about 20 ms after a pen is reported; the controller enters pen mode only then | PB §7 |
| Pen charger / NFC | NXP CTN730 at I2C 0x28, reset TLMM 84, enable TLMM 160, IRQ TLMM 111 (vendor-derived; PCIe1 wake moved to TLMM 81) | MAT |

### Linux 6.12 here

- Driver: `nt36523_ts` (NT36523 driver as assembled by the ICC recipe),
  patches 0013, 0018-0021, 0026-0028, 0033, 0036, 0037, 0038 (BP; PEN).
- 0033: pen protocol; module parameter `tb371fc_pen_version` (-1 passive,
  0 old, 1 new; default -1) (PB §1; PEN).
- 0036: the touch driver is a DRM panel follower and downloads its firmware
  again after each panel prepare. It needs `panel = <&panel>` on the touch
  node (added by DTB edit in r40). On `panel_unpreparing` it skips the
  pen-disable and sleep commands, which would fail with -110 (PB §6).
- 0037: `/sys/bus/spi/devices/spi14.0/pen_mode` reads `left`, `detected` or
  `entered`; pollable with `POLLPRI` (PB §7).
- 0038: on pen states 1 or 2 the driver calls
  `drm_panel_lock_refresh(panel, 120)` and releases it when the pen leaves or
  the panel powers down; fault recovery stops after 5 attempts in 10 s
  (PB §10).
- Kernel command line: `nt36523_ts.tb371fc_pen_version=1` (PB §1).

### Debian/GNOME glue

| File (under OV) | Purpose | Source |
| --- | --- | --- |
| `etc/udev/rules.d/90-tb371fc-touch.rules` | `LIBINPUT_CALIBRATION_MATRIX` for `NVTCapacitive*` | OV; H16 |
| `etc/udev/hwdb.d/61-tb371fc-pen.hwdb` | ABS resolution for `NVTCapacitivePen` (libinput otherwise rejects it) | OV; H16 open 4 |

The pen generation is set on the kernel command line
(`nt36523_ts.tb371fc_pen_version=1`, tb371fc-mainline `configs/cmdline.txt`).
It describes the pen, an accessory, so it is not a DT property. The overlay's
reload service (`tb-pen-generation`) was removed on 2026-12-18: the
command line covers the module wherever it loads (PB §1).

## 5. Keyboard cover

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| Interface | I2C-HID, VID:PID `17ef:6175` | PB §2 |
| Bus / address | QUP SE13 (`a94000.i2c`, Linux bus 13), 0x60 | PB §2; BDTS `keyboard-cover@60` |
| IRQ / reset / wake | TLMM 110 (level low in the port; stock DT says `<110 0>`) / TLMM 114 / TLMM 108 | PB §2; MAT |
| I2C pins | TLMM 36/37 (SDA/SCL) | PB §2 |
| Pull-up supply | needs PM8150A (PM8150L) `l1` 1.8 V, `l8` 1.8 V and `l10` 3.312 V on; which of the three feeds the pull-ups is not known | PB §2 |
| Super / Esc keys | HID consumer usages `0xc0390` and `0xc0224` | PB §2 |

### Linux 6.12 here

- `i2c_hid_of` on `13-0060`; three input devices appear (PB status table).
- DT: `regulator-always-on; regulator-boot-on;` on `vreg_l1c_1p8`,
  `vreg_l8c_1p8`, `vreg_l10c_3p0`, and `regulator-min-microvolt = <3312000>`
  on `vreg_l10c_3p0`. In the running image this is a DTB edit (image
  `tb371fc-kb1.img`), not yet in a DTS layer (PB §2, "Images of the day").

### Debian/GNOME glue

- `etc/udev/hwdb.d/62-tb371fc-keyboard-cover.hwdb` maps `c0390` to
  `leftmeta` and `c0224` to `esc`; apply with `systemd-hwdb update && udevadm
  trigger` and re-bind `13-0060` (PB §2; OV).

## 6. Audio

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| DSP | ADSP (LPASS), firmware `adsp.mdt` + `adsp.bNN` | PB §4.1 |
| Amplifiers | four NXP/Goodix TFA9894 (N1A1 per container analysis; revision register not read under Linux) | AUD; ASP |
| Amplifier bus | `i2c@884000` = QUP SE15 = mainline `i2c15`, pins TLMM 44/45 | ASP |
| Amplifier map (newest record) | 0x34 slot 0 `pri_l` reset TLMM 115; 0x37 slot 1 `pri_r` reset TLMM 116; 0x36 slot 2 `sec_l` reset TLMM 118; 0x35 slot 3 `sec_r` reset TLMM 117; resets active high | ASG; ASP; R7 |
| Older, superseded labels | AUD and BDTS label 0x35 "Primary Right" and 0x37 "Secondary Right"; R7 found these swapped | AUD; BDTS; R7 |
| Physical speaker per slot | R7 names them left-up, right-up, left-down, right-down; not confirmed by listening | R7; PB §4.4 |
| Amplifier IRQs and supplies | Unknown | ASP |
| Audio interface | Primary TDM, AFE port `PRIMARY_TDM_RX_0`; TLMM 138 `mi2s0_sck`, 139 `mi2s0_data0`, 140 `mi2s0_data1`, 141 `mi2s0_ws` | ASP |
| Frame | 4 slots x 32 bit, 48 kHz, bit clock 6.144 MHz, byte offsets 0/4/8/12; stock sample format S32_LE | ASP; ASG |
| Sync | sync mode 1, sync source 1, data out 0, inverted sync 1, data delay 1, data align 0 | ASP |
| Speaker variant ID | TLMM 71 (vendor GPIO 1171 = base 1100 + 71); high selects `tfa98xx_QS.cnt`, low `tfa98xx_YC.cnt`; this unit reads high (QS) | R7; ASP |
| Container hashes | YC `8e7d4a1c…b952f5`, QS `a3f64160…dfa81` (full values in FW and AUD) | FW; AUD |
| Codec | WCD938x over SoundWire (`soundwire 3230000`), LPASS RX/TX/VA macros | PB §4.3 |
| Internal mic | ADC1 via `SWR_MIC`, TX DEC0; capture back end has 2 channels, mic on channel 0 only | PB §4.5, §4.6 |
| Same bus as amps | unfitted QRD redriver node at 0x1c; RTC6226 FM tuner at 0x64 | ASP; R7 |
| USB-C analog audio | FSA4480 at I2C 0x42 (`i2c19` in BDTS) | MAT; BDTS |

Do not scan I2C15 or load the amplifier driver just to read a revision:
probe pulses reset and can start the amplifiers (ASG "Why 'probe without
firmware'…").

### Linux 6.12 here

| Piece | Where | Source |
| --- | --- | --- |
| TFA98xx driver | downstream import `mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch` + `mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch`; module `snd-soc-tfa98xx`, parameter `fw_name` (loads `tfa98xx.cnt`) | ASP; PB §4.2 |
| MTP write block | 0032 | BP; ASP |
| Primary TDM back end | 0031 (4 x 32-bit slots, 6.144 MHz) | BP; PB §4.4 |
| Diagnostic gates | 0034 (S16_LE only on the diagnostic DAI; refuses TFA probe under the diagnostic compatible) | ASG |
| DT | made by `scripts/research/r39/dtb_enable_speakers.py` on a decompiled DTB: root compatible without `-mic-diagnostic`, `i2c15` on, 0x1c off, four `nxp,tfa9894` on, TDM pins 138-141, q6afe `PRIMARY_TDM_RX_0` sync settings, card `TB371FC` with `MultiMedia1` -> "Speaker Playback" | SPK; PB §4.4 |
| ADSP | `&adsp` with `firmware-name = "qcom/sm8250/lenovo/tb371fc/adsp.mbn"` | BDTS; PB §4.1 |
| Modules | loaded by udev from their modaliases once ADSP runs: `qcom_q6v5_pas` boots ADSP with the boot image's `adsp.mbn`, the APR services appear and load `q6*`, then the LPASS pin controller, macros, SoundWire, WCD938x, TFA98xx and the `sm8250` card, which defers until every component is there. 6.12 loaded them in a fixed order from a script (`tb-audio-modules`, removed 2026-12-18) because ADSP firmware came late from a partition mount; loading by hand in a running system once gave `link failed to connect` and card error -110 | PB §4.3 |
| Q6 sample width | back ends run 16-bit (S16_LE in a 32-bit slot) | PB §4.6; ASG |

Mixer settings for speakers and mic are in the UCM files (below) and PB §4.4
and §4.5.

### Debian/GNOME glue

| File (under OV) | Purpose | Source |
| --- | --- | --- |
| `usr/share/alsa/ucm2/Lenovo/tb371fc/{tb371fc.conf,HiFi.conf}` + link `conf.d/sm8250/TB371FC.conf -> ../../Lenovo/tb371fc/tb371fc.conf` | UCM: "Speaker" `hw:N,0` 4 channels; "Mic" `hw:N,2`, ADC1 Volume 20, TX_DEC0 Volume 96 | OV; PB §4.6 |
| `etc/wireplumber/wireplumber.conf.d/51-tb371fc-audio.conf` | force S16LE 48 kHz; mic channel map `MONO,AUX0` | OV; PB §4.6 |
| `etc/pipewire/{client,pipewire-pulse}.conf.d/50-tb371fc-speakers.conf` | `upmix-method = simple` so stereo reaches both speaker pairs | OV; PB §4.6 |
| `usr/local/bin/tb-tone`, `usr/local/bin/tb-level` | test tone and level meter (start at -40 dBFS) | OV; PB §4.7 |
| Packages | `alsa-ucm-conf`, `libcanberra-pulse` | PB §4.6, §4.8 |

Trap: files written with umask 077 are unreadable for the desktop user and
PipeWire then reports "UCM not available" (PB §4.6).

## 7. Wi-Fi and Bluetooth

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| Chip | Qualcomm QCA6390 (hw2.0), PCI ID `17cb:1101` | PWR r35 |
| Wi-Fi bus | PCIe (enumerates on PCIe0 in the r35 log; MAT says PCIe 1; wake TLMM 81) | PWR r35; MAT; BDTS |
| Enables | WLAN TLMM 20, BT TLMM 21 | BDTS `qcom,qca6390-pmu` |
| Bluetooth UART | UART6 (needs an `hsuart` alias, else `Invalid line -19`) | MAT; PWR r35 |
| Firmware version seen | `0x10121492` | PWR r35 |
| Bluetooth address | factory address must be set; the controller stays unpowered with the default address | PB §3 |

### Linux 6.12 here

- `ath11k_pci` with MHI/QRTR/QMI; the module order recorded for the platform
  cohort loads `michael_mic` first (PWR r35;
  `docs/research/direct-abl-r37-boot-policy-20261216.md`).
- `qcom,qca6390-bt` on `uart6`, power through the `qcom,qca6390-pmu` node
  (BDTS).
- Result: 5 GHz HE with internet on r36 (H16).

### Debian/GNOME glue

- `etc/systemd/system/tb-bt-address.service`, `usr/local/sbin/tb-bt-address`:
  reads `/etc/tb371fc-bt-address` (mode 600, device-local) and runs
  `btmgmt public-addr` and `power on` under `script -qec`, because `btmgmt`
  hangs without a terminal (OV; PB §3).
- NetworkManager holds the saved Wi-Fi profile in the root image; it must
  never be copied into a repository (H16).

## 8. Battery, charging, RTC and power

### Hardware

| Fact | Value | Source |
| --- | --- | --- |
| Fuel gauge | Mitsumi MM8013C06 at I2C 0x55 on `i2c@98c000` (mainline `i2c3`) | PWR; BDTS |
| Battery (as read) | design 10000 mAh; charge_full 7918 mAh, 589 cycles on this unit (r35) | PWR r35 |
| Charger | PM8150B (`qcom,qpnp-smb5` in stock), stock `fv-max-uv` 4,490,000, `fcc-max-ua` 6,000,000 | PWR |
| Charge pumps | SMB1390 (+slave), SMB1396, SMB1398 described in stock DT; behaviour Unknown | PWR |
| Charger registers | status `0x1006`, enable `0x1042` bit 0, FCC `0x1061` (50 mA/LSB), FV `0x1070` (10 mV/LSB from 3.6 V), ICL `0x1370` (50 mA/LSB), `USBIN_ICL_OPTIONS` `0x1366`, Type-C mode `0x1544`, watchdog `0x1651` | PWR "Charger state decoded" and driver table |
| Charger state under Linux before 0030 | `DISABLE_CHARGE`; USB input limited to 500 mA SDP; battery drains with the panel on | PWR |
| Type-C / PD | PM8150B Type-C at 0x1500, PD PHY at 0x1700; stock sample was `USB_HVDCP_3`, `pd_active=0` (not a PD contract) | SPD |
| SuperSpeed/DP redriver | Parade PS5169 at I2C 0x28 on `i2c9` (`i2c@a84000`, TLMM 125/126); the 0x1c `onnn` node is an unbound QRD leftover | R7; `sm8250-lenovo-tb371fc-ps5169-test-6.12.dts` |
| RTC | PM8150 `rtc@6000`; counter runs (`0x6048..0x604b`); value is time since RTC reset, not wall time (inferred) | PWR "RTC" |
| Sleep states | `/sys/power/state`: `freeze mem disk`; `mem_sleep`: `[s2idle]` only | PWR |
| cpufreq ranges | policy0 300000-1804800 kHz, policy4 710400-2419200, policy7 844800-2841600 | PWR |
| Panel power cost | about 3.5 W at brightness 1200/2047 | PWR "Charger state decoded" |

### Linux 6.12 here

- `CONFIG_FUEL_GAUGE_MM8013=y`, node `fuel-gauge@55` (`mitsumi,mm8013`) on
  `i2c3` (PWR; BDTS).
- Charger: patch 0030 adds `qcom_pm8150b_charger` (`qcom,pm8150b-charger`).
  It only sets the enable bit, never raises FCC or FV, polls every 10 s and
  stops on faults or temperature outside 0..45 C. It has not run on the
  tablet (PWR "PM8150B charger driver").
- Patch 0041: the charger takes the USBIN interrupts `usbin-plugin`
  `<2 0x13 4 EDGE_BOTH>` and `usbin-src-change` `<2 0x13 6 EDGE_RISING>`
  (stock DT, `qcom,usb@1300`), and the MM8013 battery reports the
  charger's state while it is online instead of the flapping DSG flag
  (PB §11 "Charging state"). r50 DTB edit: `scripts/research/r50/dtb_charger.py`.
- RTC: `rtc-pm8xxx` (`qcom,pm8941-rtc`), needs an offset for wall time
  (PWR).

### Debian/GNOME glue

- None. The charger module loads from its modalias. Until 2026-12-18 the
  overlay blacklisted it (`tb371fc-charger-manual.conf`) for a first attended
  test, which charging on the device has since passed (OV; H16 r37).

## 9. Sensors, hall and proximity

### Hardware (stock Android)

| Sensor | Identity | Source |
| --- | --- | --- |
| Accelerometer / gyroscope | SensorService reports TDK `icm4x6xx` on this unit; older records say Bosch BMI3x0. Use the owner report | PINV; MAT |
| Magnetometer | QST `qmc630x` | PINV |
| Ambient light / RGB | ams `tcs3408` | PINV |
| Hall (cover close) | ROHM BU52053NVX behind the ADSP sensor hub (`qti.sensor.hall_effect`); 0 closed, 1 open | PB §8 |
| Proximity | Unknown (no record found) | — |

All of these sit behind the Qualcomm sensor hub; on Linux nothing reaches
the application processor. TLMM 158 and 175 did not change, PM8150 GPIO4
floats, and the cover HID sends nothing on close (PB §8). Next step recorded:
read the hall sensor through the sensor hub (SSC on the ADSP, QMI sensor
protocol) and report `SW_LID` (PB §8).

## 10. GPU

| Fact | Value | Source |
| --- | --- | --- |
| GPU | Adreno 650, revision 6.5.0.2 | FACTS `gpu.a650` |
| Firmware | the tablet's own `a650_sqe.fw` is rejected by the 6.12 driver; linux-firmware SQE and GMU plus the tablet's zap (split `.mdt`/`.bNN`) work | FACTS `gpu.a650` |
| Zap path in DT | `qcom/sm8250/lenovo/tb371fc/a650_zap.mbn` | BDTS |
| Userspace | Mesa 24.2.8 (FD650, GLES 3.2), kmscube 120 fps | FACTS `gpu.a650` |
| Headless patch | needs `tb371fc,headless-gpu` in DT when used without display (0015) | DAB r18; BP |

## 11. Video codec (Venus)

| Fact | Value | Source |
| --- | --- | --- |
| Block | `video-codec@aa00000` | MEDIA |
| Firmware | `venus.mdt` + `venus.b00`-`b10`, `b19`, on the `modem_a` partition (vfat) under `image/` | PB §11 |
| DT | Venus `okay`, `firmware-name = "qcom/sm8250/lenovo/tb371fc/venus.mdt"` (DTB edit by MEDIA) | MEDIA; PB §11 |
| Result | H.264 1080p: decode 150 frames in 0.49 s, encode 150 frames in 0.69 s via GStreamer `v4l2h264dec` / `v4l2h264enc` | PB §11 |
| Known issue | ffmpeg `h264_v4l2m2m` encoder segfaulted on the first frame; Firefox ESR decodes in software | PB §11 |
| Clock | core clock follows the codec load; the decoder sized it for 30 fps unless the player calls S_PARM, so 4K stayed at 240 MHz (about 4K30); patch 0040 sizes it from the measured input rate (444 MHz step for 4K60) | PB §11 "4K playback" |
| Firefox | built with V4L2-M2M decode; `v4l2test` accepts `/dev/video15`; needs `media.hardware-video-decoding.force-enabled` (overlay file `tb371fc-media.js`) | PB §11 "4K playback" |

Debian/GNOME glue:

- None since 2026-12-18. The boot image carries `venus.mbn` (joined from
  `modem_a` `image/venus.*` when the firmware is extracted) and lends it to the
  system, so the codec driver finds it at probe. 7.3 drives SM8250 with
  `qcom-iris`; `venus` is not built.
- Before: a `tb-venus` service mounted `modem_a` at `/run/tb-modem`, the
  firmware directory held symlinks into it, and `venus_core` was blacklisted
  until the mount. On 7.3 the new driver probed before the mount, and the
  segment loads failed with ELOOP.
- Packages: `gstreamer1.0-libav`, `gstreamer1.0-plugins-bad`, `v4l-utils`,
  `libavcodec61` for Firefox (PB §4.8).

## 12. Cameras

### Hardware

| Fact | Rear | Front | Source |
| --- | --- | --- | --- |
| Module (fitted) | `ofilm_s5k4h7_rear_i` | `txd_hi1339_front_i` | PB §11 |
| Sensor | Samsung S5K4H7, 8 MP, chip ID `0x487b` | SK Hynix HI-1339, 13 MP, chip ID `0x1339` (read over CCI1) | `mainline-port/drivers/media/i2c/s5k4h7.c`; PB status table |
| Bus / address | CCI0 bus 0, 0x10 | CCI1 bus 0, 0x20 | PB §11 |
| CCI pins | TLMM 101/102 | TLMM 105/106 | CAM |
| CSI PHY | CSIPHY0, 4 lanes | CSIPHY1, 4 lanes | PB §11; MEDIA |
| MCLK | MCLK0 (camcc 73), 24 MHz, TLMM 94 | MCLK1 (camcc 75), 24 MHz, TLMM 95 | PB §11; CAM |
| Reset | TLMM 93 | TLMM 92 | PB §11 |
| I/O rail | 1.8 V L5C | 1.8 V L5C | PB §11; CAM |
| Analog rail | 2.8 V L13A | 2.8 V L4C | PB §11 |
| Digital rail | 1.2 V L3C | 1.1 V L2C | PB §11 |
| Mounting | roll 90, yaw 180 (rear facing) | roll 270 | PB §11; CAM |
| Link frequency in DT | 366 MHz | 624 MHz | MEDIA |
| Modes | raw 3264x2448 SGRBG10 | 4208x3120 and 4208x2368 RAW10, 30 fps (patch 0039) | PB §11 |
| Extras | GT9772 focus actuator at 0x0c, 2.8 V on L7C; EEPROM; PM8150L flash | EEPROM, no actuator, no flash | CAM; `mainline-port/drivers/media/i2c/gt9772.c`; PB §11 |
| Second source not fitted | QTECH GC08A3 rear | OFILM HI1339 front | PB §11; CAM |

The mainline board defaults would have given 3.0 V analog and 0.8 V digital;
the five camera rails must be pinned to the stock voltages (PB §11).

### Linux 6.12 here

- Drivers: `s5k4h7` and `hi1339` (`mainline-port/drivers/media/i2c/`), HI-1339
  streaming support in patch 0039. The front camera's tables (1984 init writes
  and the modes) are loaded with `request_firmware()` from
  `hi1339/tb371fc-init.bin` and `hi1339/tb371fc-modes.bin`; without them it
  does not stream. The back camera and its lens driver use
  `s5k4h7/tb371fc-regs.bin` and `gt9772/tb371fc-regs.bin` if they exist, else
  the tables of MediaTek's GPL-2.0 drivers.
- `sudo tb-camera-files` makes all four files and the colour matrices
  (`/etc/libcamera/ipa/simple/*.yaml`) on the tablet from its own stock vendor
  partition. The files stay on the tablet.
- DT (DTB edit by MEDIA): camcc `clock-controller@ad00000`, `cci@ac4f000`,
  `cci@ac50000`, `camss@ac6a000` all `okay`; sensor nodes with endpoints to
  camss ports 0 and 1; `cam_mclk` pin states. Without camcc, camss waits
  for power domains (-517 then -110) (MEDIA; PB §11).
- `rotation` must follow the stock roll (90 rear, 270 front). With 180,
  libcamera flips, the Bayer order changes and streaming fails with EPIPE
  (PB §11).
- Modules: `videobuf2-*`, `v4l2-mem2mem`, `v4l2-cci`, `qcom-camss`,
  `i2c-qcom-cci`, `camcc-sm8250`, `s5k4h7`, `hi1339`, `gc08a3` (PB §11
  "Modules").
- Pipelines: rear `msm_csiphy0 -> msm_csid0 -> msm_vfe0_rdi0`; front
  `csiphy1 -> csid1 -> vfe1_rdi0` on `/dev/video3` (PB §11).

Open: HI-1339 frames were almost white because the driver wrote the gain to
0x0212, which does nothing, so libcamera's AGC ran exposure and gain to their
maximums. The gain is the low byte of 0x0204 (observed 2026-12-17); patch 0039
now uses it, exposed as 16 x gain (16..256). Exposure (0x020a) changes the
image mid-stream. Black level is 64 (10-bit). Not yet re-tested through
libcamera (PB §11 "4K playback and Firefox").

### Debian/GNOME glue

- `etc/udev/rules.d/70-tb371fc-dma-heap.rules`: libcamera soft ISP needs
  `/dev/dma_heap/system` for group `video` (OV).
- Packages: `libcamera-tools`, `gstreamer1.0-libcamera`, libcamera IPA
  (PB §4.8, §11).

## 13. Flash LED

| Fact | Value | Source |
| --- | --- | --- |
| Controller | `led-controller@d300` (PM8150L flash per CAM) | PB "Images of the day" r42; CAM |
| Configuration in r42 | two LEDs `white:flash-0/1`, 300 mA torch, 1 A flash, 1.28 s timeout | PB r42 |
| Kernel | `LEDS_QCOM_FLASH`, `LEDS_CLASS_FLASH`, `V4L2_FLASH_LED_CLASS`; modules `led-class-flash leds-qcom-flash v4l2-flash-led-class` | PB r41, r42; PACK |
| State | class devices present; never lit | PB status table |

The r42 DT edit itself is not in the repository as a script (see Gaps).

## 14. UFS and microSD

| Fact | Value | Source |
| --- | --- | --- |
| UFS | Samsung KLUDG4UHGC-B0E1, HS-G4 Rate A on stock, ref clock 19.2 MHz | FACTS `storage.ufs` |
| UFS rails (BDTS) | vcc L17A, vccq L6A, vccq2 S4A; PHY L5A / L9A | BDTS |
| UFS problem | error burst within about 3 s of boot at a hibern8 exit with clock gating; clean if `clkgate_enable=0` and runtime PM `on` from 0.7 s, both can be restored later; auto-hibern8 alone is clean; root cause open | FACTS `storage.ufs`; DAH open 2 |
| microSD | `sdhci@8804000`: vmmc L9C (2.7 V), vqmmc L6C, 4-bit, card detect TLMM 14 active high with pull-up, TLMM 75 driven high (redriver power), SDR104 | FACTS `storage.microsd`; DDTS |
| microSD after kexec | not re-detected | DAH open 6 |

The board DTS still has `mmc@8804000` disabled without supplies; DDTS has
the working node (DAB "Open after this run").

## 15. Buttons

| Key | Hardware | Linux | Source |
| --- | --- | --- | --- |
| Power | PM8150 PON `pon_pwrkey` | `pm8941-pwrkey` events; screen toggle by `tb-powerkey` | BDTS; PB §6 |
| Volume Up | PM8150 GPIO 6, active low | `gpio-keys`, `KEY_VOLUMEUP` | BDTS; FACTS `input.keys` |
| Volume Down | PM8150 PON `pon_resin` | resin key | BDTS; PB status table |
| Combos | Power + VolDown reboot; Power + VolUp fastboot | bootloader | FACTS `input.keys` |

## 16. Porting checklist

### What exists in source form (portable across kernels with rebase work)

| Item | Form | Source |
| --- | --- | --- |
| Board DTS | `sm8250-lenovo-tb371fc.dts` (CI-anchored; lags behind what boots) | BDTS; DAH open 3 |
| Diagnostic DTS layers | `mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-*-6.12.dts` (display, UFS, touch, keyboard, audio, platform, PS5169) | BP; DAH |
| Kernel patches | 0002-0039 in `mainline-port/backports/linux-6.12/` | BP |
| Out-of-tree drivers | KTZ8866 backlight, PS5169 mux, S5K4H7, HI-1339, GT9772, CTN730 protocol header | `mainline-port/drivers/` |
| Downstream imports | TFA98xx codec (patch 0003 + round11 compat) | ASP |
| Kernel config | `mainline-port/tb371fc-arch.config`; CI recipe `scripts/research/build/icc_kernel_bundle.json` | ASP; PEN |

Non-upstream kernel APIs that a new kernel must carry again: the
`drm_panel_set_refresh()` / `drm_panel_lock_refresh()` /
`drm_panel.refresh_modes` additions of 0038, and the panel-follower use in
0036 (PB §6, §10).

### What exists only as DTB edit scripts (not portable as is)

These operate on the decompiled DTB of one specific image, with hard-coded
phandles or text anchors. They must be turned into DTS source before any
other kernel or DT base can use them (HM open 5; SPK docstring; MEDIA
header).

| Change | Script or record | Notes |
| --- | --- | --- |
| Three always-on rails for the keyboard cover | described in PB §2 (image `kb1`); no script in the repo | |
| Speakers, TDM, card | `scripts/research/r39/dtb_enable_speakers.py` | input must be the mic-capture DTB |
| Touch `panel = <&panel>` phandle | DTB edit in r40; no script in the repo | needed by 0036 |
| Flash LED controller | DTB edit in r42; no script in the repo | |
| Venus, camcc, CCI, camss, sensors, rails | `scripts/research/r47/dtb_media.py` | phandles `0xd4` (camcc) and `0x3c` (tlmm) are those of the r42 DTB |
| r49 rear rotation 90, front 624 MHz | DTB edit; values are in MEDIA | |
| REFGEN regulator | in the platform diag DTS since r37 | H16; GD |

### Redo per distribution

- Everything under `rootfs/peripherals-overlay/` (systemd units, udev rules
  and hwdb, modprobe.d, PipeWire/WirePlumber files, UCM, scripts). On a
  non-systemd distribution the units must be rewritten for its init.
- The audio module loader works around a read-only module tmpfs filled by
  this initramfs; on a normal distribution with a writable
  `/lib/modules`, ship the modules normally and keep only the load order
  (PB §4.3).
- `/etc/environment` `MUTTER_DEBUG_USE_KMS_MODIFIERS=0` for GNOME (GD).
- Packages: `alsa-ucm-conf`, `libcanberra-pulse`, `ffmpeg`/`libavcodec61`,
  `gstreamer1.0-libav`, `gstreamer1.0-plugins-bad`, `v4l-utils`,
  `libcamera-tools`, `gstreamer1.0-libcamera` (PB §4.8).
- The initramfs that loop-mounts `root.img` from the SD card is not in this
  repository's overlay (H16; see Gaps).

### Redo per kernel version

- Rebase BP patches 0002-0039 and the TFA98xx import.
- Move the DTB edits above into DTS source.
- Reserve TLMM 28-31 only; drop `<40 4>` (DAB).
- Avoid `fw_devlink=permissive` (DDTS).
- Rebuild and sign all modules with the same key as the Image (PB §9).
- Re-check: Adreno SQE rejection of the tablet's own file (FACTS `gpu.a650`),
  UFS early-boot errors (FACTS `storage.ufs`), DSC fixes 0010-0012 (Linux
  7.1 already counts DSC interfaces, per 0010's description).

### Redo per OS (XNU, Windows on ARM)

- The hardware tables in sections 1-15 apply unchanged.
- Entry: v2 boot image in `recovery_a`, EL1 only, no PAuth, watchdog pet
  within about 35 s, boot framebuffer at `0x9c000000`
  (FACTS `boot.abl-entry`, `cpu.boot-core-id`, `cpu.firmware-interfaces`,
  `display.bootloader-framebuffer`).
- Reserved GPIOs 28-31, RAM map without `0x80000000` base
  (FACTS `tlmm.reserved`, `mem.ram-map`).
- The display rate switch must keep one DSI clock and change only porches,
  and send `B3` per rate; the pen needs 120 Hz (PB §10).
- The touch firmware must be downloaded again after every panel reset
  (PB §6).
- Other OS-specific records: `docs/WINDOWS_PORT.md`; the UniXNU repository
  (DAH "Other repositories").

## 17. Device-local files

None of these files are in the repository. Never commit them, never copy
them off the device except to the device's own Linux root, and do not paste
their contents anywhere (PB header; HM "What stays off the repo").

| File on Linux | Comes from (stock Android or partition) | How | Source |
| --- | --- | --- | --- |
| `qcom/sm8250/lenovo/tb371fc/{adsp,cdsp,slpi,venus}.mbn` | `modem_a` partition, `image/<name>.mdt` + `.bNN` | joined by `pil-squash.py`; in the boot image (tb371fc-mainline `boot/firmware.txt`, `tools/extract-firmware.sh`) | PB §4.1, §11 |
| `lenovo/tb371fc/tfa98xx.cnt` (DT `firmware-name`) | Android `/vendor/firmware/tfa98xx_QS.cnt` or `tfa98xx_YC.cnt` | the extraction tool picks the unit's build by TLMM 71 (high: QS, fitted on this unit) | PB §4.2; R7 |
| `/usr/lib/firmware/{hi1339,s5k4h7,gt9772}/tb371fc-*.bin`, `/etc/libcamera/ipa/simple/{hi1339,s5k4h7}.yaml` | Android `/vendor/lib64/camera/com.qti.{sensormodule,tuned}.AX6637_*.bin` | `sudo tb-camera-files` on the tablet (`tb371fc-init.bin`: 1984 entries, 7936 bytes) | PB §11; CAMX |
| QCA6390 Bluetooth `htbtfw20.tlv`, `htnv20.bin` (and the 1.0 pair) | stock `bluetooth.img` `image/` | already installed before 2026-12-17 | PB §3; PKG |
| QCA6390 Wi-Fi `ath11k/QCA6390/hw2.0/amss.bin`, `m3.bin`, `regdb.bin`; `board-2.bin` from linux-firmware | stock `NON-HLOS.bin` `image/qca6390/` | `scripts/package-stock-firmware.sh`; do not rename a random `bdwlan.eXX` to `board-2.bin` | PKG; FW |
| `qcom/sm8250/lenovo/tb371fc/a650_zap.mbn` (+ segments); SQE and GMU from linux-firmware | stock vendor firmware | PKG | PKG; FACTS `gpu.a650` |
| `lenovo/tb371fc/novatek_ts_tm_fw_6.bin` (Tianma) or `novatek_ts_fw_boe_6.bin` (BOE) | stock vendor firmware | PKG | PKG; BDTS |
| CDSP and SLPI images (`cdsp.mbn`, `slpi.mbn`) | `NON-HLOS.bin` | PKG; not used by the current image | PKG; BDTS |
| `/etc/tb371fc-bt-address` (mode 600) | the factory Bluetooth address shown in Android device status | type in by hand on the device | PB §3 |
| Saved Wi-Fi profile, relay identity | created on the device | never leave the device | H16 |

Firmware package for offline extraction: Lenovo `TB371_ZUI_16.0.474_Tool.7z`
(Android build `TB371FC_CN_OPEN_USER_Q00028.1_U_ZUI_16.0.474_ST_241129`),
processed by `scripts/package-stock-firmware.sh` (FW). Prefer the owner's own
partitions where the records above say so.

Also device-local and never to be committed: PIN, serial number, camera
serials, CamX `.bin` files (HM "What stays off the repo").

## Gaps (facts not found in the repository)

- The exact kernel command line file and DTB of r49 (only hashes of the
  boot image are recorded, PB "Images of the day").
- `pack.py` (boot image packer) is on the workstation only (DAH).
- The initramfs init that mounts `root.img` is not in the overlay.
- DTB edit scripts for the keyboard rails (kb1), the touch `panel` phandle
  (r40) and the flash LED (r42) are not in the repository.
- Which of the three PM8150A rails feeds the keyboard I2C pull-ups (PB §2).
- Amplifier IRQ lines and supplies (ASP).
- Physical speaker position per TDM slot, confirmed by listening (PB §4.4).
- Proximity sensor: no record at all.
- Exact accel/gyro part (family `icm4x6xx` only) (PINV).
- Wi-Fi PCIe controller: r35 log says PCIe0, MAT says PCIe 1 (PWR; MAT).
- Charge-pump behaviour and JEITA configuration (PWR).
- RTC wall-time offset location (PWR).
- Headset/USB-C audio, USB host, PD and DP Alt Mode: no working record.
- Flash LED current limits from stock: only the r42 Linux values are
  recorded.
