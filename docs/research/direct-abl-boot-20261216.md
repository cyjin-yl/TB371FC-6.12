# Direct ABL boot of Linux 6.12 from `recovery_a` — hardware log, 2026-12-16

> Current state, restore steps and open problems: see the handoff note
> [`direct-abl-handoff-20261217.md`](direct-abl-handoff-20261217.md).

This is a running log of one evening of attended hardware work on a retail
TB371FC with the bootloader unlocked. It records what was done, what was
seen, and what was only inferred. Entries marked **observed** were read from
the device or reported by the person at the device; entries marked
**inferred** have no direct evidence yet.

No firmware, partition image, serial number or credential is stored here.

## Result

**Observed, 2026-12-16 23:47 local:** the unmodified CI kernel
`6.12.114-tb371fc-icc1` (Image SHA-256 prefix `3b7344bc`), packed as an
Android boot v2 image and written to `recovery_a`, was started directly by the
stock ABL and reached userspace on the tablet.

- `Run /init as init process` at 3.63 s; the diagnostic init printed its
  marker at 3.67 s.
- The USB gadget enumerated on the host as `1d6b:0104`, product
  `TB371FC Linux 6.12 diagnostic`, `bcdDevice 6.12`, with a CDC-ACM port. A
  root shell on that port answered `uname -a` with
  `6.12.114-tb371fc-icc1 … aarch64`.
- With init holding `/dev/watchdog` open and writing to it every 2 s, the
  system was still running at 141 s uptime. Earlier images reset after about
  35 s.
- `MemTotal` 7,749,688 kB; one CPU online (`maxcpus=1`).

This is the first record in this repository of 6.12 reaching userspace on
hardware without the V56 4.19 first stage and kexec. None of the entry shims,
relocation wrappers or load-address overrides from the earlier
`direct-recovery` scripts were used.

### What was wrong

**The boot hung hard in the TLMM probe.** `pinctrl@f100000` registered its
GPIO chip and the machine stopped with interrupts off: no panic, no RCU stall
report. The board DTS reserved only GPIO 40–43. Adding GPIO 28–31
(`gpio-reserved-ranges = <28 4>, <40 4>;`, the pair used by the SM8250 MTP)
let the probe finish. **Inferred:** GPIO 28–31 are owned by TrustZone on this
board, and reading their registers from the non-secure world stalls the bus.
The stock device tree carries no reserved-GPIO property on its `kona-pinctrl`
node, so the list could not be read from Android.

The earlier `r124-tlmm-disabled` work in this repository avoided the same hang
by disabling TLMM altogether.

**The reset after about 35 s was a watchdog, not a panic.** It came at the same
time whatever `panic=` was set to, and it stopped once userspace fed
`/dev/watchdog`. **Inferred:** the bootloader leaves the APSS watchdog armed.

### Board DTS follow-up (not changed yet)

`mainline-port/.../sm8250-lenovo-tb371fc.dts` still carries
`gpio-reserved-ranges = <40 4>;`. Two things are known about it:

- GPIO 28–31 must be added (this run).
- GPIO 40–43 are the touch controller's SPI pins (`qup14`), which stock
  Android drives from the non-secure world. The existing
  `pon_pshold_dtb_closure` contract already treats `<40 4>` as a stale donor
  value and deletes it in its derived DTB, because it makes
  `880000.spi` fail with `pin-40 … -EINVAL`.

So the expected final value is `<28 4>` alone. **Observed in r18:** the board
boots to userspace with `<28 4>` only. The DTS is SHA-anchored by several CI
contract validators, so the edit has to land together with the anchor updates.

### Open after this run

- The panel went black as the remaining probes ran, with the system alive.
  **Observed in r16 over the shell:** `18200000.rsc:power-controller` and the
  MM interconnect had `state_synced=1`, and `mmcx` was off; TLMM had no claimed
  pins and no GPIO-controlled regulator exists in the DT. **Cause (inferred
  from that):** `sync_state()` dropped the bootloader's MMCX and bus votes,
  because nothing in the DT consumes them while `mdss` is disabled. r17 holds
  them with a consumer that never probes. **Observed in r18 (two photographs):**
  the panel stays lit with a readable 16x32 console through boot and afterwards,
  showing the init heartbeat and the later `adreno 3d00000.gpu: Adding to iommu
  group 5` line.
- The board DTB's own `chosen` bootargs contain `fw_devlink=permissive`. r8
  removed only the copy on the image command line, so r8 did not test what its
  row says. With permissive mode no consumer can delay `sync_state()`.
- `psci: [Firmware Bug]: failed to set PC mode: -3`, and
  `[Firmware Bug]: Kernel image misaligned at boot` are both printed; neither
  stops the boot.
- `qcom-rpmh-regulator …regulators-2: smps1: could not find RPMh address for
  resource smpf1`: the PM8009 regulator block does not probe.
- ramoops registers and takes the console, but every record header read at
  boot is invalid, which matches the finding below that RAM content does not
  survive a reset here.
- microSD: solved on the diagnostic DT in r23 (see "microSD on hardware");
  the board DTS still has `mmc@8804000` disabled with no supplies,
  card-detect or pin states, so the change has to be carried into it.
- `pmic-spmi 0-0b` fails to probe with `-5` after
  `pmic_arb_wait_for_done: 0xa 0x104: transaction failed (0x3) reg: 0x9708`
  and a `WARNING` at `drivers/spmi/spmi-pmic-arb.c:321`.
- `qnoc-sm8250` `sync_state()` is pending on the two disabled-consumer PMUs.

## Device state and rules

- Slot `_a` active; slot B is marked unbootable. Bootloader unlocked, critical
  partitions still locked, secure boot on.
- Only `recovery_a` is written. `abl`, `xbl`, `tz`, `hyp`, `devcfg`, `modem`,
  `boot`, `super`, `misc` and userdata are not written; the active slot is not
  changed; `flashing unlock_critical` is not used.
