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
