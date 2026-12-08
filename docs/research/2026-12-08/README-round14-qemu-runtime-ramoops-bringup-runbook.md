# Round 14 — Live QEMU ARM64 `finit_module()`/`delete_module()` Runtime Verification (12 Signed Modules), `ramoops` & Peripheral Closure, and Non-Destructive Bring-Up Runbook

**Date:** 2026-12-08  
**Target:** Lenovo TB371FC (`SM8250 / kona`, Linux `6.12.114` `arm64`)  
**Provenance:** Real upstream Linux `6.12.114` ARM64 cross-compile + live QEMU 10.2.2 `-M virt` boot on ephemeral `tmpfs` (deleted immediately after capture) + strictly read-only stock DT peripheral/memory-map analysis. Zero physical tablet writes, zero flashing, zero proprietary blobs or host/PII strings committed.

---

## 1. Live QEMU ARM64 Runtime Load & Reverse-Unload Verification (12 RSA-SHA512 Signed Modules)

Built real upstream Linux `6.12.114-tb371fc-round14` (`tb371fc@builder`, `CONFIG_MODULE_SIG_ALL=y`, `CONFIG_MODULE_SIG_SHA512=y`, `CONFIG_PSTORE_RAM=y`) with `Image` (`6,914,056` B, SHA-256 `94a584ec50b229b72486e1542f3082735e6ba74681ddefb9b4385c3025549f54`) and `Image.gz` (`2,749,812` B, SHA-256 `9e27d8be7d147d077d1dc32703e09ad581dc63ea4e954ef65d37de18b56f9fcd`).

Booted under system QEMU `-machine virt -accel tcg -cpu max -smp 2 -m 1024` with freestanding ARM64 PID 1 [`round14-qemu-modload-init.c`](../../../scripts/research/system-kernel/research7-rpmh-clock/round14-qemu-modload-init.c) and signed `initramfs` (`205,993` B, SHA-256 `7bfb77cdd7df8d51513f41f61a9ff20d5aaa1161f5a30e5087caa18b1e8dfbc9`):

- **Full 167-line sanitized serial log:** [`docs/research/2026-12-08/evidence/round14-qemu-boot-serial.log`](./evidence/round14-qemu-boot-serial.log) (`9,773` B, SHA-256 `da770a25447c6cd73b5d2ff80bfed89444684e71268926074212d997ece39d08`)
- **Compiled-in X.509 certificate loaded:** `2f0aeaa8a440bf2a33434e8dfa85651a9adfc155`
- **All 12 RSA-SHA512 signed modules loaded via `finit_module()` (`rc=0`)**, verified live in `/proc/modules` with **`/proc/sys/kernel/tainted == 0`** (`TFA98XX driver version v6.7.14`), then **all 12 cleanly unloaded in reverse dependency order via `delete_module()` (`rc=0`)**, leaving `/proc/modules` empty and **`/proc/sys/kernel/tainted == 0`**, followed by clean PSCI `reboot: Power down` at `0.986467 s` (zero panics, oopses, or warnings).

