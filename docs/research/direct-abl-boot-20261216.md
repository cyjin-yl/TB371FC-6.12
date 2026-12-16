# Direct ABL boot of Linux 6.12 from `recovery_a` — hardware log, 2026-12-16

This is a running log of one evening of attended hardware work on a retail
TB371FC with the bootloader unlocked. It records what was done, what was
seen, and what was only inferred. Entries marked **observed** were read from
the device or reported by the person at the device; entries marked
**inferred** have no direct evidence yet.

No firmware, partition image, serial number or credential is stored here.

## Result so far

- **Observed:** the unmodified CI kernel `6.12.114-tb371fc-icc1` (Image
  SHA-256 prefix `3b7344bc`), packed as an Android boot v2 image and written to
  `recovery_a`, is started directly by the stock ABL. A photograph of the panel
  shows the kernel log on the firmware framebuffer console up to
  `[    1.787340] Demotion targets for Node 0: null`. Earlier lines in the same
  photograph include one `---[ end trace 0000000000000000 ]---` and
  `pmic-spmi 0-0b: probe with driver pmic-spmi failed with error -5`.
- **Observed:** the device then resets by itself and returns to Android.
- **Not yet known:** what stops the boot after 1.79 s. No panic text has been
  captured.

This is the first record in this repository of 6.12 reaching late initcalls on
hardware without the V56 4.19 first stage and kexec. None of the entry shims,
relocation wrappers or load-address overrides from the earlier
`direct-recovery` scripts were used.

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
| r10 | r9 with `smp2p-adsp`, `smp2p-cdsp`, `smp2p-slpi` disabled | Back in Android after 56 s; no USB gadget. Panel not yet reported. |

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
- The USB serial gadget in r1/r2 could not have appeared: the HS PHY driver is
  a module that was never loaded and the controller was in OTG role-switch
  mode.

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
- A 30 s window is too short to rely on a person photographing the panel. Any
  diagnostic image should leave its evidence somewhere a later boot can read.
