# Opt-in USB21 module and native-provider observations

The USB option adds a bounded native Linux observation to the existing
`mm8013-ktz-pdc-llcc-adc5-28-tsens-cpufreq-reference-v1` consumer.
It is disabled by default. Both input construction and execution require
`--usb-reference`; `--ufs-reference` remains independently optional.

This option authenticates a separately built USB21 bundle, loads the dependency
closure of five USB roots, and observes eight provider links, two class devices,
and an unconnected Type-C software state. These observations do not qualify
PHY READY, host or gadget enumeration, USB transfers, PD exchanges, or a physical
tablet port. No peer, role override, new QEMU property, or DT hardware change is
introduced.

## Bundle contract and module loading

Use the producer's explicit `build --usb-modules` output. The schema remains
`tb371fc-icc-kernel-bundle-v1`; this output alone has
`module_profile: "usb21-v1"`. A manifest SHA256 supplied by the caller remains
mandatory. There is no default bundle or prospective artifact pin.

The original 15 filenames and ordering are retained. Six filenames follow them:

| Appended filename | Normalized module name |
| --- | --- |
| `aux-hpd-bridge.ko` | `aux_hpd_bridge` |
| `phy-qcom-qmp-combo.ko` | `phy_qcom_qmp_combo` |
| `phy-qcom-snps-femto-v2.ko` | `phy_qcom_snps_femto_v2` |
| `qcom_pmic_tcpm.ko` | `qcom_pmic_tcpm` |
| `qcom_usb_vbus-regulator.ko` | `qcom_usb_vbus_regulator` |
| `tcpm.ko` | `tcpm` |

The accepted inventory is exactly 21 modules, 27 public payloads, and 28 leaves
including `bundle.json`. Every new payload uses the same build's Image,
release, ABI and certificate. Existing signature, forced SHA512 module loading,
Image/IKCONFIG, old-module exclusion, public-file identity, and final-retention
checks still apply. The producer records `modules.dep` by identity, not as a
published graph. The consumer inherits that producer qualification and does not
claim an independent depmod graph or cryptographic signature verification.

The loader selects these roots: COMBO PHY, FEMTO PHY, PMIC TCPM, VBUS regulator,
and the existing PS5169 module. The authenticated manifest's actual
`modules[].depends` determines their transitive closure and load order.
The consumer normalizes dependency names using the existing hyphen/underscore
convention, requires exact filename/name correspondence, rejects unknown,
duplicate and cyclic dependencies across the whole cohort, and sorts each
dependency list for deterministic traversal. It does not load unrelated
camera/audio modules merely because they are packaged. No synthetic dependency
graph is substituted for a real bundle's modinfo rows.

Input construction generates `usb-module-plan.h` outside the source checkout.
It binds the external manifest SHA, a canonical load-plan SHA, and each selected
module's fixed filename, normalized name and payload SHA. The separately compiled
PID1 and its initramfs remain bound by the normal input identities. Run-time
verification reconstructs the same header and plan from the retained bundle and
checks all 21 archived module payloads. The six appended newc entries are regular
0644 files; all original archive entries, including the original trailer, remain
the same after the existing init/15-payload replacement.

PID1 opens each selected file and calls `finit_module(fd, "", 0)` once, closes
the descriptor, and records all three results. It does not use force, vermagic,
signature-ignore or retry flags. After one failure it records the remaining
loads as cancelled, emits a finite failed USB observation, and continues the
original consumer domains.

The bundle config must retain the established modular/built-in split:
DRM, aux bridges, COMBO, FEMTO, TCPM, PMIC TCPM and the VBUS regulator are modules;
USB/DWC3/QCOM/dual-role/xHCI/gadget/role-switch, Type-C, FSA4480, DRM bridge support
and the QMP parent are built in. The new mode does not turn DRM into a built-in
driver to avoid delivering its module. Its exact checks appear in
`USB_REQUIRED_CONFIG`; this does not rewrite any config.

## Native identities and finite no-peer observation

The unchanged full-tree DT comparison remains authoritative for every existing
clock, reset, ICC, supply and graph property. The additional USB check verifies
the enabled declarations and the USB3 selector `0`, then binds these identities
to the native observations. Linux's numeric I2C bus IDs are discovered, not fixed.

