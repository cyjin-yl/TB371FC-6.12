# Native MDSS parent and runtime-PM observations

This is an explicit source path for the MSM28 bundle. It appends genuine Linux
module loading and standard sysfs observations to the existing CPUFreq, USB,
UFS and native QCE/BWMON consumer. It does not qualify a display, GPU, physical
handoff, MMCX hardware state, UBWC programming, IRQ delivery or ICC convergence.

The default is off. No existing 15-, 21- or 23-module invocation selects it.
The original full DT, 600-second outer QEMU deadline, seven inherited launch
descriptors, fresh 64 MiB UFS fixture and strict CPU-to-L3 acceptance remain.
The original KTZ module is still loaded by its existing later checks, not by
this append. No DT node is disabled, no sync callback is forced, and no
`modeset=0` argument is introduced.

## Explicit inputs and build/run contract

Both build and run require `--native-mdss` together with the existing explicit
`--native-qce-bwmon`, `--usb-reference`, `--ufs-reference`,
`--usb-synthetic-model-inputs` and allowed `--native-qce-smmu-sid`.
The build also requires `--cpufreq-reference` and its existing explicit TSENS
inputs. A run cannot silently downgrade inputs compiled with MDSS enabled.

The public cohort is `usb-qce-hash-bwmon-msm28-v1`: 28 signed module leaves,
34 authenticated public leaves, and the manifest itself. The unchanged
MSM input checker reads the actual configuration, Image IKCONFIG,
modules.builtin and producer statements. It does not rerun CMS, modinfo,
depmod or private-baseline verification. The producer remains responsible
for its original same-Image signing, ABI and dependency checks.

The runtime additionally requires these actual retained configuration values:

| Configuration | Required value | Purpose |
| --- | --- | --- |
| CONFIG_SM_DISPCC_8250 | y | DISPCC is a built-in supplier |
| CONFIG_QCOM_RPMHPD | y | RPMh power-domain provider is built-in |
| CONFIG_DRM_MSM | m | MSM is actually loaded from the same bundle |
| CONFIG_DRM_MSM_MDSS | y | MDSS parent code is included in MSM |
| CONFIG_PM | y | Standard runtime-PM interface |
| CONFIG_PM_GENERIC_DOMAINS | y | Existing domain supplier path |

It also requires exactly one entry for each of
`drivers/clk/qcom/dispcc-sm8250.ko` and
`drivers/pmdomain/qcom/rpmhpd.ko` in modules.builtin, with or without the
normal `kernel/` prefix. These are runtime input checks, not defaults inferred
from Kconfig. This source checkpoint does not claim a particular future
MSM28 artifact has passed them.

`native_mdss_plan` derives the actual MSM-root dependency closure from the
authenticated 28-module graph. It appends only modules not already attempted
by the USB and QCE/BWMON segments. A shared DRM module is not loaded twice.
The plan is not a hard-coded nine-node historical inventory. The complete
graph is checked for unknown dependencies, normalized duplicates and cycles;
the generated header reconstructs dependency masks and the MSM-root mask.
The total attempted module inventory is bounded by 28 and excludes KTZ.

Three generated headers bind the same manifest to their segments:
`usb-module-plan.h`, `native-qce-bwmon-plan.h` and
`native-mdss-plan.h`. The latter contains only actual plan identities,
module rows and masks. It does not encode an observed driver state.
All 28 original signed module bytes and the existing independent AF_ALG
probe remain leaves in the original initramfs descriptor. MDSS adds no fd.

## Six explicit software model inputs

Only this selector adds the following globals and removes the single
`disp_cc_sm8250_driver_init` blacklist entry. The other blacklist entries,
including VIDEOCC and GPUCC, remain unchanged.

```text
qcom-sm8250-dispcc.enabled-reference=on
qcom-sm8250-dispcc.lucid-status-reference=on
qcom-mdss-gdsc.enabled-reference=on
qcom-sm8250-mdss-ubwc.enabled-reference=on
qcom-sm8250-mdss-rsc.enabled-reference=on
qcom-sm8250-mdss-rsc.boot-handoff-awake=on
```

The last input is an **authored boot-handoff-awake reference assumption**.
It is not a measured tablet register or proof of a hardware wake request.
The model-only launcher continues to validate the entire normal TCG argv.
This consumer does not use the component test's disconnected MMCX fixture,
QTest input, private model callback or register pokes.

