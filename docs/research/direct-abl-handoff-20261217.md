# Direct-ABL hardware work — handoff, 2026-12-17 (Asia/Shanghai)

State at the end of the attended session that started on 2026-12-16. The
full log, run by run, is
[`direct-abl-boot-20261216.md`](direct-abl-boot-20261216.md); the
kernel-independent facts are in
[`../evidence/2026-12-16-direct-abl-hardware-facts.json`](../evidence/2026-12-16-direct-abl-hardware-facts.json).
Everything below is observed unless marked otherwise.

## The tablet right now

> **Superseded on 2026-12-16 20:17 UTC.** According to the other operator's
> handoff (not re-checked from this session, which did not touch the tablet
> afterwards), `recovery_a` was rewritten with a Wi-Fi candidate image
> (19,230,720 bytes, SHA-256 prefix `fc43e21e`, TB371FC-6.12 PR #157), after
> a full-partition backup of the r34 state. The r34 description below is the
> state this session left; check the partition before relying on either.

- **`recovery_a` holds the r34 test image, not stock recovery.** SHA-256 over
  the first 17,608,704 bytes:
  `67e28329440f62a18325a8148f58f4c4d8c3331e01c0abebcd80c460721b1adc`. The
  owner asked to keep testing and not to restore yet.
- Android (`boot_a`, `super`, userdata), the bootloader chain, `misc` and the
  slot state are untouched. A normal power-on boots Android. Recovery is only
  entered when asked for.
- When the session ended the tablet was running r34 with `/run/stay` set (it
  will not reboot by itself). Power + Volume Down forces a reboot into
  Android.
- UFS was only ever read. Nothing was mounted or written on it from 6.12.

### Restoring stock recovery (do this before calling the work finished)

From Android, as root (the relay shell has root; `adb shell su` does not):

```sh
dd if=/data/local/tmp/tb371fc-bak-20261216/recovery_a.img \
   of=/dev/block/by-name/recovery_a bs=1M && sync
sha256sum /dev/block/by-name/recovery_a    # compare with the backup's hash
```

The verified backup hash of stock `recovery_a` starts `94649360`. The same
backups are on the microSD (`tb371fc-backup-20261216/`) and on the
workstation (`~/tb371fc-fastboot-20261216/partition-backup/`). Compare the
whole-partition hash against the backup file's own hash, not against a
truncated read.

## What works on hardware under Linux 6.12.114 (direct ABL boot)

| Area | State | Run |
| --- | --- | --- |
| Boot to userspace, 8 CPUs, USB ACM shell, watchdog | works | r16–r18 |
| microSD (SDR104), logs persisted to the card | works | r23 |
| Adreno 650 init, NOP submissions, kmscube at 120 fps on the panel | works | r20, r30 |
| Native DPU → DSI (DSC) → NT36532 panel, both KTZ8866 backlights | picture after a second enable | r30, r34 |
| UFS enumeration and reads | clean with the early-boot workaround | r33, r34 |
| Touch (NT36532 on SPI14, stock firmware), Volume Up key | works | r34 |
| kexec into a second kernel or bare-metal payload | works after dropping `schedutil` | r30 |

## Open problems, in the order worth attacking

1. **Dark first panel enable.** Kernel says enabled, panel is black until one
   blank/unblank. Untested candidates: hand-over from the bootloader-lit
   panel (SMMU faults at `iova 0x9c000000` at the same moment), or backlight
   registers `04/05` not written on the first enable.
2. **UFS early-boot link errors.** Only within ~3 s of boot, at a hibern8
   exit with clock gating active; avoided by `clkgate_enable=0` and runtime
   PM `on` from the first lines of the init, and both can be restored later
   without errors. Root cause open. A source comparison is recorded; it does
   not yet explain why only early boot fails. Any kernel change must be a
   source patch built by CI, not a patched binary.
3. **Board DTS still differs from what boots.** The diagnostic DTs carry
   `gpio-reserved-ranges = <28 4>`, no `fw_devlink=permissive`, the microSD
   node and many nodes disabled. The SHA-anchored board DTS is unchanged;
   moving the findings into it needs the CI anchors updated in the same
   change.
4. **Module load order.** Loading all 32 modules in arbitrary order gave
   `failed to initialize panel: -110`; the ordered load does not. Not
   isolated.
5. Not yet brought up in the direct-ABL DT: the buses and devices the
   diagnostic DT disables (ADSP/CDSP/SLPI, PCIe/Wi-Fi, I2C 1/3/4/13/15/19,
   Type-C/PD, USB3 PHY, audio amplifiers, charger/fuel gauge, cameras),
   Volume Down, pen events, `pmic-spmi 0-0b` and the PM8009 regulators.
6. microSD is not re-detected in a kexec'd kernel.

## How to resume a test cycle

Tools and inputs live on the workstation in `~/tb371fc-612-test/` (not in
this repository): `pack.py`, the CI kernel `Image.gz` (run 49087115373,
`6.12.114-tb371fc-icc1`), the initramfs tree `root/`, `init.rNN`, DTBs and
images `tb371fc-612-diag-recovery-rNN.img`, the Alpine/Mesa root (`alp/`),
kexec payloads (`kxs/`, `kxp/`) and the entry probe build (`probe/`).

1. Build a DTB from the source-form DTS in
   `mainline-port/backports/linux-6.12/` (`…-direct-abl-display-diag-6.12.dts`,
   `…-direct-abl-ufs-diag-6.12.dts`, `…-direct-abl-touch-diag-6.12.dts` = r34)
   with `cpp` + the kernel `dtc`. The hardware DTBs were built from the same
   statements without the `model` overrides.
2. Pack with `pack.py pack --kernel Image.gz --ramdisk … --dtb …` and the
   command line in the log.
3. `adb push` to `/data/local/tmp/`, then from the root relay shell `dd` to
   `recovery_a`, read back and compare SHA-256, then
   `/data/local/tmp/rb-recovery`.
4. Talk to the kernel on the workstation's `/dev/ttyACM0`; `touch /run/stay`
   within 100 s or the init reboots to Android.

RAM-only alternative once a 6.12 shell is up: send files over the ACM shell
(`stty raw -echo; head -c N > file`), switch every cpufreq policy to
`performance`, then `kexec -l … ; kexec -e`.

## Pitfalls added in this session

- After a failed `kexec -e` the old kernel is half shut down. Do not keep
  experimenting on it; force a reboot.
- A kexec into a DT with UFS enabled, without the early-boot UFS workaround
  in the init, left the tablet unresponsive and needed a forced reboot.
- Anything that reads or writes UFS sysfs while its error handler is stuck
  blocks the only shell.
- On the workstation, redirecting to `/dev/ttyACM0` while the device is
  absent creates a regular file with that name and the real node never
  appears. Check with `ls -l` (must start with `c`); move the file away and
  `mknod` from `/sys/class/tty/ttyACM0/dev`.
- Closing the ACM tty while the tablet is not reading blocks for the tty
  drain time; a hung helper holds the port for later commands.
- `head -c N` on the tablet keeps swallowing later commands if fewer than N
  bytes arrive. Send exact sizes and compare the hash before going on.
- Do not poke TLMM configuration through `/dev/mem` (panic, r22).

## Other repositories

- UniXNU-tb371fc PR #167: physical kexec entry probe
  (`scripts/route_a_tb371fc_hw_entry_probe/`), its readings
  (`docs/evidence/tb371fc-kexec-entry-probe-20261216.json`) and the reference
  to the shared facts. No XNU code has run on the tablet. A hardware loader
  and a kernel build were in progress when this was written; their state is
  recorded in that repository.
- qemu-tb371fc: reference to the shared facts in the cross-project hardware
  contract, no model change. PR #244 was closed by the owner and the same
  commit is carried by PR #245 (branch `docs/hardware-facts-20261216`).
