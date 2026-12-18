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

## Seven explicit software model inputs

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
qcom-sm8250-dp-host.enabled-reference=on
```

The `boot-handoff-awake` input is an **authored reference assumption**.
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

## Explicit DPH1 host-control input

The retained full DT already enables
`/soc@0/display-subsystem@ae00000/displayport-controller@ae90000`.
The native MSM bind path can register the DP AUX I2C adapter and run
`dp_pm_runtime_resume`. For external DP that callback enables the
core clocks, resets the host controller, rewrites IRQ masks and initializes
the AUX control bank. The fixed driver starts the reset with a read of
AHB resource 0 plus `REG_DP_SW_RESET` (`0x10`); its declared physical
address is `0x0ae90010`. This is a source-derived address, not a decoded
fault instruction or observed fault address.

DPH1 is an existing, default-off finite software model. The seventh global
explicitly enables it only with the existing native MDSS selector. QOM
applies the global during device initialization, before the board decides
whether to map the AHB and AUX windows. No new model, machine option,
guard exception, reset/power value or private callback is introduced here.
The source configuration binds the exact ordered seven globals at build
and run; old six-global MDSS build records cannot silently select this path.
Non-MDSS commands retain their previous argv.

The additional DT preflight requires the unique enabled DP declaration,
the original compatible pair, identity-mapped MDSS child bus and all five
unchanged register windows:

| DT resource | Base | Size | DPH1 support |
| --- | --- | --- | --- |
| AHB | 0x0ae90000 | 0x200 | Finite reset/IRQ control |
| AUX | 0x0ae90200 | 0x200 | Finite host control, no peer transport |
| LINK | 0x0ae90400 | 0x600 | Not mapped by DPH1 |
| P0 | 0x0ae91000 | 0x400 | Not mapped by DPH1 |
| P1 | 0x0ae91400 | 0x400 | Not mapped by DPH1 |

The DP interrupt parent must be the actual MDSS phandle with hardware
interrupt 12. Its five clock specifiers must reference the actual DISPCC
phandle with IDs `0, 12, 18, 21, 26` and names
`core_iface`, `core_aux`, `ctrl_link`, `ctrl_link_iface`, `stream_pixel`.
Its power-domain specifier must reference the actual RPMh MMCX provider,
ID 6. Provider phandle owners must be unique; a matching legacy alias on
the same provider is allowed. Missing, duplicated or changed resources
and wrong parent identities are rejected.

The fixed external-DP branch is required: a direct `aux-bus/panel`
child, including unit-address variants or a disabled panel, is rejected.
The driver selects eDP from that child's presence, and eDP resumes the
PHY on a different path. This preflight does not modify the original PHY,
endpoint, clock, IRQ, power-domain, OPP or other full-tree declarations.
The returned `dp_host` object is explicitly a source/DT declaration;
its runtime, AUX-transport and display qualification flags remain false.

The board connects DPH1 to the existing MDSS power provider, DISPCC AHB
and DP AUX clocks, and MDSS child IRQ input 3 (hardware bit 12). MMIO still
requires known/on power and both live clocks; invalid width, alignment,
gated accesses and unsupported registers return errors. The driver's
host-init function does not propagate its core-clock-enable return code,
so this source change alone cannot prove that the clocks actually enabled.
The existing reset bit, IRQ-mask and AUX configuration state are reused.

DPH1 has no sink, external HPD event source, AUX transaction completion,
link training, pixel engine or analog PHY readiness. AUX GO remains
unsupported and the enabled profile blocks migration. No DP PLL is
enabled by this change. A successful parent PM observation is still not a
native DP, display or GPU qualification, and any later unsupported access
must remain a real failure.

The run record appends the actual bytes/SHA256 identities of these four
sources to the existing `native_mdss_model_sources` dictionary. The
orchestration layer must include and pin them in its source list and
compare the same launch/run identities and final retention; this consumer
does not create a second source loader or a new artifact cohort.

| Fixed QEMU 4409e9e210450043bd01065cbf1c2e7ce7e553c3 source | Bytes | SHA256 |
| --- | ---: | --- |
| hw/display/qcom-sm8250-dp-host.c | 14008 | 15c3d09602e1221dcd5a08c4da39055d720f1f6be92d63df21153d4db3b1ed30 |
| hw/display/qcom-sm8250-dp-host-core.c | 5655 | 0867d4e6caca844a3770bd5fd81c2cc5ffeaaa9aa38d44733fe07c9b648f9777 |
| include/hw/display/qcom-sm8250-dp-host.h | 739 | 7965ea6e2f0f88647f5dca77568e31ea87142363ccd90054279c89d25bd45eb3 |
| include/hw/display/qcom-sm8250-dp-host-core.h | 1904 | a5a1ec75113ee32b46b82587e6b3e557ea701c6840bb5c3e5f3fd956b9d08985 |

Source basis: fixed Linux v6.12.114
[dp_catalog.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/dp/dp_catalog.c),
[dp_display.c](https://github.com/gregkh/linux/blob/85d82e0d7c2dfd3e75d34f35b7ebbf41f45c9c4e/drivers/gpu/drm/msm/dp/dp_display.c)
and the existing SM8250 DT/bindings above; fixed QEMU
[board mapping](https://github.com/cyjin-yl/qemu-tb371fc/blob/4409e9e210450043bd01065cbf1c2e7ce7e553c3/hw/arm/lenovo-tb371fc.c),
[DPH1 model](https://github.com/cyjin-yl/qemu-tb371fc/blob/4409e9e210450043bd01065cbf1c2e7ce7e553c3/hw/display/qcom-sm8250-dp-host.c)
and its existing
[finite reference contract](https://github.com/cyjin-yl/qemu-tb371fc/blob/4409e9e210450043bd01065cbf1c2e7ce7e553c3/tb371fc/docs/dp-host-reference.md).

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

`test_native_mdss_consumer.py` contains 19 authored methods. They exercise
the production input, graph, header, DT contract, parser and retention
functions with owned format-only bytes. Negative cases cover default-mode
separation, typed selectors, plan corruption, real parent-chain declarations,
module/load failures, wrong provider ownership, canonical integers, native
predecessor ordering, CRLF and malformed records, request/restore errors and
changed serial/header/module/source identities. The three appended DP methods
cover the exact seven-global build/run contract, all five resources and their
IRQ/clock parents, ambiguous phandles, MMCX mismatches and the eDP branch.
The existing command method is renamed from six to seven globals; its original
reverse-argv proof is retained. The existing L3 diagnostic run fixture only adds
the four DP source files needed by the real source-identity read, without
changing its strict failure, seven-FD or finally-retention assertions.
These tests do not execute a module, AF_ALG request, sysfs PM operation or guest.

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