The original DT comparison still binds every hardware property. An additional
narrow check requires the actual power-domain chain:

```text
MDSS display-subsystem@ae00000 → DISPCC MDSS_GDSC (0)
DISPCC clock-controller@af00000 → RPMh MMCX (6)
```

The RPMh provider is the real
`/soc@0/rsc@18200000/power-controller` node, and DISPCC retains its
`opp-table/opp3` required OPP. MDSS retains the four clock names,
both memory interconnect names, SPI83 and its original register range.
These are source/DT declarations; they do not observe MMCX or ICC state.

## Native PID1 sequence and finite protocol

After the existing USB, UFS and native QCE/BWMON segments, PID1 performs:

1. One `finit_module` attempt for each remaining MSM dependency in its real
   dependency order. It records open, load and close return codes separately.
   A failed dependency prevents a dependent attempt; `-125` denotes an
   unattempted operation. No `-EEXIST` result is promoted to a successful load.
2. A bounded poll of three exact platform provider joins. Each observation
   joins the driver directory entry to its device path, OF node, driver link
   and module owner. MSM also requires its module's `initstate` to be
   `live\n`. The two built-in providers require an absent module link in
   addition to the retained configuration and built-in inventory.
3. If the MSM closure and all three joins succeeded, read the MDSS parent's
   actual `power/control` and `power/runtime_status`.
4. If the original control is exactly `auto\n` or `on\n`, write
   `on\n` once through the normal sysfs file; record the open, write and
   close results; then read both attributes again.
5. Attempt to restore the exact original control even when the request's
   open, write or close failed, or its write was short. Read both attributes
   again. If the original control could not be read, no power write is made.

| Role | Exact OF node | Driver | Owner |
| --- | --- | --- | --- |
| RPMh power | /soc@0/rsc@18200000/power-controller | qcom-rpmhpd | built-in |
| DISPCC | /soc@0/clock-controller@af00000 | disp_cc-sm8250 | built-in |
| MDSS parent | /soc@0/display-subsystem@ae00000 | msm-mdss | module msm |

`TB371FC_NATIVE_MDSS_V1` emits `23 + M` records, where M is the actual
remaining MSM module count. Its bounded record grammar includes configuration,
module outcomes, three provider identities, the observation window, five PM
records and a terminal record. There is no unrestricted raw sysfs value.

The parser requires complete bounded UTF-8 serial bytes, a unique marker
per selected line, exact fields, canonical decimal integers, an optional
normal printk timestamp, and at most one transport trailing CR. It rejects
duplicate, reordered, truncated or oversized observations. The MDSS
configuration line must follow the actual native probe process record;
its monotonic start must be no earlier than the native observation window's
completion. This prevents an earlier segment being relabelled as the append.

The existing atomic `/dev/kmsg` record writer is reused. No intermediate
success line is a replacement for the final retained raw serial identity.
Subdriver diagnostics stay in the same complete serial snapshot.

## What the independent child can establish

The `mdss_native` child passes only after all of these are checked:

- The actual same-cohort MSM closure loads and exact provider joins.
- A complete request write, followed by observed `control=on` and
  `runtime_status=active`.
- A complete restore write, followed by the original control and a normal
  runtime status. Restoring `auto` does not imply suspended; remaining
  active is permitted.
- The original boot/PID1 observations, same serial snapshot, all module
  bytes, original source/build/probe/header named-file captures and the
  separate MDSS header capture remain unchanged at the final check.

The MDSS result does not depend on another child's `passed` boolean.
It uses the actual preceding module records for shared dependency masks.
A QCE request failure or strict CPU/L3 failure does not erase otherwise
valid MDSS observations. Each domain's result is retained independently
in the existing `finally` path. No MDSS result updates the three global
guest-completion flags, and the original strict overall acceptance is
unchanged except that an explicitly selected MDSS child must also pass.

An already active parent is reported as already active. It does not
demonstrate that this request executed a new resume callback.
A successful sysfs write alone is insufficient: the fixed kernel
`control_store` returns the input length even when the synchronous resume
path leaves an error. This is why the runtime status is read separately.

A synchronous kernel runtime-PM call can block. No signal-only or read
timeout is claimed to guarantee restoration or completion. The unchanged
outer QEMU deadline is 600 seconds; if it expires, incomplete observations
remain failed. A request that never returns cannot be guaranteed to restore.

