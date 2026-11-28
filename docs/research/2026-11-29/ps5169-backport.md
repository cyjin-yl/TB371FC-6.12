# PS5169 Type-C redriver for Linux 6.12

This change supplies an optional, compilable PS5169 driver instead of starting
another register implementation. It derives from Esteban Urrutia's Linux-USB
v3 series and uses the kernel's Type-C orientation-switch, retimer, I2C regmap,
regulator and GPIO interfaces. The board's existing device tree is unchanged.

## Reused source

The upstream submission is **v3, 2026-08-10**, not a merged Linux driver:

- [Driver, original Message-ID](https://lore.kernel.org/linux-usb/20260810-ps5169-bup-v3-2-a2178b2834d7@proton.me/),
  [mailing-list mirror and review](https://patchew.org/linux/20260810-ps5169-bup-v3-0-a2178b2834d7@proton.me/20260810-ps5169-bup-v3-2-a2178b2834d7@proton.me/).
- [Binding, original Message-ID](https://lore.kernel.org/linux-usb/20260810-ps5169-bup-v3-1-a2178b2834d7@proton.me/).

The decoded original driver is 15,604 bytes, SHA-256
`b76465571bc5a7f80a177660e9290115fedcfbccda1fb43c801e25a6f3a521ed`.
The decoded original binding is 4,544 bytes, SHA-256
`3c9f01f921398edf34e7d3b13439306bd26e8f48a75151294ec529c83b852cc3`.
The driver retains its author's copyright and GPL-2.0-only license; the binding
retains GPL-2.0-only OR BSD-2-Clause. Register tables and EQ values come from
that submission. Their reuse does not establish TB371FC signal tuning.

The upstream review noted missing headers and an inability to compile v3.
This backport adds the explicit includes, uses the Linux 6.12 Type-C/DRM
interfaces, and removes the newer `usb-switch-ports.yaml` binding dependency.
Only PS5169 is advertised: the v3 binding's PS5170 fallback is omitted because
the supplied implementation does not implement its separate AUX switch.

## Implemented behavior

| Requested state | Normal config | Reverse config | Meaning |
| --- | --- | --- | --- |
| Safe | `0x80` | `0x80` | USB/DP routes disabled |
| USB | `0xc0` | `0xd0` | USB 3 routing |
| DP C or E | `0xa0` | `0xb0` | Four DP lanes |
| DP D | `0xe0` | `0xf0` | Two DP lanes plus USB 3 |
| Detached, regardless of previous mode | `0x80` | `0x80` | Clear stale USB/DP routing |

DP states require the DP SVID. Unsupported modes fail without writing
registers. AUX monitoring, HPD-level and the optional two LFPS termination bits
follow the selected mode. Existing unrelated register bits are preserved.
EQ is accepted only for an exact supported two-cell dB value; absent EQ
properties preserve the respective reset settings. The optional LFPS/gain
properties are taken from the donor binding, not guessed for TB371FC.

Every I2C operation in mode changes and initialization propagates errors.
Callbacks retry the complete register sequence even for a repeated requested
state, so a partial I2C failure cannot be hidden by a cached mode. Successful
detach clears the cached alternate mode before a later attachment. Downstream
switch/mux errors are returned to the Type-C framework. These multi-register
operations are not atomic; an I2C failure can leave a partially applied state
until a successful retry or reset.

Reset remains asserted until the regulator is enabled, uses sleeping GPIO
accessors, and is reasserted on failed probe or driver removal. Chip ID and
revision reads decode their little-endian representation. Probe initializes
EQ/gain and safe routing before publishing Type-C callbacks.

## Build and integration

The standalone component build requires an **isolated, prepared ARM64 Linux
6.12 source/output pair** with Type-C, I2C, regmap and the board's normal
dependencies enabled. It does not install or load the resulting module:

```sh
bash scripts/research/usb/build_ps5169_module.sh /path/to/linux /path/to/out W=1
python3 scripts/research/usb/test_ps5169.py
```

The helper passes additional arguments to make, allowing a caller's existing
toolchain settings such as `LLVM=-19`. `ps5169.ko` is produced alongside the
driver source. It is unsigned; signing and integration with the target runtime
must use that runtime's normal module procedure.

For an in-tree build, copy `mainline-port/drivers/usb/typec/mux/ps5169.c` to the
corresponding kernel path, copy the supplied binding into
`Documentation/devicetree/bindings/usb`, apply
`mainline-port/patches/0027-usb-typec-wire-ps5169.patch`, and select
`CONFIG_TYPEC_MUX_PS5169=m` (or `y`). Do not copy the external-build `Kbuild`
over the kernel's mux directory. Existing kernel recipes remain unchanged.

## Validation and remaining board work

The focused C fixture compiles the actual driver functions and supplies a
fake regmap/Type-C transport. It checks all routing states and orientations,
disconnect/reconnect, SVID rejection, every mode-write and EQ-write failure,
retries, downstream error propagation, bit preservation and property parsing.
This verifies driver logic, not USB/DP signaling or emulated hardware.

The final source passed **49 actual-source C cases** and a real ARM64 module
build in an isolated copy of the R6 Linux 6.12.114 prepared tree. Clang 19.1.7
with `W=1` emitted no warnings; modpost, module linking and BTF generation
completed. The result is ELF64 AArch64, 374,512 bytes, with vermagic
`6.12.114-tb371fc-research6-tianma-off SMP preempt mod_unload modversions aarch64`.
Its SHA-256 is
`e7d18aa0375948901d762020d052b9f5dd65658a9547787a0b692f12fef3ded6`.
The [build record](ps5169-build.json) also identifies the exact compiled driver.
The wiring patch passed a dry run against the 6.12 source. The binding parsed
as YAML; full dt-schema validation was not run.

No active PS5169 board node is added. Before selecting this driver in a
TB371FC DT, use the captured board topology to replace the historical NB7
placeholder with the correct PS5169 I2C address, reset polarity, 1.8 V supply,
PHY/connector graph and verified EQ/LFPS values. The PS5169 does not provide
the FSA4480 AUX switch, USB role policy, PD negotiation or PM8150B charger
control. Those retain their own existing driver paths. Neither a compiled
module nor the host fixture proves both plug orientations, docking, DP output,
throughput or system sleep on the owner's tablet.