- Stock `recovery_a/b`, `boot_a`, `dtbo_a`, `vbmeta_a/b` and `misc` were copied
  and hash-checked in three places before the first write.

## Facts about this ABL (all observed)

- `fastboot boot` is rejected as an unknown command even when unlocked.
- Power + Volume Down forces a reboot. Power + Volume Up enters fastboot.
- `fastboot reboot recovery` and Android's `reboot recovery` write a
  `boot-recovery` bootloader message to `misc`. With a recovery image that
  never clears it, every later boot re-enters recovery. Stock recovery's
  "Reboot system now" clears it.
- A `reboot(RESTART2, "recovery")` system call issued directly from a root
  shell enters recovery **once** and writes nothing to `misc`: the next reset
  boots Android. `tools`-free reproduction: a static program that calls `sync`
  and then `reboot` with magic `0xfee1dead`, `672274793`, `0xA1B2C3D4` and the
  argument string `recovery`.
- An image with header version 2, page size 4096, no recovery DTBO, no AVB
  footer and a single board DTB is accepted for `recovery_a` in the unlocked
  state. The earlier requirement for a matching recovery DTBO and AVB hash
  footer was recorded with the bootloader locked.

## Unattended test cycle

The cycle needs no key presses and no fastboot:

1. From Android root: `dd` the test image to `recovery_a`, read it back and
   compare SHA-256 over the image length.
2. `sync`, then the direct `reboot(…, "recovery")` call above.
3. The test kernel runs. It resets through `panic=<seconds>` or the watchdog.
4. ABL boots Android normally; the remote shell reconnects by itself.

Measured with the tablet's own clock (time of the reboot call against
`now - uptime` after return): 50 s and 57 s from the reboot call to the start
of the Android kernel with `panic=30`.

## Runs

All runs use the same kernel and `console=tty0 rdinit=/init ignore_loglevel
loglevel=7 clk_ignore_unused pd_ignore_unused fw_devlink=permissive`.

| Run | Changes | Observed |
| --- | --- | --- |
| r1 | board DTB as built, `panic=0` | Black panel with backlight for minutes; no USB device on the host. Forced reboot then looped into recovery because fastboot had written the `misc` message. |
| r2 | `panic=10 sysrq_always_enabled` | Repeating reset, timed by hand at about 12 s per cycle. |
| r3 | DT overlay below; `panic=30 maxcpus=1 sysctl.kernel.panic_on_oops=0` | Kernel log visible on the panel up to 1.787 s; reset after roughly 30–40 s; no USB device. |
| r4 | r3 plus `initcall_debug regulator_ignore_unused` | Same reset timing (57 s round trip). Panel not photographed. |
| r5 | r4 with the ramoops region moved to `0xea000000` | Same reset. Region unreadable from Android (see below). |
| r6 | r4 with the ramoops region at `0x1f9000000` | Same reset. Region read 5.7 s into the Android boot: no `DBGC` header, no kernel text. |
| r7 | r3 cmdline with `panic=120`; init feeds `/dev/watchdog`, prints to `tty0`, writes dmesg to the microSD card, reboots after 100 s | Panel stopped at the same 1.787 s line, no userspace marker, back in Android 51 s after the reboot call. |
| r8 | r7 without `fw_devlink=permissive` | Same as r7. |
| r9 | r8 plus `initcall_debug`; simplefb height cut from 1840 to 320 rows | Photograph of the last lines: `calling deferred_probe_initcall+0x0/0xe0 @ 1`, then `probe of smem returned 0 after 558 usecs`, then nothing. |
| r10 | r9 with `smp2p-adsp`, `smp2p-cdsp`, `smp2p-slpi` disabled | Same last line as r9. |
| r11 | r10 with `dma-controller@1dc4000` and `crypto@1dfa000` disabled | Same last line as r9. |
| r12 | r11 without `initcall_debug`, `rcupdate.rcu_cpu_stall_timeout=4`, 800-row console | Stopped at `Demotion targets`; no stall report appeared before the reset. |
| r13 | r12 with the three `geniqup` wrappers disabled | Same reset. |
| r14 | r13 plus `tp_printk trace_event=dev:devres_log,clk:clk_prepare,iommu:attach_device_to_domain`, 320-row console | Trace lines visible but too small to read in a photograph. |
| r15 | r14 with `fbcon=font:TER16x32`, 640-row console, `devres_log` only | Last lines all `devres_log: f100000.pinctrl ADD …`, ending after `devm_pinctrl_dev_release` and one more `devm_kzalloc_release`. |
| r16 | r15 with `gpio-reserved-ranges = <28 4>, <40 4>` and a 1024-row console | **Userspace reached.** USB ACM shell up; panel went black after the log scrolled. |
| r17 | r16 without `fw_devlink=permissive` in the DT `chosen` bootargs, plus an unbound `tb371fc-boot-display-hold` consumer of MMCX and the MM interconnect; full-height console, no tracing | Userspace at 1.86 s, USB shell up. `rpmhpd` and `1740000.interconnect` report `sync_state() pending due to tb371fc-boot-display-hold`. Full 607-line `dmesg` captured over the shell. |
| r18 | r17 without `maxcpus=1`; `smp2p-*`, crypto BAM, crypto engine and the three GENI QUP wrappers re-enabled; `gpio-reserved-ranges = <28 4>` only; `gpu` and `gmu` enabled | Userspace and USB shell up. All 8 CPUs online (`0x51df805e` x4, `0x411fd0d0` x4). The re-enabled groups probe. The DRM and `msm` modules load and `adreno` binds `3d00000.gpu`, but no DRM device appears: the DT lacks `tb371fc,headless-gpu`, which the headless patch requires. |
| r19 | r18 with `tb371fc,headless-gpu` on the GPU node | `msm msm: bound 3d00000.gpu`, `[drm] Initialized msm 1.12.0`, `/dev/dri/card0` and `renderD128` exist. First open of the render node: see "A650 on hardware" below. |
| r20 | r19 with correct GPU firmware in the initramfs, one module load, one open | A650 initialises: `gpu-initialized: 1`, `revision: 650 (6.5.0.2)`, no error in dmesg. |
| r21 | r20 + `mmc@8804000` enabled: `vmmc` L9C, `vqmmc` L6C, `cd-gpios` GPIO 14 active-high, no pin configuration | Controller probes (`mmc0: SDHCI controller … using ADMA 64-bit`), no card. GPIO 14 reads low with the boot-time pull-down, GPIO 75 is an input. |
| r22 | r21 + GPIO 14 pull-up, `cd-gpios` active-low, GPIO 75 hogged output-high | No card; GPIO 14 reads high with the card inserted. Then a runtime `devmem` write to the GPIO 14 TLMM config register was followed by a hung shell and a kernel panic seen on the panel (text not captured). |
| r23 | r22 with `cd-gpios` active-high | `mmc0: new ultra high speed SDR104 SDXC card`, `mmcblk0: p1 p2 p3`; the init script mounted p1 and wrote its log at 2 s. No panic. |
| r24 | r23 + `ufshc@1d84000` and `phy@1d87000` enabled (nothing mounted) | UFS enumerates: SAMSUNG KLUDG4UHGC-B0E1, LUNs 0–5 as `sda`–`sdf` with their partition tables; reads work. The link logs recoverable errors, see "UFS on hardware". |
| r25 | r24 + `reset-gpios = <&tlmm 180 GPIO_ACTIVE_LOW>` on the UFS host | `dev_reset: total cnt=1`, same `pa_err` ×4 / `dl_err` ×3 burst at about 3.2 s. The device reset does not change the link errors. |
| r26 | r24 DT with a **one-off binary edit** of the CI Image (the `hs_rate` word of the `ufshcd_init_host_params()` table, 2 → 1). Throwaway hypothesis check, not a reproducible artifact | `power_info`: `HS_GEAR4`, `HS_RATE_A`. Same `pa_err` ×4 / `dl_err` ×3 burst at 3.27 s; `pa_err: total cnt=32`, `host_reset: total cnt=14` by 186 s. Rate-B is not the cause. |
| r27 | r24 DT, unmodified CI kernel; init writes `clkscale_enable=0` at 1.12 s | Same burst at 3.27 s, so clock scaling is not the cause. Then, at runtime: runtime PM `on` alone → count still rises 1 → 6 over idle/read cycles; adding `clkgate_enable=0` and `auto_hibern8=0` → `link_state ACTIVE`, count stays 6 over five cycles, 1 GiB read from `sda` in 9.8 s and a read after 20 s idle add no error. |
| r28 | r24 DT + `regulator-always-on` on `vreg_l5a_0p88` and `vreg_l9a_1p2` (UFS PHY supplies), default power management | Errors continue (bursts logged at 197, 201, 214, 218, 231 s; reads stall the shell). Keeping the PHY supplies on is not sufficient. |
| r29 | Source-built DT `sm8250-lenovo-tb371fc-direct-abl-display-diag-6.12.dts` (display/input/HWEN profile + r1–r28 findings), UFS off; modules loaded by hand | Boots with `dispcc` and `mdss` enabled; both KTZ8866 halves initialise. `msm-dp-display … failed with error -2` (combo PHY disabled) keeps the MDSS master from binding; no DRM card. |
| r30 | r29 with `&mdss_dp` disabled | DRM binds: `card0`, `card0-DSI-1` `connected`/`enabled` `2944x1840`, DSC PPS logged, `Console: switching to colour frame buffer device 184x57`, `fb0: msmdrmfb`. See "Native display on hardware". |
| r32 | r30 + UFS nodes `okay` | UFS error burst at 2.68 s, error handler stuck; shell blocked on UFS sysfs; self-reboot. |
| r33 | r32 + init sets `clkgate_enable=0`, rpm `on` at 0.69 s | UFS clean for 190 s, also after restoring gating and runtime PM. See "UFS: the errors belong to the first seconds of boot". |
| r34 | r33 + SPI14 touch enabled, stock touch firmware in the initramfs, ordered display/touch module load from the init | Display, touch (4 contacts), Volume Up and UFS all working in one boot. See "Touchscreen and keys on hardware". |