| Role | OF path below `/sys/firmware/devicetree/base` | Driver below `/sys/bus` |
| --- | --- | --- |
| Wrapper | `/soc@0/usb@a6f8800` | `platform/drivers/dwc3-qcom` |
| DWC3 core | `/soc@0/usb@a6f8800/usb@a600000` | `platform/drivers/dwc3` |
| HS PHY | `/soc@0/phy@88e3000` | `platform/drivers/qcom-snps-hs-femto-v2-phy` |
| SS PHY | `/soc@0/phy@88e8000` | `platform/drivers/qcom-qmp-combo-phy` |
| VBUS regulator | `/soc@0/spmi@c440000/pmic@2/usb-vbus-regulator@1100` | `platform/drivers/qcom-usb-vbus-regulator` |
| Type-C controller | `/soc@0/spmi@c440000/pmic@2/typec@1500` | `platform/drivers/qcom,pmic-typec` |
| Retimer | `/soc@0/geniqup@ac0000/i2c@a84000/typec-retimer@28` | `i2c/drivers/ps5169` |
| SBU mux | `/soc@0/geniqup@8c0000/i2c@894000/typec-mux@42` | `i2c/drivers/fsa4480` |

For each provider, PID1 resolves the actual driver-directory symlink, that
device's OF node, and its driver backlink. It requires a unique matching
device. It then discovers the role-switch and Type-C class entries and follows
each class device's `device` link to the separately observed DWC3 core or
PMIC Type-C provider.

The fixed Linux class implementations assign a fwnode and parent but do not
promise an `of_node` symlink on the class device itself. This consumer does not
invent that requirement. The DWC3 role-switch descriptor does not permit
userspace role control; the hidden `role` attribute is neither read nor written.
The optional `connector` and `usb-role-switch` component links may both be
absent with ENOENT. If present they must point to the same two discovered class
devices; one-sided links or other errors fail the observation.

PID1 reads only the Type-C class's software `data_role`, `power_role` and
`orientation` attributes. Either valid dual-role selection is accepted, while
orientation must be the exact eight bytes `unknown\n` (hex `756e6b6e6f776e0a`).
The fixed [Linux v6.12.114 Type-C class](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/typec/class.c)
maps `TYPEC_ORIENTATION_NONE` to `unknown`; its `orientation_show()` adds LF.
[TCPM registration](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/typec/tcpm/tcpm.c)
marks this attribute orientation-aware. The guest and host reject `none\n`,
`normal\n`, `reverse\n` and missing-LF values. This is an ABI correction
to the prior authored fixture; it supplies no hardware or probe qualification.

A separate bounded class-directory census must still find no `portN-partner`
or `portN-cable` entry for that observed port. An unknown orientation alone is
insufficient to pass the no-peer observation. PID1 does not read a
voltage/current/temperature getter or attach an emulated peer.

The provider/class wait allows at most 3000 rounds with the existing 10 ms
delay; every round repeats the complete joins rather than accumulating earlier
matches. Module and sysfs work remains subject to the original overall process
deadline. The recorded start/end times cover a sequence of observations, not
an atomic snapshot or a lifetime guarantee. Driver symlinks alone do not prove
the full probe lifetime or a subsequent successful transfer.

## Record and acceptance boundaries

Each `TB371FC_USB_REFERENCE_V1` record uses the existing complete-record
`/dev/kmsg` sink. With `N` selected modules, the exact record count is
`49 + N`, where `5 <= N <= 21`:

- One configuration record and `N` module-result records.
- Four records for each of eight provider identities.
- Four records for each of two class identities.
- Two component-link records, three attribute records, one no-peer census,
  one observation-window record, and one result record.

The host parser checks the order, complete field sets, manifest/plan/module
binding, exact OF/driver joins, dynamic parent relationships, return codes and
the recomputed failure count. Partial, duplicated, malformed or relabelled
records cannot pass.

`run.json.usb_reference` is an independent child result. It includes
`passed`, `launch_inputs_verified`, `retained_serial_verified`,
`retained_bundle_verified`, the finite observations and explicit scope flags.
It requires the expected kernel/PID1 markers, a successful QEMU exit with
verified launch-source snapshots, and final serial/bundle identity retention.
A failed or incomplete child remains false and carries its bounded error or
observed failures.

The existing CPU/L3 validator is unchanged. If it rejects the whole run, the
USB child can still retain its own complete, narrow observation. This does not
set `guest_checks_completed`, suppress the original error, qualify a truncated
trace, or prove ICC sync-state closure. Conversely, a globally accepted new USB
run must pass both the original whole-profile checks and this child. The same
immutable serial bytes supply the child parser and its identity; a final reread
can only reject changed or missing raw evidence.

The QEMU command changes only the removal of
`dwc3_qcom_driver_init,` from the blacklist when this option is set. Existing
machine properties, module signatures, model-only guard, TCG execution, explicit
TSENS inputs, 600-second default deadline, trace events and 64 MiB trace limit
remain in place. Optional UFS adds only its previously established changes.

