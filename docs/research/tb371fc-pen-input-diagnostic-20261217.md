# TB371FC pen events and bounded activation diagnostics

2026-12-17 UTC. **Not part of the queued signed build.** This candidate
stacks after 0033 (PR #158). It does not enable a pen or CTN730.

## Pressure, hover, tilt, buttons

The [Lenovo-derived stock parser](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/input/touchscreen/nt36xxx/nt36xxx.c#L1834-L1888)
reads a big-endian 16-bit pressure word from bytes 71/72 in a byte-66
format-1 report. Both stock and Linux advertise ABS_PRESSURE 0–4095.
That range and byte order are known; the number of physical steps,
calibration curve and on-device Linux response are not. The Linux
[input ABI](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/input.h#L67-L85)
does not clamp values. This candidate rejects >4095 instead of masking
off the high four bits or clamping a corrupt packet into a false hard
touch. It uses the existing pen release and leaves valid values alone.

In the supported report layout, distance with zero pressure is proximity
without BTN_TOUCH; nonzero pressure is contact. Tilt uses signed bytes;
the first two flag bits at byte 77 report BTN_STYLUS and BTN_STYLUS2 on
the SPI pen device. Format ff clears tool, tip, buttons, distance and
pressure. An ID or DPR control packet is not a sample. A Bluetooth
Mouse/Consumer Control interface is independent: enumeration alone says
nothing about which physical button emitted which report.

Compare Linux [evdev semantics](https://github.com/torvalds/linux/blob/v6.12/Documentation/input/event-codes.rst#L146-L175)
and Wacom's [independent proximity, tip, pressure and side keys](https://github.com/torvalds/linux/blob/v6.12/drivers/input/touchscreen/wacom_i2c.c#L120-L141)
and [forced proximity exit](https://github.com/torvalds/linux/blob/v6.12/drivers/hid/wacom_wac.c#L41-L61).
This is an output-contract comparison only; Wacom's little-endian wire
layout and explicit tip switch do not describe this Novatek controller.

```sh
python3 -B scripts/research/input/test_tb371fc_pen.py
python3 -B -O scripts/research/input/test_tb371fc_pen.py
```

The host fixture runs the patched IRQ and real release function with
separate fake input sinks. It checks hover (including both buttons),
pressure 1, 0x0123 and exact full-scale 4095, lift, clear on format ff,
and rejection of 4096 and 65535. It also checks explicit ACK/timeout and
the passive default. No physical pressure capture was made by this work.

## Active diagnostic decision

Stock writing was witnessed; the same boot's cached `fw_pen_state`
transitioned 0→1→0, and reading `/proc/support_pen` returned state 1.
The configured **generation** and successful enable command were not in
the available log. The shipping proc getter does not return the second
byte. The CTN attached/charging state is another interface, not a pen
generation measurement. No vendor value can be inferred from these.

1. First use the [existing local log reviewer](nt36523-pen-protocol-20261216.md#stock-trace-review-2026-12-17-utc).
   Another valid input would be a fixed, matching OEM system package that
   demonstrably selects the generation for this exact model and accessory,
   paired with a witnessed stock enable ACK and native pen entry. Do not
   infer it from firmware version, name, forum command, Bluetooth name or
   another device's system package.
2. A narrowly instrumented stock call could measure only
   `nvt_support_pen_set`'s two scalar arguments and corresponding return,
   correlated with the same pen's ordinary inking. It would require an
   available, approved isolated tracer, successful matching entry and
   return, no overlapping other configuration, and cleanup of only the
   new tracing state. This tablet exposed tracefs instances but **not**
   `kprobe_events` or readable `available_filter_functions` at either
   inspected tracefs mount. Kallsyms names alone do not grant tracing.
   Do not modify SELinux, patch Android, or read arbitrary kernel memory
   to manufacture a receipt. Collect no coordinates, keystrokes or UID.
3. After a genuine result is reviewed and approved, the matching signed
   Linux cohort can be tested at an already stable display mode with an
   explicitly selected `tb371fc_pen_version` value at module load, no
   default change and a same-slot rollback path. The existing driver
   sends only the stock-form command and waits on bounded ACK. This
   candidate records success and timeout, with only the state/generation
   scalars; failure is not treated as readiness. Do not send CTN commands,
   toggle display modes or probe GPIOs as part of this experiment.

The current recommendation remains **-1 (passive)**. The host candidate
does not create an image, acquire hardware, instrument stock, or change
the signed producer.