r3 overlay: adds a ramoops region; disables `adsp`, `cdsp`, `slpi`, `gmu`,
`gpu`, `mdss`, `dispcc`, `pcie1`, UFS, six I2C buses, `spi14`, `uart6`, the
PM8150B Type-C and VBUS nodes and the USB3 QMP PHY; forces `usb_1_dwc3` to
high-speed peripheral mode on the HS PHY alone.

### What the runs show

- **Observed:** with `dispcc` and `mdss` enabled (r1, r2) the panel is black
  with the backlight on; with both disabled (r3) the firmware framebuffer keeps
  working and fbcon is readable. **Inferred:** probing `dispcc-sm8250`
  reconfigures the display PLLs that the bootloader left running, which stops
  the pixel clock. A diagnostic image must keep `dispcc` disabled until native
  DSI is ready to take over.
- **Superseded by r7 (kept for the record), inferred from timing only:** the reset time follows `panic=` (none with
  `panic=0`, short with 10, about 30 s longer with 30), which fits a kernel
  panic shortly after the last photographed line rather than an early hang.
  The photograph does not show a panic line, so this is not confirmed.
- **Observed (r7):** the reset comes about 35–40 s after the kernel starts
  whatever `panic=` says, and the kernel never reaches `/init`. This replaces
  the earlier inference of a panic: the boot **hangs** and something resets
  the device. **Inferred:** a watchdog left armed by the bootloader.
- **Observed (r9):** the hang is inside `deferred_probe_initcall`, in the
  device probed after `smem`. Kernel timestamps on the last lines are near
  2.47 s with `initcall_debug`.
- **Observed (r8):** `fw_devlink=permissive` is not the cause.
- fbcon on the full 2944x1840 firmware framebuffer scrolls too slowly for
  `initcall_debug`: the device resets before the log reaches late initcalls.
  Declaring only the top 320 rows in the `simple-framebuffer` node makes the
  console fast enough and keeps the last lines on the panel.
