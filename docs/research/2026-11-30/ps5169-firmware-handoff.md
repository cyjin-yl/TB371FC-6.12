# TB371FC PS5169 firmware handoff candidate

The current R7 DT connects Type-C/DisplayPort through an NB7VPQ904M at 0x1c.
The owner's Android system instead binds the PS5169 on GENI SE9 (controller
0xa84000), address 0x28. Compiling the NB7 supplier cannot establish this
physical link.

This candidate connects the existing PS5169 Type-C driver to that observed
device without assigning an unobserved reset GPIO, supply, or signal tuning.
It is a separate DT and explicit board-specific match. The frozen R7 DT,
construction recipes and previous runtime results remain unchanged.

## Evidence used

The 2026-11-30 read-only ADB observation reports:

| Android client | Physical controller/node | Bound driver |
| --- | --- | --- |
| 3-0028, ps5169 | /soc/i2c@a84000/hq_redriver@28 | ssusb redriver hq |
| 6-001c, redriver | /soc/i2c@884000/redriver@1c | no driver link |
| 8-0042, fsa4480-i2c | /soc/i2c@894000/fsa4480@42 | fsa4480-driver |

The physical FDT was exported on **2026-11-29** and retrieved again on
2026-11-30; it is not a fresh raw-DT capture. It is 973,052 bytes, SHA-256
`5114262a0dea5ef82b53db69b3d489ddbe57040e1a50b57365e87a28d2946207`.
The PS5169 node has the vendor compatible, address and legacy extcon
references, with no reset, supply or EQ properties. This agrees with the
[earlier topology analysis](../2026-11-29/native-board-reference.md#ps5169-source-integration-and-observed-topology).
The existing R207 reference also treats USB routing separately from GPIO,
regulator and EQ control.

## Driver and DT changes

The driver recognizes `lenovo,tb371fc-ps5169` only when the root is compatible
with `lenovo,tb371fc`. Firmware must already have powered and configured
the chip. Probe reads its actual ID and revision and rejects an incorrect
ID or failed I2C operation. It retains rail/reset state and EQ, gain and
LFPS registers. Route changes use the existing switch and retimer callbacks,
including orientation, DP SVID and I2C error checks. Routing enters safe
state before callbacks are registered. Removal unregisters callbacks, then
requests safe routing; it does not switch an unknown rail or GPIO.

The generic `parade,ps5169` path still requires and manages its declared
supply and reset. The binding excludes power and tuning properties from the
board handoff form, keeping those ownership models distinct.

`sm8250-lenovo-tb371fc-ps5169-test-6.12.dts` inherits the display/input
candidate, removes the obsolete NB7 node, and adds PS5169 on I2C9. Reciprocal
links connect the QMP PHY at 0x88e8000 and PM8150B Type-C connector; the
existing FSA4480 AUX path remains. This lane graph is a mainline integration
candidate, not something established by legacy extcon phandles alone.

## Validation

The actual C function fixture passed 64 cases: the previous 49 routing/error
cases and 15 firmware-state preservation cases. The new cases seed all
registers with nondefault data and verify that initialization and every
orientation/mode combination preserve tuning and unrelated AUX/HPD bits.

An actual Clang 19.1.7 ARM64 external-module build with `W=1` succeeded
without warnings, including modpost, linking and BTF generation. The
prepared kernel is **6.12.114-tb371fc-research6-tianma-off**. The unsigned
module is 387,200 bytes; its identity is in the
[build record](ps5169-firmware-handoff-build.json). It has not been loaded
and must not be transplanted into a different R7 ABI.

Clang preprocessing and DTC compiled the candidate DTB. Binary readback
confirmed the physical controller/address, both reciprocal endpoints, and
absence of the NB7 node or guessed reset/supply properties. The binding
parsed as YAML; full dt-schema validation was not run.

## Runtime scope

This is an opt-in firmware handoff candidate. It does not implement cold
power sequencing, rail ownership, suspend/resume, or prove physical USB/DP
operation. The hardware must remain powered and configured by boot firmware.
A complete runtime must build this driver with Type-C/TCPM, PM8150B, QCOM
VBUS, FSA4480 and DRM AUX suppliers and provide a matching signed module
and initramfs, or a built-in driver. No physical boot, I2C write, reboot, or
flash was performed for this change.