The following remain false even when the observation child passes:
`runtime_resume_callback_observed`, `mmcx_hardware_state_observed`,
`ubwc_configuration_observed`, `icc_convergence_observed`,
`irq_delivery_observed`, `child_driver_success_inferred`,
`native_display_qualified`, `native_gpu_qualified`,
`physical_handoff_measured`, `physical_hardware_tested` and
`full_dt_qualified`. No framebuffer, modeset, vblank, panel or GPU workload
is part of this piece. Same-run model transaction evidence would be a
separate contract.

## Fixed primary source basis

All Linux links below use
[85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e (v6.12.114)](https://github.com/gregkh/linux/tree/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e).

| Source | Used contract |
| --- | --- |
| [msm_mdss.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/msm_mdss.c) | Parent probe/resource joins and runtime resume/enable operations |
| [msm_drv.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/msm_drv.c) | MSM registers several subdrivers; parent success does not qualify them |
| [dispcc-sm8250.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/clk/qcom/dispcc-sm8250.c) | Exact driver identity, clocks and GDSC provider |
| [gdsc.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/clk/qcom/gdsc.c) | Software-on, retention and hardware-control sequence |
| [rpmhpd.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/pmdomain/qcom/rpmhpd.c) | Actual RPMh provider and driver identity |
| [sm8250.dtsi](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/arch/arm64/boot/dts/qcom/sm8250.dtsi) | Unmodified MDSS/DISPCC/RPMh parent and resource declarations |
| [qcom,rpmhpd.h](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/dt-bindings/power/qcom,rpmhpd.h) | MMCX domain index 6 |
| [qcom,dispcc-sm8250.h](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/include/dt-bindings/clock/qcom,dispcc-sm8250.h) | MDSS GDSC index 0 |
| [power/sysfs.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/base/power/sysfs.c) and [power/runtime.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/base/power/runtime.c) | Standard control writes and independent runtime status |

The QEMU property names and authored handoff boundary were read from
[172eb8ed72c7a7fe4fb3de34c00e8ee944b0f1f9](https://github.com/cyjin-yl/qemu-tb371fc/tree/172eb8ed72c7a7fe4fb3de34c00e8ee944b0f1f9),
in `hw/misc/qcom-sm8250-dispcc.c`, `qcom-mdss-gdsc.c`,
`qcom-sm8250-mdss-ubwc.c`, `qcom-sm8250-mdss-rsc.c` and the existing
`tb371fc/scripts/model_only.py`. No QEMU source or guard is changed here.

## Ordinary host fixtures and required source-CI compilation

`test_native_mdss_consumer.py` contains 16 authored methods. They exercise
the production input, graph, header, DT contract, parser and retention
functions with owned format-only bytes. Negative cases cover default-mode
separation, typed selectors, plan corruption, real parent-chain declarations,
module/load failures, wrong provider ownership, canonical integers, native
predecessor ordering, CRLF and malformed records, request/restore errors and
changed serial/header/module/source identities. These tests do not execute a
module, AF_ALG request, sysfs PM operation or guest.

The old tests and C compile targets must remain. The new macro branch needs
an additional compile-only target because old profiles leave
`CONSUMER_NATIVE_MDSS=0`. The workflow integration can generate authored
headers in an external temporary directory with:

```python
from pathlib import Path
import test_native_mdss_consumer as fixture

out = Path(EXPLICIT_TEMPORARY_DIRECTORY)
bundle = out / "icc-bundle"
bundle.mkdir(parents=True)
inputs = fixture.input_fixture(bundle)
for name, raw in fixture.compile_headers(*inputs).items():
    (out / name).write_bytes(raw)
```

Compile the actual `mm8013_ktz_consumer_init.c` with the existing AArch64
freestanding flags and the same CPUFreq/ADC28/TSENS/USB/UFS/native-QCE-BWMON
macros. Add `-DCONSUMER_NATIVE_MDSS=1` and include all three generated
headers. The explicit synthetic TSENS definitions, profile/model strings,
static link, no libc and `_start` entry remain the existing source-CI
contract. The header fixture defaults to an inert authored AArch64 ELF format sample.
The CI integration can instead pass the already compiled standalone probe
bytes as the second argument to `input_fixture`, verify that earlier ELF
identity, and bind that actual compile output into all generated headers.
Neither choice executes the probe or claims kernel/signature qualification.

Ordinary source checks are the normal and optimized Python invocation of
this new test file. This document and checkpoint describe authored checks;
no local tests, compiler, guest or CI were run while producing them.