- Guessing the next device from a QEMU boot log of the same kernel was wrong
  three times (r10, r11, r13): the deferred-probe queue on hardware contains
  devices that print nothing in QEMU.
- `tp_printk trace_event=dev:devres_log` names the device being probed without
  rebuilding the kernel. This kernel has `CONFIG_EVENT_TRACING` but no dynamic
  debug, so it was the only probe-start signal available. It floods the ring
  buffer: `dmesg` taken afterwards had lost everything before 1.9 s.
- Use `fbcon=font:TER16x32` on this panel. The default 8x16 font cannot be
  read from a phone photograph.
- The USB serial gadget in r1/r2 could not have appeared: the HS PHY driver is
  a module that was never loaded and the controller was in OTG role-switch
  mode.

## A650 on hardware (r19 and r20, all observed over the USB shell)

The DRM stack and `msm.ko` were loaded by hand from the initramfs; the GPU is
powered only when the render node is first opened.

1. **Stock SQE is rejected.** With the tablet's own `a650_sqe.fw` (31,632
   bytes, second word `0x016dd093`):
   `a650 SQE ucode is too old. Have version 93 need at least 95`.
2. **linux-firmware SQE passes the check.** `qcom/a650_sqe.fw` from
   linux-firmware (31,964 bytes, second word `0x016dd112`, SHA-256 prefix
   `c863ceac`) was copied in over the shell. linux-firmware's `a650_gmu.bin` is
   byte-identical to the tablet's (SHA-256 prefix `df79fa84`).
3. **The zap shader needs its split segments.** The driver asked for
   `a650_zap.b02`; the single `a650_zap.mbn` assembled earlier was only a copy
   of the `.mdt` (same hash). With the tablet's `.mdt`, `.b00`, `.b01`, `.b02`
   next to it, the zap load raised no error.
4. **After `rmmod msm` + `insmod`, the GMU stops answering (r19).** The third
   attempt in r19 was made after unloading and reloading `msm.ko`:
   `Message HFI_H2F_MSG_GX_BW_PERF_VOTE id 5 timed out waiting for response`,
   then `Timeout waiting for GMU OOB set GPU_SET: 0x0`,
   `gpu hw init failed: -110`, and on the way down a `WARNING`
   `gpu_gx_gdsc status stuck at 'on'` from `gdsc_toggle_logic`.
   The second r19 attempt, before any reload, had already passed this point: it
   failed later, at the missing `a650_zap.b02`, with no HFI timeout logged.
5. **On a clean boot the A650 initialises (r20, 2026-12-17 00:18).** r20 is
   r19 with the firmware placed correctly in the initramfs from the start
   (linux-firmware SQE and GMU, the tablet's zap as `.mbn` copy of the `.mdt`
   plus `.b00`–`.b02`), modules loaded once, render node opened once:
   - dmesg shows only the two `loaded qcom/a650_*.` lines, no error;
   - `/sys/kernel/debug/dri/0/gpu`: `gpu-initialized: 1`,
     `revision: 650 (6.5.0.2)`, `rbbm-status: 0x00000000`, ring 0
     `rptr: 11`, `wptr: 11`; the GMU log and HFI queues hold data;
   - devfreq: `cur_freq` 305000000, available
     `305000000 400000000 441600000 490000000 525000000 587000000 670000000`;
   - after the open is closed, `gpu_gx_gdsc` and `gpu_cx_gdsc` are `off-0`
     with no "stuck" warning.

So the r19 timeout was a state left by the failed attempt and the module
reload, not a board problem. **Inferred, not tested:** which of the two (the
failed zap attempt or the reload) leaves the GMU in that state.

6. **The GPU executes submitted commands (r20, 00:21).** A 66 KB static
   nolibc program (built in the cloud container, sent over the USB shell as
   base64, SHA-256 prefix `cd04e2ad`) opens `renderD128`, reads parameters,
   and three times submits a buffer of eight `CP_NOP` packets with
   `DRM_IOCTL_MSM_GEM_SUBMIT`, then waits with `DRM_IOCTL_MSM_WAIT_FENCE`:

   ```text
   gpu_id 650 chip_id 0x6050002 gmem 0x120000 max_freq 670000000 nr_rings 3 faults 0
   submit 0 fence 1 wait rc 0 errno 0
   submit 1 fence 2 wait rc 0 errno 0
   submit 2 fence 3 wait rc 0 errno 0
   faults after 0
   RESULT PASS
   ```

   The ring advanced (`rptr`/`wptr` 11 → 129, retired fence +3) and dmesg
   stayed clean. **Not tested yet:** actual rendering (no Mesa in the
   diagnostic initramfs) and display scan-out (`mdss`/`dispcc` stay disabled).

The stock device tree (read from `/sys/firmware/fdt` on Android, SHA-256
prefix `5114262a`) gives `vdd-supply`/`vddcx-supply` of the KGSL node as the
two GPU GDSCs (`qcom,gdsc@3d9100c`, `qcom,gdsc@3d9106c`), so the mainline
"dummy regulator" lines are expected. The live command DB has `CN0` at
`0x50074` and `SN11` at `0x500a4`; mainline `a650_build_bw_table()` hardcodes
`0x500a4` as its CNOC address. That did not prevent initialisation here.

Ruled out: missing command-DB resources. `/sys/kernel/debug/cmd-db` on the
running system lists `gfx.lvl`, `cx.lvl`, `mx.lvl`, `mmcx.lvl`, `MC0`, `SH0`,
`CN0`, `MM0`–`MM3`, `SN0`–`SN12`, `vrm.gfx` and `vrm.mmcx`.

`rmmod msm` works in the headless configuration, but the `msm` platform device
it created is left behind, so the next `insmod` warns about a duplicate sysfs
name and continues.

Captured logs are on the test host under `r19-capture/` (`dmesg-all.txt`,
SHA-256 prefix `f1ac1f2e`) and `r20-capture/`. They are not in the repository.

## microSD on hardware (r21–r23, observed)

