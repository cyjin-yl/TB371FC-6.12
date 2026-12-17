# TB371FC: touch capacity, firmware recovery and modesets

2026-12-17 UTC. Source-only candidate for the known TB371FC Tianma
`legacy-pilot` Novatek cohort. The [follow-up patch](../../mainline-port/patches/followup/0003-input-nt36523-clear-finger-slots-on-firmware-reload.patch)
is not in any build recipe. No selector, panel programming, DT, IRQ policy,
firmware package or live device was changed.

## What the source and host test establish

- The [known stock snapshot and port](../TOUCH_PORT.md) expose 10 touchscreen
  contacts; the detachable keyboard touchpad is a [different four-slot device](2026-11-23/input-and-pen.md).
  The pinned Linux driver allocates 10 Type-B slots, recognizes IDs 1–10
  and reads 109 bytes for the high-resolution format. The 10 pressure
  bytes at offsets 99–108 fit within that report. Neither slot capability
  nor a synthetic high-resolution frame is evidence of 10 physical touches.
- WDT and scheduled ESD recovery discard the controller's tracking state
  during a firmware restart. The old recovery released the pen but left
  already-published finger slots active until a later valid input report.
  The patch reuses the ordinary suspend release helper for the TB371FC
  recovery path, clears slots, touch major, pressure and BTN_TOUCH, and
  calls one finger synchronization before the firmware update. It
  does **not** reset or release on a single bad SPI read.
- The exact assembled driver preimage is C
  `089c7cc2bdfae540cbab73fff5bee15085d46ea422b5af39e85479304d9eebdc`,
  header `c6ee62aed31f1a5cf3969f5cea8c1ee5bbe8b4232a6e83fd19a0a646a303797f`.
  The new C is `f2f5291d879bce02ca4ee6df6218b9dc5241a479fd8f5fdaf881b9c9d555f0f8`; the header is unchanged.

```sh
python3 -B scripts/research/input/test_tb371fc_pen.py --legacy --pilot --finger-reset
python3 -B -O scripts/research/input/test_tb371fc_pen.py --legacy --pilot --finger-reset
```

The fixture exercises the actual IRQ decoder at 0/1/4/5/6/10 contacts
with reversed ID order and corresponding packet pressures. It checks
ordinary lift, a transient read error preserving five committed slots,
the real WDT predicate followed by IRQ recovery (five slots), and the
0x77 ESD handshake and timed recovery (ten slots, separately with a
successful and a failed mocked download). Recovery emits one finger sync
before reload and sends no pen command in the passive profile. The WDT
predicate's first ten markers are fed directly to the real predicate so
an intervening all-up parser event cannot hide the stale-slot bug. Both
new runs and the existing four pen cohorts in both modes passed. Four
negative variants were rejected: no fault release, duplicate fault sync,
release on an ordinary SPI failure, and a four-contact cap. These are
host C fixtures, not a kernel build, hardware run, or modeset result.

## Keep the modeset question separate

[Lenovo-derived resume code](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/input/touchscreen/nt36xxx/nt36xxx.c#L3285-L3312)
requires panel reset and DSI initialization before a touchscreen
firmware reload and REK check. The inspected mainline Novatek target
has standard device PM callbacks, not the downstream panel notifier.
The [Round 9 Tianma changes](../../mainline-port/patches/round9/0002-drm-panel-nt36523-tianma-144hz-b3-selector.patch)
take the B3 selection from the initial refresh in panel initialization;
they don't prove the exact running kernel updates it across modesets.
60 and 120 share the same stock B3 value, so a 144-only B3 mismatch
does not explain both transitions. Match the exact running panel source
and actual mode before inferring a sequencing defect. Do not add a mode
write, display reset, or touchscreen rebind to this candidate.

For an attended read-only acceptance window, first establish known-good
fixed-mode finger input. On the **NVTCapacitiveTouchScreen** event node,
count only Type-B slots and complete frames; confirm `ABS_MT_SLOT`
0–9 and that all slots clear on lift. The
[Type-B contract](https://docs.kernel.org/6.12/input/multi-touch-protocol.html)
uses tracking ID -1 for released slots. Watch 1, 4, 5, 6 and up to 10
deliberate contacts, moving one slightly so unchanged frames aren't
mistaken for a stall. If the observer gets SYN_DROPPED, its counts for
that window aren't conclusive. Do not grab the device or retain raw
coordinates, tracking IDs, or input from other devices.

At the next separately approved modeset, record only UTC markers,
before/after actual DRM active mode, the **NVT-ts-spi** line's IRQ
count delta, input frame / peak / all-up counts, and whether REK, SPI,
WDT/ESD or DSI errors appeared. If raw finger events continue while
the view stalls, isolate libinput/compositor; if IRQs advance but valid
frames stop, isolate SPI/firmware/parser; if both stop while the display
changes, investigate controller/panel sequencing and IRQ state. Verify
60 and 144 separately against the same working baseline. Do not count
a mode-menu selection as active scanout or report a trigger before
collecting its matching evidence.
