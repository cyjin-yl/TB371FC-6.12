# Round 11: Real Linux 6.12.114 ARM64 Cross-Compile, Live QEMU Boot & Signed Driver Load Smoke Test

> **Scope & Safety**: Strictly read-only provenance, zero proprietary firmware blobs or kernel binaries committed to git, zero flashing or physical tablet mutation. Live boot verification ran on system QEMU 10.2.2 `-machine virt` (see [QEMU Machine Scope](#qemu-machine-scope) below). Physical hardware remains untested (`physical_hardware_tested: false`, `boot_slot_flashed: false`).

## Summary

Round 11 executes a full, end-to-end **upstream Linux 6.12.114 LTS ARM64 cross-compile** (`6.12.114-tb371fc-round11`) assembling all 5 TB371FC source files and all 21 patches — including the Round 9 driver fixup patches (`ps5169` LFPS swing + soft-reset, `panel-novatek-nt36523` Tianma 144 Hz + DCS `0xb3` selector stacked on `0022-tianma-off`) and the Round 10 DTS alignment patch — compiles both DTBs cleanly against **real upstream `sm8250.dtsi` + `pm8150*.dtsi`** with **0 warnings**, boots the freshly built `Image` under QEMU ARM64, and live-loads all **5 RSA-SHA512 signed TB371FC kernel modules** via `finit_module()` with **`rc=0`**, **zero taint (`/proc/sys/kernel/tainted == 0`)**, **zero panics/oops/warnings**, and clean PSCI power-down (`reboot: Power down` at `3.132464 s`).

## Two Real Linux 6.12 Backport Bugs Discovered & Patched

Compiling `mainline-port/patches/0003-wip-ASoC-codecs-add-support-for-TFA98xx-based-on-dow.patch` (authored against Linux 6.13+) onto real upstream Linux `6.12.114` surfaced two incompatibilities, fixed cleanly in `mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch`:

1. **`sound/soc/codecs/Makefile` context mismatch**: line 134 of `0003-wip` expects `snd-soc-tas2783-sdw-y := tas2783-sdw.o`, absent in Linux 6.12.114. Apply `0003-wip` with `--exclude=sound/soc/codecs/Makefile` and apply the Round 11 compat patch to wire the 5 `snd-soc-tfa98xx` entries cleanly at lines 300 and 703.
2. **`sound/soc/codecs/tfa98xx-downstream/tfa98xx.c:897` DAPM API rename**: calls Linux 6.13+ `snd_soc_component_to_dapm(tfa98xx->codec)`, failing with an implicit-declaration error on Linux 6.12. Switched to Linux 6.12's `snd_soc_component_get_dapm(tfa98xx->codec)`.

By contrast, both Round 9 driver patches (`ps5169.c`, `panel-novatek-nt36523.c`) and the Round 10 DTS patch compiled cleanly on real upstream Linux 6.12.114 with **0 errors**.

## Cross-Compile Receipt (`6.12.114-tb371fc-round11`)

- **Base archive**: `linux-6.12.114.tar.xz` (`148,721,296` B, SHA-256 `7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3`)
- **Toolchain**: `aarch64-linux-gnu-gcc (GCC) 16.2.1 20260819`, `GNU ld 2.46.1`, `DTC 1.7.0`, `nice -n 10 ionice -c2 -n 7 -j8` on ephemeral RAM-backed `tmpfs` (removed after capture)
- **Total built modules**: `85` `.ko` files (`CONFIG_MODULE_SIG=y`, `CONFIG_MODULE_SIG_ALL=y`, `CONFIG_MODULE_SIG_HASH="sha512"`)

| Artifact | Bytes | Notes | SHA-256 |
|---|---:|---|---|
| `arch/arm64/boot/Image` | 30,670,856 | ARM64 magic `ARMd`, `image_size=0x1ed0000` | `fe25ac405cb475938b2e23e0506daf2402bfa895240cd5b78647c9558901fc93` |
| `arch/arm64/boot/Image.gz` | 16,063,768 | gzip-compressed kernel image | `3058c5b056bb4f461a33ed5551dd4265a7e406ab7e7c3f2e696eee03fada4dbc` |
| `sm8250-lenovo-tb371fc.dtb` | 126,236 | Real upstream `sm8250.dtsi`, 1,055 nodes, 0 warnings | `129bbee33b0c71be120d1d724be6267d0e4f99c07ec9ed951a823ab9241998dc` |
| `sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dtb` | 128,722 | Round 8 + Round 10 patch, 1,068 nodes, 0 warnings | `a7a74ae37545e906cabd53ed8439850a789a35389f5872df816f38a652f28e25` |

### Key TB371FC Modules & Real Upstream DTB OF Modalias Cross-Check

All 5 modules have `depends:` empty (core `TYPEC`, `DRM_AUX_BRIDGE`, `SND_SOC`, `SPI`, `I2C`, `BACKLIGHT`, `DRM_MIPI_DSI` built-in), identical `vermagic` (`6.12.114-tb371fc-round11 SMP preempt mod_unload modversions aarch64`), and exact `of:N*T*C...` modalias matches against nodes in the compiled `128,722`-byte `sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dtb`:

| Module | Unsigned B | Signed (RSA-SHA512) B | Matched DTB Compatible & Node(s) | Live `finit_module()` |
|---|---:|---:|---|---|
| `ps5169` | 22,800 | 23,521 | `lenovo,tb371fc-ps5169`, `parade,ps5169` → `/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28` (`@1c` absent) | `rc=0` (12,288 B Live) |
| `panel_novatek_nt36523` | 127,072 | 127,793 | `lenovo,tb371fc-tianma-nt36532` → `/soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0` | `rc=0` (53,248 B Live) |
| `tb371fc_ktz8866` | 13,032 | 13,753 | `lenovo,tb371fc-ktz8866` → `i2c@994000/backlight@11`, `i2c@a8c000/backlight@11` | `rc=0` (12,288 B Live) |
| `nt36523_ts` | 81,256 | 81,977 | `novatek,NVT-ts-spi` → `/soc@0/geniqup@8c0000/spi@880000/touchscreen@0` (IRQ `[68, 1]`, `171x274 mm`) | `rc=0` (45,056 B Live) |
| `snd_soc_tfa98xx` | 239,176 | 239,897 | `nxp,tfa9894` → `i2c@884000/amplifier@{34,35,36,37}` (slots `0,3,2,1`) | `rc=0` (126,976 B Live) |

Companion nodes also verified present in the real upstream compiled DTB:
- `nxp,ctn730` → `/soc@0/geniqup@9c0000/i2c@984000/pen-charger@28`
- `qcom,smb1396` → `/soc@0/geniqup@8c0000/i2c@888000/pmic@34`
- `richwave,rtc6226` → `/soc@0/geniqup@8c0000/i2c@884000/fm-radio@64`
- Camera regulator floors verified lowered: `vreg_l13a=2800000 uV`, `vreg_l7c=2800000 uV`, `vreg_l2c=1100000 uV`.

## Live QEMU Boot & `finit_module()` Smoke Test

Full sanitized 310-line serial log: `docs/research/2026-12-08/evidence/round11-qemu-boot-serial.log` (`18,829` B, SHA-256 `bc8469b4dc9bcb6fd666a260cd8556cafc83bf0e30e07df91a577ae752185360`).
Freestanding static ARM64 PID 1 source: `scripts/research/system-kernel/research7-rpmh-clock/round11-qemu-modload-init.c` (SHA-256 `f26508667b5e07fb97a814f723a18279438e0a206bcefac237bbdd81f85217ea`).

- **Unsigned module run**: all 5 loaded `rc=0`, expected `tainted=8192` (`TAINT_UNSIGNED_MODULE`), clean power-down (`rc=0`).
- **RSA-SHA512 signed module run**: all 5 verified against the compiled-in kernel X.509 certificate, loaded `rc=0`, printed `TFA98XX driver version v6.7.14`, reported `/proc/sys/kernel/tainted == 0`, emitted `TB371FC_R11_EL0_READY`, and executed clean PSCI `reboot: Power down` at `3.132464 s`. Zero `Kernel panic`, `Oops:`, `BUG:`, `Call trace:`, or `WARNING:` lines.

### QEMU Machine Scope

The host's custom `-M tb371fc` prebuilt QEMU binary resides in a separate uid-100000 mode-`0700` directory that returns `Permission denied`. That access boundary was strictly respected without any bypass attempt. Consistent with `scripts/research/build/smoke_qemu.py`, live kernel execution ran on system QEMU 10.2.2 `-machine virt -accel tcg -cpu max -smp 2 -m 1024`, validating real ARM64 kernel boot, SMP bring-up, EL0 syscall execution, compiled-in X.509 RSA-SHA512 module verification, and live `finit_module()` registration of all 5 TB371FC drivers.

## Android `boot` Image v2 Dry-Run (`mkbootimg`)

Packed `Image.gz` (`16,063,768` B) + signed smoke `initramfs` (`127,698` B) + real upstream `sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dtb` (`128,722` B) using stock `boot_a` v2 header parameters (`pagesize=4096`, `header_version=2`, `header_size=1660`, `kernel_offset=0x00008000`, `ramdisk_offset=0x01000000`, `tags_offset=0x00000100`, `dtb_offset=0x01f00000`):

- **Signed-initrd dry-run `boot.img`**: **`16,330,752` B** (`16.22%` of the 96 MiB = `100,663,296` B `boot_a` partition), magic `ANDROID!`, SHA-256 `9ef3abcfdc6c1d4d4d647d21ff5e1ec16b194e8910fc7db823d23b4769e3222f` (**unflashed, uncommitted, removed after verification**).

## Files Added (Strictly Add-Only)

- `mainline-port/patches/round11/0001-asoc-tfa98xx-linux-6.12-compat.patch`
- `docs/research/2026-12-08/evidence/round11-qemu-boot-serial.log`
- `docs/research/2026-12-08/README-round11-linux612-build-qemu-smoke.md`
- `scripts/research/system-kernel/research7-rpmh-clock/round11-qemu-modload-init.c`
- `scripts/research/system-kernel/research7-rpmh-clock/tb371fc_round11_linux612_build_qemu_smoke_contract.json`
- `scripts/research/system-kernel/research7-rpmh-clock/round11_build_qemu_smoke_validators.py`
- `scripts/research/system-kernel/research7-rpmh-clock/test_round11_build_qemu_smoke_contract.py`
- `.github/workflows/round11-linux612-build-qemu-smoke.yml`

## Verification

```bash
python3 -B scripts/research/system-kernel/research7-rpmh-clock/test_round11_build_qemu_smoke_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round11_build_qemu_smoke_contract.py -v
python3 -B -O scripts/research/system-kernel/research7-rpmh-clock/test_round11_build_qemu_smoke_contract.py --verify-git-add-only
```