Stock device tree, `sdhci@8804000`: `vdd-supply` PM8150A L9 (2.704–2.96 V),
`vdd-io-supply` PM8150A L6 (1.8–2.96 V), `cd-gpios = <tlmm 14 0>`,
`pwr-gpios = <tlmm 75 0>`, 4-bit bus. PM8150A is `pm8150l` (`…c` regulators)
in the mainline tree.

What works in r23, as decompiled-DTS edits on the diagnostic DT:

```dts
&sdhc_2 {
	status = "okay";
	vmmc-supply = <&vreg_l9c_2p7>;
	vqmmc-supply = <&vreg_l6c_2p9>;
	bus-width = <4>;
	cd-gpios = <&tlmm 14 GPIO_ACTIVE_HIGH>;
	pinctrl-names = "default";
	pinctrl-0 = <&sd_cd_state>;	/* gpio14, function gpio, bias-pull-up */
	no-sdio;
	no-mmc;
};
/* in &tlmm */
sd-pwr-hog { gpio-hog; gpios = <75 GPIO_ACTIVE_HIGH>; output-high; };
```

- The card-detect line follows its pull with a card inserted (low with
  pull-down, high with pull-up), so it needs the pull-up and is active-high.
- **Not isolated:** whether the GPIO 75 hog is required. r21 had neither the
  hog nor a working card detect, so the two were never tested apart.
- No `sd-uhs-*` property was set and the card still came up as SDR104.
- Do not poke TLMM config registers through `/dev/mem` on a running system:
  the one attempt (r22) ended in a panic. Whether the write itself or the
  card-detect edge it caused was at fault was not determined; r23 detects the
  card through the normal path without a panic.

With the card working, the diagnostic init writes `dmesg` to
`tb371fc-log/` on the card's first partition, which gives a log that survives
a reset.

## UFS on hardware (r24, observed; read-only)

The board DTS supplies were compared with the stock device tree before
enabling anything and match it: `vcc` PM8150 L17 (2.496–3.008 V), `vccq`
PM8150 L6 (1.2 V), `vccq2` PM8150 S4 (1.8–1.92 V), PHY `vdda-phy` PM8150 L5
(0.88 V), `vdda-pll` PM8150 L9 (1.2 V). The board DTS has no `reset-gpios`
on the host controller. Nothing on UFS was mounted or written.

- 0.90 s `scsi host0: ufshcd`; 0.93–1.01 s three well-known LUNs and
  `0:0:0:0`–`0:0:0:5` as `SAMSUNG KLUDG4UHGC-B0E1 rev 1001`; by 1.18 s
  `sda` (15 partitions), `sdb` (2), `sdc` (2), `sdd` (4), `sde` (40+),
  `sdf` (9). `/proc/partitions` has 103 lines.
- `power_info/rate` reads `HS_RATE_B`.
- Reading 64 MiB from `sda` (offset 1 GiB) and 64 MiB from `sde` completes.
- **Link errors, recovered each time.** At 3.2–3.8 s and again at 44 s (on the
  first read after idle) `ufshcd_err_handler` runs:
  `saved_err 0x4 saved_uic_err 0x42`, `pa_err 0x80000010` ×4,
  `dl_err 0x80008008 / 0x80008000 / 0x80000001`, five outstanding requests
  completed with `OCS invalid from controller`, then
  `ufshcd_err_handler finished; HBA state operational`. `hibern8_exit_cnt=3`
  at the first dump. Six handler runs were logged in the first 45 s.

- **It does not settle.** Left running, the same boot reached
  `host_reset: total cnt=18` and `task_abort: total cnt=14` by 286 s. A read
  of the host's `auto_hibern8` sysfs attribute blocked the USB shell for about
  a minute while the error handler was running; a later 4 KiB read from `sdd`
  was part of the same stall.
- After `reboot -f` stock Android booted normally from slot `_a`.

### What stock Android does on the same hardware (observed, 2026-12-17)

Read as root from `/sys/devices/platform/soc/1d84000.ufshc` after the r24
and r25 runs:

- `qcom/power_mode` while reading 1.5 GiB from `sda` (1.0 GiB/s):
  `Gear[4,4], Lane[2,2], PWR[FAST MODE,FAST MODE], Rate-A` (7 of 8 samples);
  idle: `Gear[1,1] … Rate-A`.
- `qcom/err_count`: `pa_err_cnt_total: 0`, `dl_err_cnt_total: 0`,
  `dme_err_cnt: 0`.
- `attributes/reference_clock_frequency` `0x0` (19.2 MHz, the stock DT has
  `dev-ref-clk-freq = <0>`), `attributes/boot_lun_enabled` `0x1`,
  `auto_hibern8` 1000, clock gating and scaling on, devfreq 37.5/300 MHz.

Mainline reports `power_info/rate` `HS_RATE_B`. `ufshcd_init_host_params()`
sets `hs_rate = PA_HS_MODE_B` and 6.12 `ufs-qcom` has no device-tree way to
change it. **Hypothesis tested and rejected (r26):** with the link at
HS-G4 Rate-A the same error burst appears at the same time. r26 changed the
rate by editing one word of the CI Image on the test host; that image is a
throwaway and nothing is built on it. Any kernel change that is kept goes
through a source patch and the CI kernel bundle.

Also observed in r26: writing `0` to `clkgate_enable` and `auto_hibern8` at
runtime does not stop the errors; `power_info/link_state` still reads
`HIBERN8` between reads (runtime PM suspends the link), so this did not
isolate hibern8 exit as the trigger.

Side note for microSD: the repository already carries
`mainline-port/patches/0014-mmc-sdhci-msm-add-redriver-power-gpio.patch`;
GPIO 75 (`pwr-gpios` in the stock DT) is that redriver supply. r23 drove it
with a plain GPIO hog instead.

