# Shared KTZ8866 HWEN supplier follow-up

## Scope and evidence

The native04/native05 inputs used the retained post-0014 driver and the same
runtime DT. GPIO54 was owned by the panel's `display-active-state`, together
with GPIO33/77/78. Neither KTZ I2C node declared a power/enable supplier. The
panel in turn referenced the primary backlight. The driver could send its first
I2C write before the panel's pinctrl had established HWEN.

Native05 recorded primary `5-0011` ENXIO and secondary `11-0011` probe 0,
while both KTZ devices and their GENI masters had zero accepted TX bytes.
Both endpoint register banks remained at POR. Final HWEN/ready were high, but
there was no timestamped readiness sample for the failed request. These facts
do not identify a 150us threshold violation or establish that the DP fatal
exception caused the I2C failure. The old secondary path could skip all writes
after primary failure cleared the global backlight pointer.

This change is an explicit source/DT follow-up. It does not alter the frozen
R7 source, output, vmlinux, module signing key, native04/native05 artifacts, or
media02. It does not claim physical brightness, analog readiness, panel scanout,
or a new successful native boot.

## Hardware ownership and software order

The new DT entry point moves only GPIO54 to a shared fixed-regulator logical
HWEN gate. The panel retains GPIO33/77/78 and its existing vddio supply.
Both KTZ nodes reference the same `hwen-supply`. This is not an identification
of the KTZ VIN power rail: the gate has no invented voltage or upstream VIN
phandle. The panel's PM8150A LDO14 vddio rail is not reused as KTZ VIN.

The provider uses `regulator-boot-on`, `regulator-always-on` and active-high GPIO54. Its pinctrl does
not force the output low. Linux 6.12.114 fixed.c requests GPIOD_OUT_HIGH for
boot-on, preserving an already high splash enable instead of deliberately
cycling it low. The provider specifies `startup-delay-us = <150>`.
Boot-on alone is insufficient: Linux 6.12.114 regulator late cleanup can disable
an unused, non-always-on gate after 30 seconds, while these modular consumers
were observed loading around 115 seconds. Always-on preserves the old panel
default pinctrl's continuous-high policy; it is not a claim of complete
backlight runtime power-off. The last consumer detach balances its reference
but does not lower GPIO54 in this explicit profile.

The patched driver calls `devm_regulator_get_enable_optional(dev, "hwen")`
before any register transfer. Here the optional lookup forbids a dummy
regulator; the return value is mandatory. Missing supply remains ENODEV,
an unbound supplier retains EPROBE_DEFER, and other enable failures propagate.
The API exists and is GPL-exported in Linux 6.12.114.

Every consumer also waits 150-200us after obtaining its own enable reference.
This covers boot-on and already-enabled-peer cases where the regulator core
need not repeat the provider startup delay. The reference remains held until
devres teardown. Remove sends its final writes while that reference is still
held; removing/failing one half must not disable a gate still used by its peer.

A secondary probed first now performs its own 04/05/08 initialization.
The primary registers the shared backlight only after its initial I2C writes
succeed. Existing register values, default brightness 128, first-error behavior
and the 0014 list/global cleanup remain part of this profile.

The YAML retains legacy descriptions without hwen-supply so old profiles are
not silently redefined. The new DT and patched driver require it; the driver
rejects a legacy node instead of accepting a dummy supplier.

## New source entry point

Apply the new
`mainline-port/backports/linux-6.12/0024-backlight-tb371fc-own-shared-hwen.patch`
after the retained 0014 patch. Its Kconfig hunk requires REGULATOR.
The matching DT is
`sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts`, inheriting the retained
display/input profile and overriding only the HWEN ownership described above.
Existing prepare/build scripts and historical receipt allowlists are unchanged.

The scoped preparation helper validates exact post-0014 driver, Kconfig and
four DT source inputs, then produces a new source-delta directory:

```sh
python3 scripts/research/display/prepare_ktz_hwen.py \
  --kernel-source /path/to/retained-qualified-linux \
  --output /path/to/new-ktz-hwen-delta
```

