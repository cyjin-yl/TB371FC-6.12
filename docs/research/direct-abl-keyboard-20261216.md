# Direct-ABL Lenovo Keyboard Pack for Spinel diagnostic

2026-12-16 UTC · Source candidate on #155 (`1b1b619`), not a device result.
The r37 platform and signed workflow stay unchanged unless deliberately selected.

## Why this is a parent-bus change

The [stock capture](2026-11-23/evidence/android-stock.json) has an I²C-HID
device on SE13 (`a94000`, address `0x60`, descriptor register 1). The
[board](../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts)
already describes it. The input wrapper enables the child, but the later
display diagnostic disables the **controller**. The [keyboard variant](../../mainline-port/backports/linux-6.12/sm8250-lenovo-tb371fc-direct-abl-keyboard-diag-6.12.dts)
only re-enables that controller. Keep QUP13 GPIO36/37, the 1 MHz bus,
interconnects and the direct-ABL TLMM reservations; do not replay R153 DT edits.

- Stock MCU resume/reset lines are 108/114. Keep the existing active-high
  wake and active-low reset, not literal legacy flag cells. With [0017](../../mainline-port/patches/0017-hid-i2c-add-optional-wake-gpio.patch),
  enable supplies, assert wake, release reset, wait 120 ms. Shutdown orders
  reset before dropping wake and supplies. Wake here is a GPIO output.
- Stock IRQ `<110 0>` does not encode a trigger. Both the [downstream reference](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/hid/i2c-hid/i2c-hid-core.c)
  and [6.12.114](https://github.com/gregkh/linux/blob/v6.12.114/drivers/hid/i2c-hid/i2c-hid-core.c)
  default an unspecified IRQ to level low. Keep the existing explicit level low.
  The stock 100 ms **power-on** delay and port 120 ms **post-reset** delay are
  different phases. Neither polarity nor timing was measured here.
- The OF driver requests `vdd` and `vddl`; the captured node names neither
  rail. No regulator, GPIO bias or pin ownership is inferred. Record any dummy
  regulators or deferred probes; do not force rails on.

## Integration order

1. Start with the reviewed platform producer. Pinned ICC recipe operation 10
   already applies 0017 with `git apply --recount` (plain apply fails on its
   stale hunk counts). Do not apply it twice. Compile the keyboard variant
   instead of the platform entry in the same prepared 6.12.114 DT tree.
   For a later combined variant, apply only the SE13 status delta after the
   display override, without importing the platform tree twice. Check the final
   DTB for one enabled child and parent, active QUPv3 wrapper and preserved ICC.
2. Use the existing platform seal command with **`--keyboard-cover`** added.
   It needs the full matching installed modules tree, not an already reduced
   cohort. The fixed Round 17 IKCONFIG (SHA-256
   `fc30ee636c97005378054176ddb2ea6aac7a2366338b50ed63684f53f28d3b30`)
   has GENI I²C, evdev and HID multitouch built in. `i2c_hid_of` brings
   `i2c_hid` via depmod. Include `gpi` separately because
   [GENI](https://github.com/gregkh/linux/blob/v6.12.114/drivers/i2c/busses/i2c-qcom-geni.c)
   requests DMA channels at runtime if FIFO is disabled. The opt-in seal
   rejects profile drift. Use only one build's Image, signed modules and
   manifest; keep the existing charger/manual-load policy.
3. When separately approved for hardware, start with the cover attached.
   Check probe errors first, GPI only if needed, then the transport in
   dependency order. Resolve by DT path, never a fixed adapter or event number.
   Verify I²C `0018:17ef:6175`, `hid-multitouch`, the [604-byte descriptor](2026-11-23/input-and-pen.md)
   and keyboard, touchpad and consumer-control capabilities. Enumeration is
   not proof of working keys or gestures. Do not log text, scan the bus,
   send Feature reports, or assume the older 6127 status protocol.

Run `python3 -B scripts/research/r34/test_keyboard_cover.py` and repeat with
`-O`. These check the source delta, board contract and CLI root selection, not
DT compilation, module signatures or hardware. No hotplug or sleep/wake claim.