**Where this stands (observed):** the link is clean as long as it never
enters hibern8 (r27: clock gating off, auto-hibern8 off, runtime PM `on`);
with any of the three left enabled the error bursts return. Rejected as
causes: HS Rate-B (r26), the missing device reset (r25), clock scaling (r27),
PHY supplies being switched off (r28). In r27 `vreg_l5a_0p88` already had a
second consumer (the USB HS PHY) and `vreg_l9a_1p2` had only the UFS PHY.

**Open:** why hibern8 entry/exit breaks the link on this board. Next step is
a source comparison of the hibern8 path against the vendor `ufs-qcom` driver
(PHY power-down, device reference-clock gating, `PA_Hibern8Time` /
`PA_TActivate` handling for this Samsung part); any resulting kernel change
goes through a source patch and the CI bundle. Until then a root filesystem
on UFS would need the three knobs above turned off from early userspace. Do
not read the UFS host's sysfs attributes from the only shell while the error
handler is running; it blocks for about a minute.

### UFS: the errors belong to the first seconds of boot (r32–r33, observed)

Both runs use the r30 kernel and initramfs and the display-diag DT with
`&ufs_mem_hc` / `&ufs_mem_phy` set back to `okay` (`r32.dtb`). The source form is
`mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-direct-abl-ufs-diag-6.12.dts`
(added after the runs; the hardware DTB was built from the same three
statements without the `model` override).

**r32** (no knob changes). From the dmesg the init saved to the microSD:
LUN scan at 0.44–0.47 s, then at 2.68 s
`ufshcd_err_handler started; HBA state eh_non_fatal; saved_err = 4;
saved_uic_err = 64`, `pa_err` 0x80000010 ×4 (2.682–2.778 s), `dl_err`
0x80008008 / 0x80008000 / 0x80000001, `Clk gate=1`,
`last_hibern8_exit_tstamp at 2777548 us, hibern8_exit_cnt=3`. A second
`ufshcd_err_handler started` at 3.03 s has no matching `finished` up to the
last saved line (73 s). Writing the UFS sysfs knobs from the shell after that
blocked the shell; the init's 100 s timer rebooted the tablet.

**r33** = r32 plus three lines at the top of the init, run at 0.69 s:
`echo 0 > …/1d84000.ufshc/clkgate_enable; echo on > …/power/control`
(`auto_hibern8` left at its default 150000 µs).

| Phase (same boot) | Settings | Load | Result |
| --- | --- | --- | --- |
| 0.7–114 s | clkgate 0, rpm `on`, AH8 150 ms | 4 × 256 MiB reads of `sda` with 2 s idle gaps (same sha256 prefix each time) | 0 `err_handler`, 0 `pa_err`; debugfs `stats`: all error counters 0, incl. "Auto-hibernate errors" |
| 124–147 s | clkgate **1** (delay 150 ms), rpm `on` | idle 4 s + read, then 3 × (3 s idle + 4 MiB read) | 0 errors |
| 147–190 s | clkgate 1, rpm **`auto`** | 8 s idle + read, then 5 × (5 s idle, `runtime_status` = `suspended` each time, 4 MiB read) | 0 errors; `runtime_suspended_time` rose 12987 → 29411 ms |

What this establishes:

- Auto-hibern8 on its own is clean on this board.
- After the early window, clock gating and runtime suspend/resume with the
  default settings are also clean, for the ~65 s they were exercised.
- The failure in r32 (and the first burst in r24–r28) happens within the
  first ~3 s, at a hibern8 exit with clock gating active. Holding gating and
  runtime PM off from 0.69 s avoids it.

This narrows but does not explain the cause, and it corrects the earlier
statement in this section that the link is clean *only* with gating,
auto-hibern8 and runtime PM all off. Not yet separated: whether it is the
first PHY power cycle after the bootloader hand-over, gating racing the
initial LUN scan / power-mode change, or something that settles later in
boot (the later bursts in r24–r28 were not re-examined against this).