This output is deliberately not a complete kernel tree or an accepted R7 build
receipt. A subsequent build must use a fresh source/output tree, apply the
recorded delta, compile the new DT and module set, and construct separately
bound media. The old kernel/initrd/module certificate/media identities cannot
be reused as proof for those new outputs. The runtime board-model DT also
needs its explicit construction/qualification; this diagnostic DT alone does
not replace the already sealed runtime DT.

## Validation

`test_ktz_hwen.py` reuses the repository's actual-C-function extraction
approach. It compiles the real patched probe/update/remove functions and mocks
only supplier/devres, regmap, waits and backlight registration. It checks both
probe orders, boot-on/already-enabled startup, missing/deferred/failed supply,
each of three initialization write failures, registration failure, peer
preservation, publication order and remove-before-reference-release.
The retained post-0014 source is a negative control.

```sh
python3 scripts/research/display/test_ktz_hwen.py --original
python3 scripts/research/display/test_ktz_hwen.py
```

These host tests do not execute regulator core or a guest CPU. Their deliberately
disableable mock supplier detects leaked references; its final low level is
not a statement about the final always-on DT provider.
The initial implementation passed 14 actual-driver host scenarios with
ASan/UBSan, the retained-driver negative control, an actual AArch64 TU compile
with -Werror, and a compiled-DT ownership check in verify01. The later DT-only
always-on change leaves the C patch, tested C payload and host fixture unchanged.
Only the final DT/provider policy and new source pins require requalification.
`qualify_ktz_hwen_dt.py` reuses the existing FDT reader and audits the final DT
from an independently prepared source delta; it does not reuse or overwrite
the sealed runtime board-model DT.
No physical board has been operated for this change.

## Retained qualification results

The [qualification manifest](evidence/ktz8866-hwen/manifest.json) binds the
current source files to the retained results. The
[initial qualification](evidence/ktz8866-hwen/initial-qualification.json)
contains the negative control, 14 real-driver host scenarios, AArch64 TU
compilation and the initial boot-on DT. The
[final policy result](evidence/ktz8866-hwen/final-policy.json) preserves that
earlier run and records the DT-only always-on follow-up. Its four in-memory
negative controls reject missing boot-on, missing always-on, panel ownership
of GPIO54, and unequal supplier references.

The final diagnostic DT is 127320 bytes with SHA-256
`6739976f03cb2969283f185be821f611c5e6c0714bd1673fd0839374ad68116d`.
The final C payload is byte-identical to the one compiled and tested in the
initial qualification. No sanitizer or TU rerun is attributed to the DT-only
follow-up. The two host fixtures' supplier/devres behavior is mocked, and the
DTC result is not a substitute for a full DT-schema validation or runtime boot.

To reproduce only the final DT qualification after the source preparation:

```sh
python3 scripts/research/display/qualify_ktz_hwen_dt.py \
  --kernel-source /path/to/retained-qualified-linux \
  --kernel-build /path/to/retained-readonly-build \
  --source-delta /path/to/new-ktz-hwen-delta/source-delta \
  --output /path/to/new-hwen-dt-qualification \
  --cpp /usr/bin/clang-19
```

## Primary references

- [Manufacturer KTZ8866 Rev 04b datasheet, page 17](https://www.kinet-ic.com/uploads/web/KTZ8866/KTZ8866-04b.pdf): HWEN low resets/disables I2C, and a GPIO-driven rising edge requires at least 150us before a command. This timing was independently rechecked in the accessible official 04b PDF; the existing QEMU reference also cites 04c.

- [Linux 6.12.114 fixed-regulator binding](https://github.com/gregkh/linux/blob/v6.12.114/Documentation/devicetree/bindings/regulator/fixed-regulator.yaml)
- [Linux 6.12.114 fixed regulator driver](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/fixed.c)
- [Linux 6.12.114 managed regulator APIs](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/devres.c)
- [Linux 6.12.114 regulator enable/refcount path](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/core.c)
