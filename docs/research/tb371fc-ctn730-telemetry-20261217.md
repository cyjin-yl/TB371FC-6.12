# TB371FC pen charging: telemetry separate from electrical activation

2026-12-17 UTC. **No Linux charger is enabled by this work.** The candidate
is a pure frame-to-state reducer, not an I²C driver or charge policy.

## What this unit showed

The stock Android operator found `attached=0, charge_state=Unknown,
level=-1, status=detecting` on repeated samples after an initial placement.
At **01:17:51 UTC**, after reseating the pen, the stock driver's cached
readbacks changed to **`attached=1, charge_state=Charging, level=90,
status=detected`**. The initial samples did not show charging. The later
readback is a controller-reported negotiated charging state; it is not
a measurement of coil current, input power, an observed rise from 90%,
or evidence of Linux operation. No raw pen identity or events are needed.

The [device DT and same-unit binding evidence](2026-11-23/input-and-pen.md#three-distinct-pen-paths)
locates the NFC-WLC transmitter at `/soc/i2c@984000/ctn730@28`. Its wiring
comes from the stock tree, including its existing GPIO consumers. Do
not use those numbers as spare GPIOs, infer polarity from a raw interrupt
tuple, or copy bus numbers from Android. The misc class node is virtual
even when the actual I²C binding is present.

## Three different mechanisms

- **CTN730 sends power.** It is an [NXP NFC wireless charging transmitter](https://www.nxp.com/products/CTN73x),
  separate from Novatek SPI inking and Bluetooth button/battery reports.
  The [Lenovo-derived charging state machine](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/misc/ctn730/ctn730.c#L1299-L1387)
  reaches a controller-initialized state before starting detection; after
  identification, it may stop charging for a tag transaction and only
  later resume negotiated charging. A successful enable response may
  mean **detecting**, not detected or charging. Probe's initial VEN-low
  is followed by an active enable in the old [probe path](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/misc/ctn730/ctn730.c#L2113-L2171).
- **Pen scan suppression is not power control.** The [Novatek stock hook](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/input/touchscreen/nt36xxx/nt36xxx_ext_proc.c#L1383-L1405)
  disables scanning while the pen is docked/charged and can restore the
  previously set generation. A [separate stock reconstruction](https://github.com/smith-dog/kernel-tb371fc/blob/2cfbbd1af698d0dbc5f4fb50943dc3f86e5c62d1/drivers/misc/ctn730/ctn730.c#L1186-L1233)
  calls the hook during the charging-state path and records a host timer.
  It is corroboration, not a substitute for the exact shipping firmware.
- **Hall affects gesture/screen handling.** The [Novatek Hall worker](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/input/touchscreen/nt36xxx/nt36xxx.c#L1378-L1414)
  is in the touch wake path, not proof of a pad-power switch. Attachment
  and negotiated charging are tracked by the CTN730 firmware; no Hall
  GPIO or dock-voltage assumption is used here.

The older Lenovo-derived tree has two alternative CTN drivers selected
in its Makefile; this tablet's captured configuration uses
`CONFIG_NFC_CTN730`, not that tree's `NFC_NXP_CTN730`. The named misc
getters agree with the active runtime observations, but do not establish
that all alternate branches, firmware thresholds, reset timing or thermal
policies match. Silicon WLC support is not board electrical qualification.

## What the safe candidate corrects

[Stock event interpretation](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/misc/ctn730/ctn730.c#L904-L997)
distinguishes 0x92 status 0 (detected) from 2 (lost), then 0x94 values
0 (charging), 1 (full), 2 (stopped). [Chromium EC's CTN730 implementation](https://chromium.googlesource.com/chromiumos/platform/ec/+/08f5a1e6fc2c9467230444ac9b582dcf4d9f0068/driver/nfc/ctn730.c#376)
also treats detection/link and charging as separate and checks packet
lengths. Its board-specific reset/antenna sequence is not reused.

The [pure reducer](../../mainline-port/drivers/misc/tb371fc-ctn730-telemetry.h)
keeps those distinctions. It requires a normal firmware session and a
complete detection event before accepting charge or level telemetry;
`ENABLE OK`, unchecked dock transitions and invalid payloads are not
charge proof. Lost/reset clears stale readings. Over-temperature stop is
latched for telemetry until a fresh normal session; it doesn't report
"charging" from a contradictory event. This is conservative presentation,
not a hardware cutoff. No UID or MAC is retained.

**Existing Linux module remains a separate, unqualified path.** The Round
12/13/16 candidate obtains VEN with `GPIOD_OUT_HIGH` during probe and can
toggle it in its reset worker. It is electrically active even though the
sysfs interface was labeled "read-safe"; it also maps lost to attached and
full to charging. Do not load it to "just read" or substitute guesses in
its watchdog timing. This follow-up deliberately does not edit probe, DT,
autoload/configuration, signed artifacts or the currently queued workflow.

## Separate readback and power gates

1. **Readback now:** with matching OEM binding already running, only the
   fixed cached fields under `/sys/class/misc/ctn730/`: `attached`,
   `charge_state`, `level`, `status`. No `cn_test` (its getter calls an
   active test), `mac`, character device, bus scanning, `enable` writes,
   BIST or RF. Compare ordinary undocked, detected and charging/full
   transitions without triggering anything through the interface.
2. **Future opt-in active driver:** require a trace for this revision
   from idle detection through real charge to full/removal/overtemp stop,
   with verified reset/supply/IRQ polarity, control acknowledgement and
   safe current and temperature limits. Also qualify suspend/shutdown,
   invalid response, timeout, failed detection, and guaranteed power
   removal. Only then review a separate default-off, bounded activation
   with tested rollback; do not copy donor GPIO/reset timers or bypass
   firmware protection. An Android charging label alone cannot supply
   these safety bounds.

## Offline verification, no controller access

State mapping and malformed/stale-frame checks:

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  -I mainline-port/drivers/misc scripts/research/input/ctn730_telemetry_host.c \
  -o /tmp/ctn730-telemetry-test
/tmp/ctn730-telemetry-test
```

Separate no-runtime-dependency check: compile the same reducer through
a freestanding entry and require no imported symbols. The source only
accesses the provided frame and memory-only state, with no I/O callbacks.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
  -ffreestanding -fno-builtin -fno-stack-protector -DCTN730_LINKLESS_CHECK \
  -I mainline-port/drivers/misc -c scripts/research/input/ctn730_telemetry_host.c \
  -o /tmp/ctn730-telemetry-linkless.o
test -z "$(nm -u /tmp/ctn730-telemetry-linkless.o)"
```

The test packets are synthetic; the runtime above is only the original
Android readback, not a Linux driver result.