A source comparison with a vendor msm-4.19 kona tree (LineageOS
`android_kernel_xiaomi_sm8250`, a proxy — not Lenovo's tree) and with current
upstream found, on the gate/ungate path: mainline 6.12
`phy-qcom-qmp-ufs.c` maps `power_off`/`power_on` to the full
`qmp_ufs_disable`/`qmp_ufs_enable` (SW reset, SerDes stop, full table
reprogramming, PCS ready poll), called from `ufs-qcom` on every gate and
runtime suspend, while the vendor driver only toggles the power-down control
and calibrates once, and newer upstream has split `power_on` from
`calibrate` the same way. That difference is verified in source; that it
causes the early failure here is **not** demonstrated — the r33 table shows
the 6.12 gate path working repeatedly once past early boot.

## Native display on hardware (r29–r30, observed over the USB shell)

The device tree is built from source for these runs:
`mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-direct-abl-display-diag-6.12.dts`
(on top of the retained `display-hwen-test-6.12` chain and the base DTS with
`0016-dts-tb371fc-linux-6.12-compat.patch`), compiled with the kernel's own
`dtc`. The kernel and modules are the unmodified CI bundle. The stock command
line names the fitted panel as
`mdss_dsi_panel_spinel_tianma_nt36532_dsc_3k_video`, which is the Tianma
variant the display profile selects.

r30, modules loaded by hand in this order: `drm_panel_orientation_quirks`,
`drm`, `drm_kms_helper`, `drm_display_helper`, `drm_dp_aux_bus`, `drm_exec`,
`gpu-sched`, `mdt_loader`, `aux-bridge`, `aux-hpd-bridge`, `tb371fc-ktz8866`,
`panel-novatek-nt36523`, `msm`:

- `tb371fc-ktz8866 5-0011: initialized primary TB371FC backlight half`,
  `11-0011: initialized secondary …`; `/sys/class/backlight/tb371fc-panel-backlight`
  reads brightness 1200 of 2047, `bl_power` 0.
- `msm_dpu … bound ae94000.dsi`, `bound ae96000.dsi`, `bound 3d00000.gpu`,
  `dpu hardware revision:0x60000000`.
- Between 9.96 s and 10.02 s: ten `arm-smmu … Unhandled context fault` at
  `iova=0x9c0xxxxx` (the boot splash buffer, SIDs 0x820/0xc20) and seven
  `dsi_err_worker: status=4`. None after 10.02 s.
- 11.5 s `TB371FC mainline DSC PPS` dump; 11.79 s `Console: switching to
  colour frame buffer device 184x57`; `fb0` is `msmdrmfb`, 2944×1840.
- `card0-DSI-1`: `connected`, `enabled`, first mode `2944x1840`.
- The GPU submit test from r20 passes on the same boot (`RESULT PASS`,
  faults 0), now with the GPU bound through the MDSS master rather than the
  headless path.

### What the panel shows (operator observation, r30)

1. After the first modeset (`insmod msm`, fbcon takeover) the operator
   reported the panel **completely black**, although the kernel reported the
   connector `enabled`, the backlight at 2047/2047 (`bl_power 0`) and both
   KTZ8866 halves programmed. State read at that point: TLMM 33/54/77/78 and
   reset GPIO69 driving high, `vreg_l14a_1p8` enabled for `ae94000.dsi.0`,
   KTZ8866 `5-0011` registers `04:00 05:96` (other registers as after the
   later cycle), a burst of `dsi_err_worker: status=4` and transient SMMU
   faults (SIDs 0x820/0xc20) only around the modeset.
2. One blank/unblank cycle from the shell
   (`echo 4 > /sys/class/graphics/fb0/blank; sleep 2; echo 0 > …/blank`)
   re-ran the panel disable/enable path (DSC PPS logged again, another
   `dsi_err_worker: status=4` burst). After it the operator reported the text
   console visible again. `/proc/fb` lists only `0 msmdrmfb` (simplefb is
   gone), `crtc-0` is active with mode `2944x1840` 120 Hz (clock 858540), and
   a marker line written to `/dev/tty0` afterwards
   (`MSM DRM NATIVE CONSOLE R30 MARK-7731`) was confirmed visible by the
   operator. KTZ8866 `5-0011` then read `04:07 05:ff`.

So on the direct-ABL path the native DPU → DSI (DSC) → NT36532 pipeline does
display a picture, but **the first enable after probe leaves the panel dark
and a second enable is needed**. Not yet explained. Candidates, none tested:
the handover from the bootloader-lit panel/simplefb state (first enable runs
against a panel that is already on), panel reset/power sequencing on first
prepare, or the backlight brightness registers (`04/05` differed between the
two states: `00/96` dark, `07/ff` lit — the dark state may simply be a
backlight value that was never applied to the chip).

### GPU rendering to the panel (r30, kmscube, observed)

Userspace was an Alpine 3.21 aarch64 root (`apk.static --arch aarch64`:
`mesa-dri-gallium`, `mesa-egl`, `mesa-gbm`, `mesa-gles`, `kmscube`, `libdrm`;
Mesa 24.2.8) built on the workstation, sent as an 86 MB tarball over the USB
ACM shell into tmpfs (`stty raw; head -c N > /run/a.tgz`, sha256 checked on
the tablet), unpacked and entered with `chroot`. Nothing was written to UFS or
the card for this.

- `kmscube -c 300`: EGL 1.5, `OpenGL ES 3.2 Mesa 24.2.8`, renderer `FD650`,
  exit status 0.
- `kmscube -c 2400`: `Rendered 2399 frames in 19.991759 sec (119.999444 fps)`,
  exit status 0; the DPU interrupt count rose 64 → 2496 over the run. The
  operator saw the rotating cube and described it as smooth.
- No GPU fault, hang or GMU message in `dmesg` during either run. Highest
  thermal zone afterwards 39.3 °C.
- `/sys/kernel/debug/dri/0/gpu`: `gpu-initialized: 1`, `revision: 650
  (6.5.0.2)`.

The only SMMU context faults of the boot are at 9.96–9.98 s (the first
modeset), at `iova 0x9c000000…` from SIDs 0x820/0xc20. 0x9c000000 is the
bootloader framebuffer address used by the simplefb node, so these are
consistent with the DPU still scanning out the bootloader's buffer at the
moment the IOMMU domain is attached (inferred from the address; not otherwise
verified). This hand-over is also the leading candidate for the dark first
enable above.

## Touchscreen and keys on hardware (r34, observed)

r34 = r33 with `&spi14` and `&touchscreen` set to `okay`, the two stock
firmware files `novatek_ts_tm_fw_6.bin` / `novatek_ts_fw_boe_6.bin` (245,760
bytes each, copied from the tablet's own `/vendor/firmware` into the test
initramfs under `lenovo/tb371fc/`; not in this repository), and an init that
loads the display modules in the r30 order, runs one blank/unblank cycle and
then loads `nt36523_ts.ko`.

- `spi14.0` binds `NVT-ts-spi`; `Update firmware success! <212855 us>` for
  `lenovo/tb371fc/novatek_ts_tm_fw_6.bin`; `fw_ver = 0x1A, fw_type = 0x01,
  x_num=60, y_num=40`, `PID=6068`. Inputs `NVTCapacitiveTouchScreen` and
  `NVTCapacitivePen` registered at 9.7 s.
- With the operator touching and dragging for 25 s: 2738 events on the touch
  node (65,712 bytes), `msmgpio 68` interrupt count 1213, `ABS_MT_SLOT` up to
  3 (four contacts), `ABS_MT_POSITION_X` 3563–12568, `ABS_MT_POSITION_Y`
  9460–25338 (driver super-resolution units), 15 `BTN_TOUCH` transitions.
- `gpio-keys` (PMIC GPIO, `spmi-gpio 5`): Volume Up delivers `KEY_VOLUMEUP`
  (115) press and release. Volume Down produced no event on this node (it is
  not described in the diagnostic DT). The pen node saw no event; no pen was
  used.
- Same boot: native display up from the init, UFS error count 0.

Earlier in the evening, loading all 32 modules in arbitrary order on r33 (msm
before the panel and backlight drivers, plus venus, qcrypto and the rest)
ended with `panel-novatek-nt36523 … failed to initialize panel: -110`. The
ordered load used here does not show it. Which module or ordering causes the
timeout was not isolated.

## kexec from the direct-ABL kernel (r30, observed)

The CI kernel has `CONFIG_KEXEC=y` and `CONFIG_KEXEC_FILE=y`, and
`/sys/kernel/kexec_loaded` exists. ABL has no `fastboot boot`, so kexec is the
only RAM-only way to start another payload. Tool: `kexec-tools` 2.0.30 from
Alpine 3.21 aarch64 (with its musl loader, `liblzma.so.5`, `libz.so.1`), sent
over the ACM shell together with the same CI `Image`, the r30 initramfs and
`r30.dtb`. No partition was written.

Attempt 1 (after the display/GPU tests, msm DRM loaded, governor `schedutil`):

```
kexec_core: Starting new kernel
psci: CPU1 killed (polled 0 ms)   … CPU2–CPU6 likewise
Failed to offline CPU7 - error=-16
kernel BUG at kernel/cpu.c:1564!
pc : smp_shutdown_nonboot_cpus+0xfc/0x120
```

The `kexec` process died and the old kernel kept running on CPU0/CPU7 with
devices already shut down. A later write to the cpufreq governor files in
that state hung the only shell; the operator force-rebooted
(Power+VolDown). Lesson: after a failed `kexec -e` the system is not
reusable — reboot, do not continue experiments on it.

Attempt 2 (fresh r30 boot, no DRM modules):

- With `schedutil` there are 3 `sugov` kthreads. Offlining CPU7 alone
  succeeds; the failure above only occurs when CPU7 is the last non-boot CPU
  to go.
- `echo performance > …/policy*/scaling_governor` (0 `sugov` threads left),
  then `kexec -l Image --initrd … --dtb r30.dtb --command-line "… tb371fc.kexec=1"`
  and `kexec -e`.
- The second kernel came up: `/proc/cmdline` carries `tb371fc.kexec=1`,
  `CPU: All CPU(s) started at EL1`, CPUs `0-7` online, simplefb registered at
  0x9c000000, USB ACM gadget re-enumerated on the workstation.
- Difference seen in the kexec'd kernel: `/dev/mmcblk0p1` was absent (microSD
  not re-detected). Not investigated.