| Module | Role | Signed Bytes | RSA-SHA512 SHA-256 | `finit_module` / `delete_module` |
| --- | --- | ---: | --- | --- |
| `aux-bridge.ko` | upstream helper | `12,145` | `ed474dea5dfbb85e6a117c71ecd96c1dd13d5efb6c9d849b3514c03382d2452c` | `rc=0` / `rc=0` |
| `drm_display_helper.ko` | upstream helper | `222,457` | `5d9b41fdc91ce310d5e5bfc44ee7ed79e672c2bbb050409b7f2cfdb52d5fe48d` | `rc=0` / `rc=0` |
| `v4l2-cci.ko` | upstream helper | `9,537` | `d8061f7eeb3104ccd11cdf8c100637cfdcc8719a38e74f54ca1b4e95af6f8b81` | `rc=0` / `rc=0` |
| `ps5169.ko` | TB371FC Retimer (R9) | `21,889` | `36a9f83b8884c1c6b0a123f2e08a3fb5dd6e5354444eaefb38f232407ea8b74a` | `rc=0` / `rc=0` |
| `panel-novatek-nt36523.ko` | TB371FC 144 Hz Panel (R9) | `126,457` | `b280308e6e20e8e49ba213c82d933988dd545ad0224c55ca2e3d57ded0cf6e56` | `rc=0` / `rc=0` |
| `tb371fc-ktz8866.ko` | TB371FC Dual Backlight | `13,041` | `571cb45542adfc61b6c6fa28391940766adf50762c38232d473717cfa259c840` | `rc=0` / `rc=0` |
| `nt36523_ts.ko` | TB371FC Touch+Stylus PSY (R12+R13) | `80,745` | `3a45e3818b8e5f203f149b53758bc83f3a4d73ef74e0f05577c723f65b0ceb03` | `rc=0` / `rc=0` |
| `snd-soc-tfa98xx.ko` | TB371FC Quad Amp (R11) | `191,713` | `f9e5ce17f4990ccda1b2b4eee79e58cec00e3eb253a28b0aac9ea2e965e7e5b7` | `rc=0` / `rc=0` |
| `ctn730-wlc.ko` | TB371FC WLC Charger PSY (R12+R13) | `18,417` | `5414d468062112abec830b21e40b248d8f1baa721bd68a32c8a0cec66892fc13` | `rc=0` / `rc=0` |
| `gt9772.ko` | TB371FC Rear VCM (R13) | `14,121` | `a3fc973ceaf421bbcf623e0a8c7685aa0b8202ceb7d5073a7153944dbb91b04b` | `rc=0` / `rc=0` |
| `hi1339.ko` | TB371FC Front Sensor Probe (R13) | `16,937` | `a221e04a94f406111a149a2d0f17e01aa52dc39e0c45e28118f114a88a115af4` | `rc=0` / `rc=0` |
| `s5k4h7.ko` | TB371FC Rear Main Sensor (R13 6.12 fix) | `25,681` | `895d0415872d40672d40153fd7da5efeb46598eaa222f902cc594fec8572f92a` | `rc=0` / `rc=0` |

### Real Linux 6.12 Kconfig Bug Caught & Patched
Building `DRM_PANEL_NOVATEK_NT36523=m` in a lean Linux `6.12.114` config surfaced `ERROR: modpost: "drm_dsc_pps_payload_pack" [panel-novatek-nt36523.ko] undefined!` because Linux 6.12 gates `drm_dsc_helper.o` on `CONFIG_DRM_DISPLAY_DP_HELPER`. Fixed strictly add-only in [`mainline-port/patches/round14/0001-drm-panel-nt36523-select-drm-display-dp-helper.patch`](../../../mainline-port/patches/round14/0001-drm-panel-nt36523-select-drm-display-dp-helper.patch).

---

## 2. Read-Only Stock Peripheral & Memory-Map Closure (`sm8250-lenovo-tb371fc-round14-bringup-6.12.dts`)

Compiled cleanly against real upstream Linux `6.12.114` (`132,162` B, `1,087` nodes, `0` warnings, SHA-256 `96ce49ad7256a7243f39be9ff6d2c5cc76b10a18fcb7aaf0708f37fa56b4d8d7`):

1. **Collision-Free `ramoops@b0100000` + `boot-log@b0000000` Reservation**:
   - Stock Android has no `/sys/fs/pstore` and reserves `boot_log_region@0` (`0xb0000000`, `512 KiB`, `no-map`), which would collide with Xiaomi SM8250's upstream `ramoops@b0000000`.
   - Round 14 reserves stock `boot-log@b0000000` (`512 KiB`) + `dfps-data@9e300000` (`4 KiB`) and places `ramoops@b0100000` (`0xb0100000..0xb04fffff`, `4 MiB`, `console-size = 2 MiB`, `record-size = 64 KiB`, `ftrace-size = 128 KiB`, `pmsg-size = 256 KiB`, `ecc-size = 16`, `no-map`) inside verified free Bank-0 System RAM (`0xb0080000..0xbbafefff`).
