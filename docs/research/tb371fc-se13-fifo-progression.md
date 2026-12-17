# TB371FC SE13 keyboard cover: read-only FIFO progression probe

This is an opt-in **source review artifact**, not a driver fix or Recovery update. It
does not change a producer, a default recipe, a DTB, a module signature, a release,
or a CI workflow.

## Evidence and limits

On the same tablet the original Android system bound the contact keyboard cover
(`17ef:6175`, I²C address `0x60`, controller `a94000.i2c`). In mainline Linux the
existing one-byte presence read times out before the HID descriptor is reached.
Nominal 400 kHz versus 1 MHz and a separate 100 ms pre-wake wait on the 400 kHz
baseline did not remove the timeout. A prior signed GENI51 diagnostic boot
observed the following identical pre-abort snapshot for the two existing attempts:

```text
cmd=0x1000c000 irq=0x80 mask=0x7fc0007f state=0x41 ios=0x0 clk_sel=0x0 clk_cfg=0x21 scl=0x503018 dma=0x0 prior_err=0
```

This shows the read command was present and the master sequencer was still active.
The raw bit 7 is not enabled by the observed FIFO IRQ mask and is not RX-LAST.
Raw `ios` does not establish physical SDA or SCL levels. None of this proves a fault
in the keyboard, IRQ mask, pad routing, firmware ownership, or wake/reset ordering.

The new probe samples only a FIFO read (one byte, seven-bit `0x60`, that exact
controller and board) at two points: after the existing length write and before
the existing command, and after the existing completion wait times out but before
the existing abort. It snapshots hardware and raw firmware revision, interface
and output configuration, command/IRQ/sequencer state, raw IOS, programmed
length, RX FIFO **status** and driver-consumed byte count. It neither reads FIFO
payload nor adds a wire transaction, write, wait, or retry. The existing runtime
PM reference and IRQ lock cover the samples. It adds MMIO read/lock overhead;
logging is after abort, not before issue. It does not alter the GPI path added to
the *earlier* timeout observer. Firmware revision does not identify who loaded
it. Empty FIFO with no consumed byte cannot distinguish absent wire progress
from a controller/handshake issue; nonempty FIFO or positive consumed bytes are
evidence of RX progress, not proof of clean STOP or good interrupt delivery.

## Wake and rail evidence (2026-12-17 UTC)

- **Same-unit original Android:** The stock FDT's SE13 HID child directly
  names TLMM GPIO108 in `mcu_resume_gpio` and GPIO114 in `mcu_rst_gpio`.
  GPIO line-information metadata from the working stock boot confirmed
  those two consumer names as outputs and GPIO110 as the interrupt input.
  A pair of stock camera pinctrl definitions also mentions GPIO108, but
  neither is selected by a pinctrl reference in the captured tree. There
  is no GPIO108 hog or cover-child `vdd-supply`, `vddl-supply` or
  `enable-gpios`. Neither DT GPIO flags nor line-information metadata
  establish a stock waveform or voltage.
- **Same-unit GENI51 boot:** The exact live child has `wake-gpios` GPIO108
  (active high) and `reset-gpios` GPIO114 (active low), alongside IRQ110
  level low, 100 ms post-power and 120 ms post-reset delays. The earlier
  apparent absence was a lookup of the different property name
  `wakeup-gpios`. Linux already requests wake through the `wake`
  descriptor and its OF power-up calls wake asserted before reset release.
  Unclaimed GPIOs after the failed probe do not distinguish probe-time
  acquisition from later resource cleanup.
