# TB371FC GNOME power button source candidate (UTC)

This is a source-only pair. Source baseline: GNOME Control Center 48.4 and
GNOME Settings Daemon 48.1. Debian trixie's package pages currently list
1:48.4-1~deb13u1 and 48.1-1 respectively; verify installed package versions
and apply each patch after Debian's patch series before claiming they match
the tablet. Apply/install the two components together. Do not change logind
inhibitor ownership or add a second evdev listener.

Only the exact lenovo,tb371fc DT compatible gets the restricted row and
runtime behavior. Without verified same-boot evidence, no key action is
performed and only Nothing is shown. A stale upstream Interactive,
Hibernate, or unavailable Suspend setting maps to Nothing in the row,
without silently changing the setting. Existing AC/battery idle delay,
suspend, power profiles and backlight behavior are not modified.
The row will recalculate availability on reopening. At key time GSD
rechecks the proof, selected mem_sleep state, and standard logind support.
Blank is intentionally not enabled: separate Mutter/display wake state
and actual TB371FC panel recovery cannot be inferred from GSD accelerator
delivery or duplicated with a timer. Because blank is absent, a wake key
cannot reblank through this patch.

## Evidence and privilege

The versioned proof is a *per boot root attestation*, not a preference or
a self-certifying uptime marker. This patch does not create it. A separate
authorized root-side lab verifier may publish it only after an attended
known-good panel blank/unblank and explicit logind suspend/resume trial
on the running kernel, DT, firmware and GNOME stack. Start from an
independent recovery console; do not automatically run the trial during boot.
Before qualifying s2idle:
- read the effective logind sleep routing and systemd sleep configuration
  (including override precedence) and verify normal Suspend runs kernel
  mem with s2idle, never suspend-then-hibernate, hybrid mode or disk state;
- observe /sys/power/mem_sleep contains the selected token [s2idle] and the
  actual suspend/resume pair in the kernel log;
- verify panel visibly recovered, touch returns, the wake key doesn't
  blank again, and wireless and recovery access return. A success reply
  alone is not proof. Repeat with safe power on AC and battery before
  releasing a reusable automated qualifier.

The verifier owns /run/tb371fc-power (root:root 0755) and publishes a root-
owned 0644 regular file s2idle-proof via atomic replacement in that same
directory. File content is the single LF-terminated line:
  tb371fc-gnome-s2idle-v1 <current /proc/sys/kernel/random/boot_id>
The UI and GSD never create or alter this file. Both reject symlinks and
non-root / group-writable or world-writable proof objects; missing, stale,
malformed or unsupported state makes the feature unavailable. Revoke/remove
evidence when suspend configuration or hardware state changes. Do not package
the marker or automatically generate it from GSettings or CanSuspend alone.
No marker has been issued. This is not a ship-ready verified GNOME package.

## Verification

The pinned source diffs passed git diff --check and reverse apply --check.
Host GLib fixture (test-power-policy.c) passed board-token, selected-s2idle,
and exact boot-proof tests. No whole package build, installed-GNOME
interaction, panel blank, or physical suspend test performed. Verify final
AC/battery invariance against the installed package variants. A future blank
option needs the existing GNOME event owner to classify a wake press before
normal idle-state restoration, plus hardware-safe panel off/on; never add
an unrelated watcher to simulate this.

Upstream source inputs (SHA-256):

- [Control Center 48.4, cc-power-panel.c](https://github.com/GNOME/gnome-control-center/blob/48.4/panels/power/cc-power-panel.c): `16004dcbd98cbe2b6f461291926ab9b8afb0ae8c2f19c25150ec17aec8fd427d`.
- [Settings Daemon 48.1, gsd-media-keys-manager.c](https://github.com/GNOME/gnome-settings-daemon/blob/48.1/plugins/media-keys/gsd-media-keys-manager.c): `4d690145fe7e0470a98f8df6f5c0f11b625dc88c7947003293d6e831def37299`.

`test-power-policy.c` is a host-only fixture. Compile it with a copy of
`tb371fc-power-policy.h` from either applied patch on the include path:

```sh
cc -std=gnu11 -Wall -Wextra -Werror -I/path/to/header test-power-policy.c \
  $(pkg-config --cflags --libs glib-2.0) -o /tmp/test-power-policy
/tmp/test-power-policy
```
