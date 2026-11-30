# Exact runtime DT derivative for shared KTZ HWEN

The dedicated recipe is derive_native_hwen_dtb.py, with receipt schema
tb371fc-native-hwen-dtb-v1. It starts from the exact retained runtime board-model
DT, not the separately compiled diagnostic display DTS.

## Inputs and allowed changes

The original runtime DT is 126965 bytes, SHA-256
e3e23375aa81d35433c3186a7f612c232f58c05b513d7bdead2fc3c0f17c90a1.
The recipe pins the retained dtc executable at 176504 bytes,
63b033837339521b3f680c1ab4805f35201f8c712a9ed61615c5816de13aa209,
and the public FDT reader source at ca71975e….

It decompiles that exact DT into a new private work directory, appends path
reference overrides, and recompiles. It retains every existing node and
compares every original property byte for byte, except for exactly:

- Remove only gpio54 from the existing panel display-active pins.
- Add identical hwen-supply properties to the two existing KTZ nodes.
- Add the regulator-backlight-hwen and backlight-hwen-default-state nodes.

Both new nodes have exact property sets. The gate uses the existing TLMM
phandle and active-high GPIO54, boot-on, always-on and startup-delay-us150;
it has no invented VIN or voltage. The pinctrl state has no separate output
level. New phandles must be nonzero, unique and absent from all prior phandles;
all old phandle bytes remain unchanged.

The reservation-map address/size pairs, boot_cpuid_phys, FDT version17 and
last-compatible version16 are separately preserved. A complete direct-GPIO,
gpio-hog and active-pinctrl scan, including nested groups and ancestor status,
must identify only the gate as GPIO54 owner. GPIO33/77/78, the panel's separate
vddio supply and all board-model clock/power/IRQ/IOMMU/topology adjustments stay
byte-identical.

## Output and failure handling

Only a fresh native-display-hwen-dt-* child directly under canonical /work or
/build-hwen-91bf is accepted. Symlinked parents and occupied destinations are
rejected. The large dedicated root was explicitly approved when the original
/work filesystem could not satisfy the separate kernel-build capacity gate.

The shared bounded-child runner is the independently reviewed support9a030900.
The DT recipe records actual exit/reap, bounded logs, input file identities and
integer-nanosecond stats. Failure preserves an incomplete dt-result.json.
The original DT/tool/reader/recipe inputs must be unchanged at completion.
A future media constructor can requalify both bytes and semantic delta through
qualify_runtime_dtb; a source delta or diagnostic DT does not satisfy that
dedicated runtime receipt contract.

## Executed tests and remaining construction boundary

The [tests02 receipt](evidence/ktz8866-hwen-runtime-dt/tests02.json) and
[raw log](evidence/ktz8866-hwen-runtime-dt/tests02.log) record an actual
Python -B -O run: **11 tests passed**, no skipped cases, source before/after
identical, outer child exit0 and reaped.

These tests check the exact allowed delta and reject unrelated old properties,
extra/missing nodes, changed phandles, unequal suppliers, invented voltage/VIN,
wrong policy/delay, direct GPIO/hog conflicts, nested pinctrl conflicts,
reservation/boot-CPU/header changes and unsupported output roots. The actual
retained e3e DT is read and checked in memory; it is not modified. This source
commit does not itself claim a newly compiled runtime DT or guest execution.

After review, a separate construction can run:

    python3 -B scripts/research/system-kernel/research7-rpmh-clock/derive_native_hwen_dtb.py \
      --repo /work/continue-91bf-linux/ktz-sync-repo \
      --work /build-hwen-91bf/native-display-hwen-dt-91bf-01

The actual new DT's identity must come from its completed construction receipt.
It must accompany the new HWEN kernel and matching media before a native run.
This does not establish analog power readiness or physical board behavior.
