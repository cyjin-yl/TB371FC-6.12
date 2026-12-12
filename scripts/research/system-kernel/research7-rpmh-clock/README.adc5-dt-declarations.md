# ADC5: opt-in 28-channel declaration DT

This entry point adds the eleven stock-declared ADC5 child nodes missing from
the existing 17-channel QEMU fixture. It compiles and compares a DT only. It
does not create a seventh runtime consumer profile, rebuild the existing six
profiles, change the QEMU model, or request an ADC conversion.

The new source is
`mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-adc5-28-declarations-qemu-6.12.dts`.
It includes the existing multi-event DTS, then adds only eleven child nodes.
The inherited root `model` and `tb371fc,qemu-consumer-profile` labels deliberately
remain unchanged so the full-tree delta consists only of these children.
**Those inherited labels do not give this DT the old runtime qualification.**
The unchanged `mm8013_ktz_consumer.py` rejects the added-node inventory. Do not
replace `consumer.dtb` in an existing build or copy its successful receipt to
this new DT. A separate runtime contract and run are required before using it
with the event consumer.

## Exact declaration delta

All eleven nodes include the explicit `reg`, `label` and
`qcom,pre-scaling` listed below. A dash means the property was absent in the
observed stock DT and remains absent; it does not mean zero. Only the three
marked nodes add `qcom,hw-settle-time`, and only two add the zero-byte
`qcom,ratiometric` boolean.

| SID | reg | label | pre-scaling | settle | ratiometric |
|---:|---|---|---|---:|---|
| 0 | `0x83` | `vph_pwr` | 1:3 | — | absent |
| 0 | `0x85` | `vcoin` | 1:3 | — | absent |
| 2 | `0x07` | `usb_in_i_uv` | 1:1 | — | absent |
| 2 | `0x08` | `usb_in_v_div_16` | 1:16 | — | absent |
| 2 | `0x0e` | `smb1390_therm` | 1:1 | 200 | absent |
| 2 | `0x1e` | `chg_mid` | 1:6 | — | absent |
| 2 | `0x4b` | `bat_id` | 1:1 | 200 | present |
| 2 | `0x4e` | `smb1355_therm` | 1:1 | 200 | present |
| 2 | `0x83` | `vph_pwr` | 1:3 | — | absent |
| 2 | `0x99` | `chg_sbux` | 1:3 | — | absent |
| 4 | `0x83` | `vph_pwr` | 1:3 | — | absent |

The original 17 children remain byte-for-byte equal as parsed properties,
including the seven old thermal nodes that omit an explicit 1:1 prescaling
property. Their fixed driver default is equivalent, but this patch does not
rewrite them. The parent resources, cell widths, interrupts, phandles,
calibration declarations, PDC, LLCC, timer and HWEN supplier stay unchanged.
The new children have no DTS labels or phandle properties and add no thermal
consumers, supplies or references elsewhere in the tree.

## Static build and comparison

Use the existing sealed multi-event `consumer.dtb` from Linux source
`2c97c9b8cecd6f6336539e0fc9005ffdf65711eb`, tree
`3eccc343fc9b50001f2f9b20593a25ca068fd072`, as a read-only baseline. Its required
identity is 138,529 bytes / SHA256
`75bb32c27841d674155e93b230e97001ea0ee8ef94ca9ce4c7fe418a32c384fd`.
This entry point refuses a different baseline and requires a new output
directory. It uses the unchanged consumer's two build-only vanilla-6.12 DTS
normalizations and compiles only the opt-in source.

```sh
python3 scripts/research/system-kernel/research7-rpmh-clock/adc5_dt_declarations.py build \
  --linux-source /path/to/linux-6.12.114 \
  --dtc /path/to/dtc \
  --cpp /usr/bin/cpp \
  --baseline-dtb /path/to/sealed-multi-inputs/consumer.dtb \
  --output /path/to/new-declaration-output
```

The output `declarations.dtb` is the opt-in DT. `build.json` records the tools,
CPP dependencies, logs, baseline identity, new DT identity and complete static
contract. The full node set must equal the baseline plus exactly the eleven
specified paths. Every property of every old node must match, and each new
node must contain exactly its source-backed property set. The result explicitly
sets `declarations_only: true`, `runtime_profile_added: false` and
`runtime_qualified: false`.

