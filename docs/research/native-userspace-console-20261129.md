# Native Linux userspace and interactive console — 2026-11-29

The TB371FC QEMU board reached Fedora 45 root userspace and accepted an
ordinary serial getty/PAM login in the retained `native12` run. The shell
reported UID 1100, the expected native kernel, an ext4 root on the UFS disk,
SELinux Enforcing, a running systemd system, and four active core services.

This is a board-model result. Physical tablet boot, a rendered desktop,
and network connectivity were not exercised by this run.

## Runtime changes

`launch_second_stage.py --interactive-console` exposes a Unix serial socket
inside the launcher's private temporary directory while retaining the complete
`serial.log` through QEMU's chardev logger. The selected endpoint is written to
`serial-console.json`. Default launches retain their existing file-only serial
argument. The paused layout checks, transient root snapshot, owned child cleanup,
and guest authentication are preserved.

For an explicitly bound native development caller, select the same facility
through `run_prepared(..., interactive_console=True)`. The existing development
profile permits a bounded observation of up to 600 seconds. The frozen CLI
profiles retain their existing limits.

The tested boot arguments are versioned in
[`configs/research7-native-userspace-console.cmdline`](../../configs/research7-native-userspace-console.cmdline).
Use that file as the `bootargs` field in a newly prepared native input plan;
the existing preparer passes the plan's string into the bound input manifest.

```python
plan["bootargs"] = Path(
    "configs/research7-native-userspace-console.cmdline"
).read_text().strip()
```

The profile keeps `selinux=1 enforcing=1 module.sig_enforce=1`, the early
policy loader, the tmpfs initramfs handoff, and the native root label. It removes
the diagnostic `systemd.log_target=kmsg systemd.log_level=debug` pair.
In native10, the forced kmsg target produced a real SELinux denial when the
restricted network-generator domain attempted to write `/dev/kmsg`.

