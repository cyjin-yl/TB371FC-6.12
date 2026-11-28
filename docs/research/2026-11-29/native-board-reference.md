# R7 native allocator and board reference profile

This profile prepares the matching R7 kernel, initrd and qualified Fedora root
for an eight-CPU, 8 GiB TB371FC QEMU board-model observation. Here, **native**
means the TB371FC kernel's default embedded early page-table allocator. It
does not mean a physical-tablet boot or native userspace acceptance.

**Current board run: pending in current run, no new board pass claimed.**
The implementation and focused tests below are complete; the actual run's
terminal receipt and observed frontier will be appended separately.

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
`keep_bootcon`. The legacy `r7-rpmh-v1` contract still requires
`tb371fc.early_pgtable=memblock`. The preparer's default remains
`r7-rpmh-v1`; the launcher's default remains `r5-frozen-v1` with firmware
profile `none`, no explicit HYP timer route and no PDC reference override.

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

## Matching actual inputs

The following identities come from the actual native-pgtable build,
construction and successful generic-virt receipts. The final root is the
post-generic-VM image, not the earlier unbooted construction image.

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

The native plan's boot arguments can retain the observed diagnostic console
and use this complete example:

```text
earlycon=qcom_geni,0xa90000 console=ttyMSM0,115200n8 rdinit=/init.tmpfs rd.tb371fc.early-selinux=1 rd.tb371fc.tmpfs-root=1 root=LABEL=tb371fc-r7-f45 rw rootwait enforcing=1 module.sig_enforce=1 loglevel=8 panic=0 nokaslr initcall_debug keep_bootcon
```

There is deliberately no allocator override. The existing rejection of
`init`, SELinux/security/LSM, `rodata`, memory-map and DT handoff overrides
remains in force.

```sh
set -eu
NATIVE_PLAN=/absolute/path/to/staged-native-plan.json
NATIVE_INPUTS=/absolute/path/to/new-native-inputs
NATIVE_RUN=/absolute/path/to/new-native-run

python3 -B scripts/research/prepare_r7_second_stage_inputs.py \
  --plan "$NATIVE_PLAN" --out "$NATIVE_INPUTS" \
  --input-profile r7-native-embedded-v1 \
  --build-result-sha256 dd7bde9c360b797cbe5563b1237d60e56c82b07ab6e00534113ce36247662b97 \
  --construction-result-sha256 9be5aec04c09aff0bbea5a63e9f1cb5cfb0e20dee205fea6712c44939e7c0491 \
  --generic-vm-result-sha256 b4189a6d19b16a9d6e29f281e412e0b4ce593bedcbe09a522ea9d0a4cef6071d

NATIVE_CONTRACT_SHA=$(python3 -c \
  'import json,sys; print(json.load(open(sys.argv[1]))["input_contract"]["sha256"])' \
  "$NATIVE_INPUTS/qualification.json")

python3 -B scripts/research/launch_second_stage.py \
  --manifest "$NATIVE_INPUTS/input-manifest.json" --out "$NATIVE_RUN" \
  --input-profile r7-native-embedded-v1 \
  --input-contract "$NATIVE_INPUTS/input-contract.json" \
  --input-contract-sha256 "$NATIVE_CONTRACT_SHA" \
  --firmware-profile linux-native-reference-v2 \
  --hyp-timer-ppi 10 --run-seconds 120
```

Output directories are exclusive: use a fresh directory for each attempt.
The launcher starts paused, checks the loaded layout, full firmware bytes and
selected QOM values, then permits the bounded observation. Its default
`--run-seconds 0` never issues `cont`. The root disk uses `snapshot=on`.
A layout-gate pass alone is not a board boot or userspace pass.

## Focused validation

All **75 focused tests** passed: 28 input/preparation, 31 launcher and 16
firmware methods. They exercise the actual Python validators with small file
fixtures and FakeProcess/FakeQMP, including full synthetic firmware bytes,
native allocator override rejection, old-default compatibility, automatic
single PDC selection, wrong/missing/incorrectly typed readbacks, changed
firmware tails, ROM/DT violations and rejection before `cont`.

These are fixture tests plus a separate review of the actual receipts above;
they did not perform a new QEMU or physical board run. Existing generic-virt
success qualifies the matching input chain only. The current formal board
run remains pending in this revision.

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
