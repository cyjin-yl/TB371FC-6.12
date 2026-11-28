# R7 native allocator and board reference profile

This profile prepares the matching R7 kernel, initrd and qualified Fedora root
for an eight-CPU, 8 GiB TB371FC QEMU board-model observation. Here, **native**
means the TB371FC kernel's default embedded early page-table allocator. It
does not mean a physical-tablet boot or native userspace acceptance.

**The first formal board run executed on November 29 (06:19–06:21 CST).**
Preparation and the paused load gate passed; the guest then failed in PID 1.
The controller preserved exit code 3, the full log and clean QEMU shutdown.
The follow-up merges R7 PR28/29 and fixes the observed early-init contract.
The new PSCI/portable-bootstrap chain requires its own actual qualification.

## Input and model contracts

`r7-native-embedded-v1` requires the completed `generic-vm-verified-v1` root
phase and retains the existing complete build, module/signature/ABI,
construction, generic-VM and file-identity checks. It additionally binds the
4,110-page, 4 KiB-page allocator for the 8 GiB span to the reviewed patch,
actual-source regression, complete source inventory and loaded Image. The
qualified `arch/arm64/mm/mmu.c` is 46,501 bytes, SHA-256
`916dc632ea8f337dc4ca3a0fe86e692e76cdea1daa1e93a386a0e2ba58997d55`.
The permanent BSS pool remains part of the Image memory footprint; full
read-only-data protection remains enabled. Source qualification does not
measure live pool occupancy.

The native profile rejects **every** `tb371fc.early_pgtable` override, including
normalized aliases, and requires exactly one bare `initcall_debug` and
`keep_bootcon`. The upstream legacy `r7-rpmh-v1` contract accepts the default allocator or
one canonical `tb371fc.early_pgtable=memblock` diagnostic selection. The preparer's default remains
`r7-rpmh-v1`; the launcher's default remains `r5-frozen-v1` with firmware
profile `none`, no explicit HYP timer route, PDC reference override or PSCI
idle policy.

Both R7 profiles require exactly one `selinux=1` and reject `nokaslr` and its
assignment forms. The fixed kernel has `CONFIG_RANDOMIZE_BASE=n`; an unknown
bare token is passed to PID 1. Native additionally requires the portable
SELinux loader bound by a completed constructor and successful generic VM.
Old V4 is rejected even if its old generic-virt evidence chain passed.
Portable mode keeps policy loading and Enforcing mode mandatory; the
generic-only audit printk observation remains mandatory in the generic
qualification driver and is absent from native board arguments.

`linux-native-reference-v2` retains the exact `linux-reference-v1` RPMh, AOP,
SMEM and TCSR selection, then formalizes the fixed provider group from the
recorded native diagnostic controller (SHA-256
`04d98f2498c22fd769a19b18b64548ab04d360521737c58e48d9a46af3a924a0`).
It adds four machine options for SPMI reference mode, GENI I2C, virtual PRNG
and legacy STM DEVARCH, plus 24 fixed non-PDC global settings. These cover
the existing reference clocks, power domains, NoC, SMMUv500, TSENS, EPSS,
display/video PLLs, LLCC, statistics, GENI and QCE/BAM providers. The exact
ordered list is in
[`second_stage_firmware.py`](../../../scripts/research/second_stage_firmware.py);
there is no arbitrary extra-global passthrough.

V2 automatically selects PDC `reference-version=0x20000`. The launcher adds
that global exactly once, including when `--pdc-reference` is also supplied.
Before any `cont`, it reads `/machine/pdc` through QMP and requires integer
`reference-version == 131072` and integer `num-pins == 138`. The result
distinguishes effective `pdc_reference` from `pdc_reference_requested`.
`--hyp-timer-ppi 10` remains a separate explicit setting with its own paused
readback. PDC 2.0, SMMUv500 2.0, TSENS 25 degrees Celsius and the other
reference states are synthetic model choices, not measured tablet identities
or temperatures. A property readback does not prove interrupt delivery or
individual provider behavior.

The new `--psci-cpuidle-reference` boolean defaults off. It appends only
`psci-cpuidle-reference=on` and requires a true boolean readback from the
same property on `/machine` while paused, before `cont`. Missing, false,
wrong-type and transport-error results reject the gate. Its contract comes
from QEMU PR74 head `eb361b1ae87b953e0657013866fa21fae08b9041`. A custom binary
using the unrelated `psci-extended-state` property is not interchangeable.
Property readback establishes the selected virtual policy, not physical
suspend/resume behavior.

Both reference profiles retain the same complete firmware-byte gate:

| Region | Address | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| command-db | `0x80860000` | 131072 | `416efcf69817cc7b0465a33724bace31e576040b3ec775e0a184a2d051f8c6f8` |
| aop-msgram | `0x0c300000` | 4096 | `7710db6e1ce6a491cfcc437385464af84fa2bcf272c65575171d88f7dd4fa2a4` |
| smem | `0x80900000` | 2097152 | `ffb04af24ae4463ce841fee8f340ae0b1da5c7c72d102784a8689bc1cd904a3d` |