- **Same-board reconstructed reference, not the shipping binary:** the
  [Spinel donor's cold MCU path](https://github.com/smith-dog/kernel-tb371fc/blob/2cfbbd1af698d0dbc5f4fb50943dc3f86e5c62d1/drivers/hid/i2c-hid/i2c-hid-core.c#L1591-L1635)
  waits before requesting wake/reset, sets reset raw high, and only
  samples wake in that helper. Its [probe applies the DT delay afterward](https://github.com/smith-dog/kernel-tb371fc/blob/2cfbbd1af698d0dbc5f4fb50943dc3f86e5c62d1/drivers/hid/i2c-hid/i2c-hid-core.c#L1694-L1702),
  and its [descriptor loop still issues a byte presence read](https://github.com/smith-dog/kernel-tb371fc/blob/2cfbbd1af698d0dbc5f4fb50943dc3f86e5c62d1/drivers/hid/i2c-hid/i2c-hid-core.c#L1230-L1249).
  This is a different **source ordering**, not a measured OEM sequence;
  don't substitute it or skip the existing address check.
- **Specific rail policy delta:** the stock DT's global regulator named
  `pm8150a_l10` is attached to RPMh resource **`ldoc10`** and is declared
  always-on at 3.312 V. The [Spinel donor looks up that alias after HID
  registration and only disables it in charger mode](https://github.com/smith-dog/kernel-tb371fc/blob/2cfbbd1af698d0dbc5f4fb50943dc3f86e5c62d1/drivers/hid/i2c-hid/i2c-hid-core.c#L1835-L1860).
  The corresponding Linux node is PMIC **c**, `vreg_l10c_3p0`, with a
  3.000–3.312 V range and no always-on constraint. Don't confuse it
  with the separate PMIC **a** `vreg_l10a_1p8` / `ldoa10`; Linux
  derives the resource from its [LDO table and PMIC ID](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/qcom-rpmh-regulator.c#L416-L442).
  On the Linux boot the exact regulator's software readback was
  3.000 V, zero users, state unknown. This does not prove physical
  voltage, whether the rail is off, or whether it powers the cover on
  this board. Do not map a child supply or force a rail from this alone.

To cross-check the narrow static topology using the approved local stock
archive and the exact 400 kHz + 100 ms host DTB (no hardware or output
files), pass an independently pinned archive digest:

```sh
python3 -B scripts/research/r34/check_keyboard_se13_stock_wake.py \
  "$STOCK_DTB" --stock-sha256 "$STOCK_DTB_SHA256" "$LINUX_400KHZ_100MS_DTB"
```

Prefer passive capture of known SCL/SDA/wake/reset pads and the identified
rail, if safely accessible, during the existing cold probe on both boots.
If a later combined diagnostic build needs a software timeline, keep a
separate default-off board/address-scoped hook in I²C-HID OF: record bounded
timestamps for the existing GPIO acquisition, power-delay completion,
wake/reset requests and entry to the first presence read; emit after probe
returns. Record requested states, not claimed line readings. It must add
no GPIO or I²C access, write, delay or retry, and must not duplicate the
GENI FIFO observation in this PR. No selector or power change is proposed
by this evidence update.

## Recovery-neutral host review

Use Linux 6.12.114 at the exact per-file hashes below. Only one source file is
needed; the tests and the extraction/apply sequence use temporary host files. No
connected device, kernel build, keys, module load, live register reads, or
partition change is required. The original v6.12.114 tar.xz verified for this
review has SHA-256 `7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3`.
It can be obtained from the [kernel.org stable archive](https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.12.114.tar.xz).
Verify the archive before extracting the single file.

```sh
set -eu
archive=/path/to/linux-6.12.114.tar.xz
printf '%s  %s\n' 7a8589912bd7a8adb07fed074283652cf482a35facef8954554654f0154b4af3 "$archive" | sha256sum -c -
repo=$(pwd)
work=$(mktemp -d)
printf 'Review directory: %s\n' "$work"
file=drivers/i2c/busses/i2c-qcom-geni.c
mkdir -p "$work/${file%/*}"
tar -xOf "$archive" "linux-6.12.114/$file" >"$work/$file"
printf '%s  %s\n' 5725e0024085b484c2a7201c451be4dc63f9514de5cb9f9aa107a4007e624df1 "$work/$file" | sha256sum -c -
python3 -B scripts/research/r34/test_keyboard_se13_timeout_status.py "$work"
(cd "$work"; git apply --whitespace=error "$repo/scripts/research/r34/keyboard-se13-timeout-status.patch")
printf '%s  %s\n' c611f9a60dbc04820fef28cae0b02dc5d555eb1e5d81f83c696b2b35f7c25c6d "$work/$file" | sha256sum -c -
python3 -B scripts/research/r34/test_keyboard_se13_fifo_progression.py "$work"
(cd "$work"; git apply --whitespace=error "$repo/scripts/research/r34/keyboard-se13-fifo-progression.patch")
printf '%s  %s\n' 4b7d15e6abebaefb9b8f74f5e218b2bd730e74c29cc3ec51aa6799b1c23834eb "$work/$file" | sha256sum -c -
```

The recipe leaves only the single staged source file under the printed temporary root; discard it after review.

The first patch and its test preserve the previously measured GENI51 parent
state; the second patch is the untested-on-hardware extension. The tests compile
and run the extracted helpers against mocked MMIO and scope inputs and verify
phase placement against fixed source. They do not validate kernel integration,
timing on silicon, electrical levels, or real keyboard function. Do not build or
flash a standalone image for this artifact. A future owner-approved combined
build can use these snapshots to decide whether a passive measurement of
SCL/SDA and existing wake/reset edges is worthwhile; do not force another
transfer, guess a new clock or delay, or bypass the original presence probe.