The semantic FDT header fields (`version`, `last_comp_version`, and
`boot_cpuid_phys`) and complete memory reservation table must also remain
unchanged. Duplicate properties are rejected during FDT decoding. Physical
block offsets and sizes may change when the eleven nodes are compiled.
The builder decodes CPP's single fixed-target Make dependency rule, including
literal quotes, doubled dollar signs and escaped spaces. If tool identity
checks fail after the output directory is created, `build.json` retains the
failed result; a failed output remains evidence and a retry uses a new directory.

An already compiled DT can be checked without rebuilding anything:

```sh
python3 scripts/research/system-kernel/research7-rpmh-clock/adc5_dt_declarations.py check \
  --baseline-dtb /path/to/sealed-multi-inputs/consumer.dtb \
  --dtb /path/to/new-declaration-output/declarations.dtb \
  --output /path/to/new-static-contract.json
python3 -m unittest discover \
  -s scripts/research/system-kernel/research7-rpmh-clock \
  -p test_adc5_dt_declarations.py -v
```

The small synthetic rejection tests cover missing/extra/wrong-SID nodes,
property values and absence, old-node changes, resources, phandles and baseline
identity. They do not stand in for a compiled-DT comparison or a guest run.
DT compilation and this inventory contract are not `dtbs_check` or an ADC
accuracy test. Keep each run's logs and identities outside the source tree.

The existing MM8013/KTZ input workflow runs these tests normally and with
`python3 -O`. It then runs this independent declaration `build` and `check`,
reusing the already-built 17-channel DT only after its frozen identity check.
No existing runtime profile is rebuilt by this declaration step.

## Sources and limits

The declaration values come from the existing bounded passive read of the
TB371FC stock static device tree. No new device read is needed by this tool.
The private source observation has SHA256
`fde1028fc2723b6f1fbcb119887ee6b69f64378345fdd50a72fa81f8886e5521`;
the independent 28/17 audit JSON has SHA256
`daa64cee8ceba6927421ea3b421ca4cb349d7d389f2ccd1ac15020e3613b3d26`.
The private original and individual property hashes are retained separately,
not copied into this repository. Match channels by PMIC SID and `reg`, not the
stock child-name suffix.

The fixed public sources are Linux **v6.12.114**:

- [ADC binding](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/Documentation/devicetree/bindings/iio/adc/qcom,spmi-vadc.yaml?h=v6.12.114), SHA256 `b0f9a3c6d735030c20604d8334812140f6ca2dd4a9eebc3dd29bd15452e11132`.
- [Channel constants](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/include/dt-bindings/iio/qcom,spmi-vadc.h?h=v6.12.114), SHA256 `de30a5f7f117824e1fc290c4b140f7ca36cbaea1b2bbb20eefd8bb5bd68846ed`.
- [ADC5 driver](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-spmi-adc5.c?h=v6.12.114), SHA256 `213b1985ddf16b89bf2eb968f9e7f7ccdcfe32f834f6d3c50356cb0ddec82281`.
- [Common scaling code](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/tree/drivers/iio/adc/qcom-vadc-common.c?h=v6.12.114), SHA256 `970d09649280f74c577a6f593b846bca6f3bc66e8d7273ee50efc66d02fc7bbd`.

All eleven selectors have entries in `adc5_chans_pmic`, and the binding admits
the listed properties. The explicit `chg_mid` label is retained because the
driver default name is `chg_mid_chg`. `ADC5_USB_IN_I` is `IIO_VOLTAGE` in this
version; this declaration does not establish an ampere conversion.
`ADC5_BAT_ID_100K_PU` has `IIO_TEMP` type but the DEFAULT voltage scaler; it
does not identify the battery or satisfy the MM8013 identity checks.

Explicit settle 200 causes the driver's channel parser to read REVISION1/2.
Those declarations may therefore add probe-time reads even without requesting
a conversion. Both ADC5 settle tables encode 200 as index 2. Absent decimation,
averaging and settle properties remain absent; software defaults are not
physical register observations.

The [fixed QEMU ADC5 reference model](https://github.com/cyjin-yl/qemu-tb371fc/blob/dadda4c80b13bb756b0bdb84b96dc771c70e44f5/hw/misc/qcom-spmi-adc5.c)
already has these selectors. Its 34 prototype channels and synthetic sample
codes do not qualify any of the eleven added declarations at runtime. This
patch establishes no physical APID, revision, calibration, supply, analog
accuracy, interrupt timing or charger/battery interpretation. Future runtime
work must bind its own DT identity and separately observe probe and event
behavior; the six old profile receipts continue to describe only their exact
old inputs.