The gate checks all 2,232,320 bytes, the exact ROM inventory and the permitted
DT reservation change while the machine is paused. The recorded profile is
the selected v1 or v2 name. V1's arguments and all three byte identities are
unchanged.

## Historical inputs of the completed first run

These identities record the completed first attempt for comparison. They
are not the new PSCI/portable launch recipe. The final root was the
post-generic-VM image.

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| `Image` | 41103368 | `099969cd00d6918791bb4765cc4ea6e522d19f8d0bf9542694916c6ca3d865a9` |
| `initramfs-production-qualified.img` | 32534224 | `8917e71d14449f2fe1152e987eee4bb74f4a39a22acb1c26a8915d563d1de1b9` |
| Final raw rootfs | 4294967296 | `26f53ce8ea9d2d1108d80f7f2781e9f7aa3cffb60bfd7512ec33884db6693162` |
| `build-result.json` | 35429 | `dd7bde9c360b797cbe5563b1237d60e56c82b07ab6e00534113ce36247662b97` |
| `r7-construction-result.json` | 46808 | `9be5aec04c09aff0bbea5a63e9f1cb5cfb0e20dee205fea6712c44939e7c0491` |
| `r7-generic-vm-result.json` | 8494 | `b4189a6d19b16a9d6e29f281e412e0b4ce593bedcbe09a522ea9d0a4cef6071d` |

The source work names are `r7-rpmh-clock-native-pgtable-cf805-01` and
`fedora-r7-system-native-pgtable-cf805-01`. Reviewing these receipts does not
replace full qualification of the staged files. Preparation hashes the
complete rootfs and verifies the full bundle/receipt closure before reporting
`verified`; it never starts QEMU or auto-activates a contract.

## CLI

Run from the repository root inside the existing admitted execution wrapper.
Replace the absolute example paths with the staged plan and fresh output
paths. The plan contains `kernel_bundle`, `construction_bundle`, an integer
`kernel_load_base` (the recorded diagnostic used `0xa0000000`), `bootargs`,
and `files` with absolute paths for `qemu`, `kernel`, `dtb`, `initrd`, `config`,
`certificate` and `rootfs`. Both bundles must already have their complete
qualified inventories. Use the derived stage-two DTB; the allowed derivation
changes only the native memory `reg` value.

The VT fallback supplies an openable console in the current board-model
diagnosis. Actual UART registration still needs verification. Use:

```text
earlycon=qcom_geni,0xa90000 console=tty0 rdinit=/init.tmpfs rd.tb371fc.early-selinux=1 rd.tb371fc.tmpfs-root=1 root=LABEL=tb371fc-r7-f45 rootfstype=ext4 rw rootwait selinux=1 enforcing=1 module.sig_enforce=1 loglevel=8 panic=0 initcall_debug keep_bootcon
```

There is deliberately no allocator override. The existing rejection of
`init`, conflicting SELinux/security/LSM, `rodata`, memory-map and DT handoff overrides
remains in force.

```sh
set -eu
NATIVE_PLAN=/absolute/path/to/staged-native-plan.json
NATIVE_INPUTS=/absolute/path/to/new-native-inputs
NATIVE_RUN=/absolute/path/to/new-native-run
# Set these from the completed matching PSCI/portable/generic VM receipts.
# Do not use the historical inputs table for the new candidate.
NATIVE_BUILD_SHA=replace_with_completed_build_receipt_sha256
NATIVE_CONSTRUCTION_SHA=replace_with_completed_portable_construction_sha256
NATIVE_GENERIC_SHA=replace_with_successful_matching_generic_vm_sha256

python3 -B scripts/research/prepare_r7_second_stage_inputs.py \
  --plan "$NATIVE_PLAN" --out "$NATIVE_INPUTS" \
  --input-profile r7-native-embedded-v1 \
  --build-result-sha256 "$NATIVE_BUILD_SHA" \
  --construction-result-sha256 "$NATIVE_CONSTRUCTION_SHA" \
  --generic-vm-result-sha256 "$NATIVE_GENERIC_SHA"

NATIVE_CONTRACT_SHA=$(python3 -c \
  'import json,sys; print(json.load(open(sys.argv[1]))["input_contract"]["sha256"])' \
  "$NATIVE_INPUTS/qualification.json")

python3 -B scripts/research/launch_second_stage.py \
  --manifest "$NATIVE_INPUTS/input-manifest.json" --out "$NATIVE_RUN" \
  --input-profile r7-native-embedded-v1 \
  --input-contract "$NATIVE_INPUTS/input-contract.json" \
  --input-contract-sha256 "$NATIVE_CONTRACT_SHA" \
  --firmware-profile linux-native-reference-v2 \
  --hyp-timer-ppi 10 --psci-cpuidle-reference --run-seconds 120
```