## Build and run interface

A caller must first obtain and independently pin an actual qualified USB21
bundle. The following variable names stand for externally verified artifacts;
they are not supplied reference values.

```sh
python3 scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py build \
  --cpufreq-reference --usb-reference \
  --linux-source "$LINUX_SOURCE" --dtc "$DTC" --cc "$AARCH64_CC" \
  --icc-kernel-bundle "$USB21_BUNDLE" --icc-bundle-sha256 "$BUNDLE_MANIFEST_SHA256" \
  --tsens-reference-version "$SYNTHETIC_TSENS_VERSION" \
  --tsens-reference-temperature-millicelsius "$SYNTHETIC_TSENS_MILLICELSIUS" \
  --tsens-reference-boot-enable-mask "$SYNTHETIC_TSENS_MASK" \
  --output "$NEW_INPUT_DIRECTORY"

python3 scripts/research/system-kernel/research7-rpmh-clock/mm8013_ktz_consumer.py run \
  --usb-reference --icc-bundle-sha256 "$BUNDLE_MANIFEST_SHA256" \
  --qemu "$QUALIFIED_QEMU_ELF" --qemu-source "$MATCHING_QEMU_SOURCE" \
  --qemu-contract "$QEMU_ARTIFACT_CONTRACT" \
  --qemu-contract-sha256 "$QEMU_ARTIFACT_CONTRACT_SHA256" \
  --artifacts "$NEW_INPUT_DIRECTORY" --output "$NEW_RUN_DIRECTORY"
```

For the combined option, add `--ufs-reference` to both commands. Omitting USB
continues to require the exact original 15-module bundle without a
`module_profile` key. A USB-enabled build cannot be run without the matching
flag, and a default build cannot acquire USB eligibility at run time.

## Reproducible source checks and fixed sources

The existing input workflow retains all earlier tests and eight original
input builds, plus the existing CPUFreq DT/PID1 and UFS compile-only steps.
It adds normal and optimized ordinary USB contract tests and compiles USB-only
and USB-with-UFS PID1 variants using an authored load-plan fixture. That fixture
has format-only signatures and an authored DAG; it is never a runnable or
qualified USB21 input bundle. Only the two compile-only ELFs and their source
identity record are retained by this added workflow step.

The tests exercise the authenticating helper and record parser, newc addition,
topological closure and refusal cases, build/run opt-in binding, generated
header/payload retention, typed DT joins, and the independent-child failure
path. The subprocess boundary is simulated for the last check; it does not
execute QEMU, modules, or a device. A source-CI result cannot substitute for a
separate guest run on the exact qualified bundle and QEMU ELF.

The public source contract is fixed to Linux v6.12.114, the consumer base
`6940db21d9cb51a80f504cc5448be492cc7ade83`, and the USB21 extension of the
`d9dce78359d01bac35cceb2a35daffda6f14571b` producer. Relevant primary sources:

- [Module filenames](https://github.com/gregkh/linux/blob/v6.12.114/drivers/phy/qualcomm/Makefile),
  [TCPM modules](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/typec/tcpm/Makefile),
  [regulator modules](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/Makefile),
  and [DRM bridge modules](https://github.com/gregkh/linux/blob/v6.12.114/drivers/gpu/drm/bridge/Makefile).
- [Role-switch class](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/roles/class.c),
  [Type-C class](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/typec/class.c),
  [device class links](https://github.com/gregkh/linux/blob/v6.12.114/drivers/base/core.c),
  and [dev_of_node](https://github.com/gregkh/linux/blob/v6.12.114/include/linux/device.h).
- [DWC3 role-switch creation](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/dwc3/drd.c),
  [PMIC Type-C probe](https://github.com/gregkh/linux/blob/v6.12.114/drivers/usb/typec/tcpm/qcom/qcom_pmic_typec.c),
  and [VBUS regulator](https://github.com/gregkh/linux/blob/v6.12.114/drivers/regulator/qcom_usb_vbus-regulator.c).
- [SM8250 DT](https://github.com/gregkh/linux/blob/v6.12.114/arch/arm64/boot/dts/qcom/sm8250.dtsi)
  and [USB3/DP selector constants](https://github.com/gregkh/linux/blob/v6.12.114/include/dt-bindings/phy/phy-qcom-qmp.h).
- The unchanged board and retimer/mux graph are in the consumer base's
  [board DTS](../../../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc.dts)
  and [Round 8 fixups](../../../../mainline-port/arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-round8-hw-fixups-6.12.dts).

No physical TSENS version, USB calibration, external VBUS/CC state or successful
physical USB communication is inferred from these source contracts.