Inference, not verified in source: the `-EBUSY` is the SCHED_DEADLINE
bandwidth check refusing to take down the last CPU that still carries a
`sugov` deadline kthread. The observed fact is only that switching all
policies to `performance` first makes `kexec -e` succeed.

## Reading memory from stock Android without `/dev/mem`

The stock 4.19 kernel has no `/dev/mem`, `/proc/kcore`, pstore, kexec or
unsigned module loading, so a log left in RAM by a failed test kernel cannot
be read in the usual ways. It does have `CONFIG_BPF_SYSCALL` and
`CONFIG_BPF_EVENTS`.

- **Observed:** a root process can load a tracepoint BPF program on
  `raw_syscalls/sys_enter` that calls `bpf_probe_read()` into an array map, and
  read any address in the kernel linear map 4 KiB at a time. The linear address
  is `phys - memstart_addr + 0xffffffc000000000`; `memstart_addr` is randomised
  per boot and is read through the same program after setting
  `kptr_restrict` to 0. It builds on the tablet with Termux `clang`.
- **Observed:** regions that Android marks `no-map` are outside the linear map
  and cannot be read this way.
- **Observed:** `cont_splash_region` at `0x9c000000` is returned to the page
  allocator after Android's display starts; 3–4 minutes after boot it holds
  ordinary Android data. `/proc/iomem` still lists it as reserved. It is not a
  safe place for a log that must survive into Android.
- **Observed:** about 230 s after boot, 1 MiB at `0xea000000` (inside a 348 MiB
  reserved range that matches the reusable CMA regions) read as all zero while
  sampled areas elsewhere held data; `CmaFree` was 291 of 356 MiB.

- **Correction:** the "all zero" reading at `0xea000000` was a failed read.
  On 4.19 `bpf_probe_read()` zero-fills the buffer when it faults, and the
  first version of the loop discarded the error. `0xea000000` is not in the
  linear map. Always check the helper's return value.
- **Observed:** throughput is about 0.4 MiB/s when piped through `tr` and
  `grep` on the tablet, so scanning all of RAM during boot is not practical.

### RAM does not carry a log across a reset here

- **Observed (r6):** a Magisk `service.d` hook read the 4 MiB ramoops region
  5.7 s after the Android kernel started. It held no `DBGC` signature and no
  printable kernel text.
- **Observed (control, no test kernel involved):** sixteen 64 KiB blocks spread
  over `0xa0000000`–`0x27f000000` were hashed, Android was rebooted normally,
  and the same blocks were hashed again 6 s into the next boot. All sixteen
  differed. Several kept nearly the same count of non-zero bytes.
- **Conclusion:** on this unit, memory that a later Android boot can read does
  not keep its content across a reset. Whether firmware clears it or Android
  rewrites it that early was not separated, and it does not matter for the
  purpose: ramoops read back from stock Android is not a usable log channel.
  It stays useful only if a *6.12* boot reads the previous 6.12 boot's record.

Remaining channels for a boot that dies before userspace: the panel (a
photograph), or a second 6.12 boot that reaches userspace and reads pstore.
Once userspace runs, write the log to the microSD card or the USB gadget.

## Pitfalls met tonight

- ZUI's security centre disables the Termux:Boot receiver after abnormal
  boots; the remote shell then has to be started by hand. Allowing auto-start
  for Termux:Boot in ZUI and re-enabling the component restores it.
- Waiting with fixed sleeps wastes minutes per cycle. Block on
  `adb wait-for-device` and on the hook's output file instead.
- The host's ModemManager opens a new `ttyACM` port and types at it. Stop it
  before using the shell, and turn echo off on the target.
- A 30 s window is too short to rely on a person photographing the panel. Any
  diagnostic image should leave its evidence somewhere a later boot can read.