Output directories are exclusive: use a fresh directory for each attempt.
The launcher starts paused, checks the loaded layout, full firmware bytes and
selected QOM values, then permits the bounded observation. Its default
`--run-seconds 0` never issues `cont`. The root disk uses `snapshot=on`.
A layout-gate pass alone is not a board boot or userspace pass.

## Validation and actual execution

The merged input module passed 32 tests and the launcher passed 37 tests.
These exercise Python validators with small fixtures and FakeProcess/FakeQMP.
A separate synthetic native CLI invocation ran argument parsing, preparation
and verification successfully without starting QEMU. Thirteen upstream
construction/generic functions remain AST-identical to R7
`453466c0490d79de5cc9f07f8412ca97950ce195`. The existing native allocator
binding and frozen firmware SHA
`cb006fe7e2c84e07712242a0e5e38f1f468fec5fb4260495d588f6f5a590066b`
remain intact. These source checks do not replace a new guest run.

The first formal run used published `46ac1be3` and qualified PR73 QEMU.
It ran from `2026-11-28T22:19:21Z` through `22:21:46Z` in
`/work/native-board-reference-90de-20261129-01`. Preparation returned 0 and
verified the complete root and evidence closure. Paused layout, complete
firmware bytes and selected QOM readbacks passed. After `cont`, the kernel
reached `/init.tmpfs`, reported unknown `nokaslr`, and passed that token as
a PID1 argument. The entry rejected it and the kernel panicked with
`Attempted to kill init!`.

The launcher and outer controller both returned 3. QMP quit completed and
the child was reaped with QEMU return code 0. No forced termination or kill
was needed; inputs and sources stayed unchanged. The emulator's zero process
status therefore did not erase the guest failure.

| Receipt | Bytes | SHA-256 |
| --- | ---: | --- |
| `execution-result.json` | 1496 | `8e35063ae3b28d4fef738ac541c1f4e7208f7ee83f896300356a304b19adcaaf` |
| `prepared/qualification.json` | 8023 | `fa2d7a6f9199ad5cd59d5f5ea3db87e2b81e9e39eeeccecd757edc67d5df4978` |
| `board-run-01/result.json` | 101651 | `4f371d6f0af7f2f6a49d3400409d568c31bcd1630f149fdc8e8dbd4f0052b32f` |
| `board-run-01/serial.log` | 192802 | `23593ac95c1e06260d2247df94a0eceb3d4698becf2e0c41c22a311a281c9512` |

The exact stage0 source first checks PID1, root and zero arguments, then its
five explicit switches. Missing `selinux=1` was a second independent failure.
The later waiter opens `/dev/console` and requires a 5:1 character device;
earlycon alone cannot satisfy that requirement.

Subsequent retained development runs with a corrected entry reached initrd
systemd but timed out waiting for the root LABEL. A later custom PSCI binary
failed during AMBA identification. Those runs and their diagnostic module
repack do not qualify the new constructor/generic/native chain. All boot,
userspace and physical acceptance fields stay false until their corresponding
actual acceptance completes.

## PS5169 source integration and observed topology

This work carries the existing **12-path PS5169 source-history integration**;
it does not activate that driver in the qualified R7 runtime. The driver's
component build and source tests do not establish its presence in the R7
module contract or its operation on the tablet.

A bounded read-only capture from the connected TB371FC found
`/soc/i2c@a84000/hq_redriver@28`, compatible `hq_redriver,ps5169`, address
`0x28`, and `extcon = <0x665 0x665>`. Live sysfs confirmed `3-0028` named
`ps5169` bound to the vendor driver `ssusb redriver hq`. That is evidence of
the running vendor configuration. It is not a binding to the new
`parade,ps5169` driver. The separate historical `redriver@1c` node was
present but its `6-001c` device was unbound.

The actual PS5169 node has no reset GPIO/polarity, 1.8 V supply phandle or
connector/PHY endpoints. Its shared legacy extcon points to the PM8150B
PD PHY; this cannot establish a modern lane graph. A nearby PHY's 1.8 V
regulator and a binding example's GPIO must not be assigned to PS5169 by
inference. No I2C or sysfs writes, reboot, mount or storage capture were
performed.

The complete FDT was hashed in device memory: 973,052 bytes, SHA-256
`5114262a0dea5ef82b53db69b3d489ddbe57040e1a50b57365e87a28d2946207`.
The retained evidence is a filtered semantic extract, not a complete local
raw-FDT capture; the initially truncated transfer and the parser's nonzero
padding diagnostic were preserved. Diagnostic parsing did not qualify this
FDT as a formal launcher input. Reset, supply, graph and matching runtime
module evidence remain necessary before claiming new PS5169 activation.
Their absence does not block the separately qualified native/PDC board run.