The profile also sets `systemd.default_device_timeout_sec=180s`. The actual
Fedora initramfs contains `#DefaultDeviceTimeoutSec=45s` in
`usr/lib/systemd/system.conf`; its systemd binary contains the supported
`systemd.default_device_timeout_sec` option. The 45-second value is the
distribution's compiled default, not a timeout set by this repository's input
preparer. The override is documented by
[systemd's kernel command-line reference](https://www.freedesktop.org/software/systemd/man/latest/kernel-command-line.html).

This corrects a concrete native11 race: its root-device job timed out at about
guest 102.5 seconds, and `/dev/sda` finished attaching at 102.913 seconds.
The UFS probe and disk discovery succeeded, but the already failed mount
dependency did not recover. Native12 used the finite 180-second budget and
completed the full boot. UFS attached at 41.796 seconds in that run; this was
not a forced worst-case delay test.

## Bound inputs

The runtime is CT102's `tb371fc-build-ssd-20261123` container on doesvm.
Kernel release: `6.12.114-tb371fc-research7-rpmh-clock`.

| Role | SHA-256 |
| --- | --- |
| Kernel Image | `932b52845cd593cce0dd5835f43176df074cb10e1224634c63f326368f9eac69` |
| Kernel config | `58e6fe28260aba83236eb5865963fad6f51dfa321414291adae75335f102cbb5` |
| Module signing certificate | `82e040d201bfe1bf6247f64486f7149600c2fe1d78b01a53272b3506e5b19684` |
| Same-build initramfs | `51a76d026b9270dc232177418266b4a7765e06dd29f26920b9e97abf0c9a3a22` |
| Debug UART DTB | `c0df167f539e3f68d7aed019a27ac323109c276c016cf5db6ba67326c0e11e49` |
| QEMU full08 | `a50b7c93a47f860eb3b311bbdbf095df40404f10bf1bfaef52a93db5ec8f4120` |
| Original 4 GiB root image | `9cf1b26647e8821e30cac42fbf5c31d645416dc3debe4adeebf6024d1212f311` |
| Isolated test root, before boot | `c8ee42ff48f66d83a0fe7b90e880248ea52bd73134af08dc3a813d350d496f6a` |

The original inputs remain at:

```text
/work/r7-uart-icc-1248-20261129-01/artifacts/Image
/work/r7-uart-icc-1248-20261129-01/artifacts/kernel.config
/work/r7-uart-icc-1248-20261129-01/artifacts/signing-cert.der
/work/r7-uart-icc-media-1248-20261129-02/initramfs-r7-uart-icc-same-build.img
/work/r7-debug-uart-dtb-1248-20261129-02/board-debug-uart.dtb
/work/qemu-psci-full08-1248-20261129-01/qemu-system-aarch64
/work/r7-uart-icc-media-1248-20261129-02/fedora45-r7-uart-icc-same-build.ext4
```

The native12 runtime snapshot derives from source commit
`ecf3257baddceef534521f011bb0d184d128f54a` with the interactive-console
patch. The launcher bytes match commit
`ab33e0c8c825a7ea5bb5ba4e5b03714caf267955`, which is based on the later
native-console integration `7a9edb3c308cac3e5353c3106e5c8d7cb3ae46dc`;
the launcher's baseline bytes were identical at both bases.

The test used the existing same-build signed modules and media. It did not
reuse an old qualification claim for a new image, repeat the full08 component
gates, or claim a fresh generic-VM qualification.

## Executed launch and console access

The exact one-shot invocation inside the runtime container was:

```sh
python3 -u /work/r7-native-console-11e-20261129-12/run.py \
  --qemu /work/qemu-psci-full08-1248-20261129-01/qemu-system-aarch64 \
  --qemu-sha256 a50b7c93a47f860eb3b311bbdbf095df40404f10bf1bfaef52a93db5ec8f4120 \
  --run-seconds 600
```

That retained runner is SHA-256
`cd2c48b3be43aa7806a302acd3347ca6f82d9bc4326ce3a402ec68d563751121`.
It invokes the paused-layout API with:

```python
launch.run_prepared(
    inputs,
    ROOT / "board-run-01",
    600,
    unchanged=unchanged,
    firmware_profile="linux-native-reference-v2",
    hyp_timer_ppi=10,
    interactive_console=True,
)
```

Its explicit model selection also enables
`psci-extended-state=on,usb-reference=on,geni-i2c-native-se4=on`.
The paused checks read back these properties and the native SE4 topology.
The full executed QEMU argument vector, including all reference model
properties, is retained in
[`native-userspace-console-20261129.command.json`](native-userspace-console-20261129.command.json).
The `-S` argument is intentional: the owning launcher validates loaded memory
and the final FDT before issuing QMP `cont`.

For a new run, prepare a fresh owned directory with the bound inputs and the
versioned cmdline; the launcher deliberately rejects reuse of an existing
output directory. The original native12 directory is a completed observation,
and its socket no longer exists.

While an interactive run is alive, attach from the same container and host
identity using the socket from that run's `serial-console.json`, for example:

```sh
socat STDIO,raw,echo=0 UNIX-CONNECT:/tmp/tb-stage2-EXAMPLE/console.sock
```

Use the actual recorded socket path in place of the example. Normal guest
credentials are required. The launcher does not create an account or change
PAM, password locks, or SELinux policy.

## Actual shell checks

The controlled test provisioned one ordinary account, `tbboot` UID 1100 and
GID 100, on an independent sparse raw copy. Only `/etc/passwd` and
`/etc/shadow` were edited in their existing ext4 extents. Their inode,
mode, owner, and SELinux xattrs were preserved; read-only `e2fsck -fn`
passed. The original root image was not modified, and the guest still used
`snapshot=on`.

The account had no sudo access. A random one-time password was stored only in
a private 0600 file and passed to normal getty/PAM. It is not in this
repository. After the run, the account was locked and the plaintext credential
was removed. The locked disposable image now has SHA-256
`2b12b4d47b951f1aad1c6a09584598adf16a4a7a8d73dc681a69659048a87a38`;
this deliberate post-run change is recorded separately from its boot input.

The authenticated shell returned:

```text
$ id
uid=1100(tbboot) gid=100(users) groups=100(users) context=unconfined_u:unconfined_r:unconfined_t:s0-s0:c0.c1023
$ uname -r
6.12.114-tb371fc-research7-rpmh-clock
$ findmnt -n -o SOURCE,FSTYPE,OPTIONS /
/dev/sda ext4 rw,relatime,seclabel
$ /usr/sbin/getenforce
Enforcing
$ systemctl is-system-running
running
$ systemctl --failed --no-legend --plain
$ systemctl is-active systemd-journald.service systemd-udevd.service systemd-logind.service serial-getty@ttyMSM0.service
active
active
active
active
```

The shell's `/proc/cmdline` readback also contained the retained
`module.sig_enforce=1` and the new 180-second device wait. The ordinary user
context is the image's normal SELinux login mapping; SELinux remained enforcing.

The raw console collector reports `no_failed_units: false` and
`checks-completed-with-limitations`. Preserve that result: it used an
overly strict adjacent-string comparison for `FAILED_BEGIN\nFAILED_END`.
The serial console inserted timestamped kernel audit messages between those
markers: a `kauditd_printk_skb` suppression notice and an audit type 1131
NetworkManager-dispatcher stop record with `res=success`. There were no
failed-unit rows. The separate `is-system-running=running` output and four
`active` responses above are direct shell results. No extra guest run was
started to repair this collector presentation error.

## Retained observation

Native12's QEMU controller ran from 2026-11-29 10:20:08 to 10:21:55
Asia/Shanghai. Its 600 seconds were a maximum observation budget; the owner
requested normal diagnostic cleanup after the shell checks completed.

The controller reported exit 0, no controller errors, no detected fatal
kernel exception or panic, unchanged input identities during the run, and a
reaped QEMU child. QMP quit succeeded; neither terminate nor kill was sent.
The source root hash was also checked unchanged after account retirement.

Files under `/work/r7-native-console-11e-20261129-12`:

- `input-identities.json` and `bootargs-diagnostic.json`: exact inputs and arguments.
- `board-run-01/command.json`: exact QEMU argument vector.
- `board-run-01/serial.log`: complete output, 315378 bytes,
  SHA-256 `73f715903a23f58e5b264145bedd00768302fad10ced324348ef3639b5d966d2`.
- `board-run-01/result.json`: layout/controller ownership and cleanup result.
- `console-session.log` and `console-verification.json`: actual ordinary
  authentication and shell output, including the raw collector mismatch.
- `test-root.json` and `test-account-retired.json`: the limited test-copy
  changes and subsequent credential retirement.

The older native10 original-root boot remains independently retained at
`/work/r7-native-psci-init-1248-20261129-10`. It had already reached the
serial login prompt without modifying the original root. Native11's 45-second
device-timeout failure remains retained at
`/work/r7-native-console-11e-20261129-11`.

The generic launcher intentionally continues to set
`userspace_verified: false`: its result schema is a layout/controller gate.
The userspace conclusion here comes from the separately retained, authenticated
console output. Reaching `graphical.target` is a systemd dependency milestone
and is not evidence of a rendered graphical session.

Validation for the launcher change: the 46 existing launcher regression tests
passed. Real native11 and native12 runs exercised socket creation and full
logging; native12 additionally exercised bidirectional input and normal
authentication.