2. **PM8150L Rear Dual-Channel Flash LED (`&pm8150l_flash` @ `0xd300`)**:
   - Stock `qcom,qpnp-flash-led-v2` has **2 active channels** (`led-0` + `led-1`, ch 2 disabled) with **torch max `500 mA`** (default `300 mA` — fixing Round 12 placeholder's `1000 mA`!) and **flash max `1500 mA`** (`1280 ms` max duration).
3. **USB-C / PD / 4-Lane DP Alt-Mode Alignment**:
   - Fixed base DTS's over-advertised 60 W `PDO_VAR(5000, 12000, 5000)` to exact stock `pm8150b@2/qcom,usb-pdphy@1700` `qcom,default-sink-caps`: **3 fixed PDOs (`5V/3A`, `9V/3A`, `12V/2.25A` = 27 W max)**.
   - Confirmed live FSA4480 SBU/DP-AUX switch at **`8-0042` on `&i2c19` (`i2c@894000`)** (`qcom,dp-aux-switch` phandle) + `qcom,usbplug-cc-gpio = TLMM 65`, and opened `&mdss_dp_out` to 4 lanes (`<0 1 2 3>`).
4. **Hall Sensor, Wakeup Sources & Goodix Fingerprint**:
   - Confirmed `isentek,OCH8801-0` (`3-0018` on `&i2c9`, `hall,irq-gpio = TLMM 158`, `hall,bias-ratio = 90`, unbound in stock) and `gpio-keys/vol_up` (PM8150 GPIO 6, `KEY_VOLUMEUP`, `gpio-key,wakeup = 1`); added `wakeup-source` to both.
   - Confirmed **Goodix fingerprint SPI is TZ/QSEE-owned** (only `spi@880000` / `novatek@0` exists in Linux SPI), while Linux carries the companion power/GPIO node (`IRQ = TLMM 23`, `RST = TLMM 85`, `vdd = L11C` `3.104..3.304 V`).
   - Wired `rear_vcm_gt9772: actuator@c` (`giantec,gt9772`, `vreg_l7c_2p9`) on `&cci0_i2c0` and linked `lens-focus = <&rear_vcm_gt9772>` on `camera@10`.

---

## 3. Non-Destructive Bring-Up Preflight Tool & Turnkey Runbook

- **Preflight CLI:** [`mainline-port/scripts/tb371fc-bringup-preflight.py`](../../../mainline-port/scripts/tb371fc-bringup-preflight.py) — read-only auditor that verifies candidate Android boot v2 images (`pack-tb371fc-boot-v2.py` offsets + AOSP SHA-1 ID + pure-Python FDT verification of `ramoops@b0100000`, `pm8150l_flash` current caps, 27 W fixed USB-PD PDOs, `giantec,gt9772`), verifies local stock A-slot SHA-256 backups, and rejects any destructive `fastboot flash` / `dd of=/dev/` command.
- **End-to-End Dry-Run Boot v2 Preflight Receipt:** `3,100,672` B (`3.08%` of `boot_a`, SHA-256 `63e54528072b3d2abddddf66003625aea77911db8a81f4387643de2ec84eed4b`, `aosp_id_sha1_matches=true`, `ramoops_collision_free=true`, `non_destructive_only=true`, `flashed=false`, deleted after audit).
- **Turnkey Runbook:** [`docs/research/2026-12-08/tb371fc-non-destructive-bringup-runbook.md`](./tb371fc-non-destructive-bringup-runbook.md).

---

## 4. Explicit Non-Claims (Anti-Overclaim Guard)

- Physical TB371FC was **not** flashed, modified, or booted (`device_flashed_or_modified = false`, `booted_on_physical_tb371fc = false`, `fastboot_boot_executed_on_hardware = false`).
- `ramoops@b0100000` warm-reboot persistence has **not** yet been exercised on physical hardware (`ramoops_verified_on_physical_warm_reboot = false`).
- Live kernel boot ran on system QEMU `-machine virt` (`qemu_custom_tb371fc_machine_used = false`), verifying real ARM64 kernel bring-up, X.509 RSA-SHA512 signature enforcement, and all 12 `finit_module()`/`delete_module()` module lifecycles.
- Zero proprietary firmware blobs, kernel binaries, serial numbers, MAC addresses, or host paths are committed.
