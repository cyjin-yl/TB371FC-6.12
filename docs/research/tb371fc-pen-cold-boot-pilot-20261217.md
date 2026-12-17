# TB371FC: isolated cold-boot pen diagnostic

2026-12-17 UTC. Source candidate only. Neither the unified signed baseline
nor any producer, DT, boot image, hardware or main branch is changed.
[The pilot patch](../../mainline-port/patches/followup/0002-input-nt36523-isolate-cold-boot-pen-trial.patch)
is not part of any image recipe.

## Evidence and limits

- The [pinned Lenovo-derived implementation](https://github.com/tb371fc-desktop/linux-android-msm-lenovo-p12/blob/7709a49f1a5db75b68ea8b35f6d46e0d945c572d/drivers/input/touchscreen/nt36xxx/nt36xxx_ext_proc.c#L1401-L1455)
  defines two selector values (0 = old, 1 = new). The enabled command
  writes four bytes at the touchscreen EVENT host register, including
  support and selector. The status acknowledgement is the command
  register becoming zero. Neither an MCU acknowledgement nor the two
  enumerated values identify the accessory generation. The source is
  Lenovo-derived, not a claim to be the exact shipping Android build.
  The known Tianma firmware has SHA-256
  `9e8642c6c0d2f27a99d64e318b9fefa41c507356008ead7c15bc4aba18c36574`.
- This path is to the existing Novatek SPI controller only. It does not
  operate the CTN730, change GPIOs, program flash, or send display DCS.
  It does not certify how the controller's internal scan circuitry or
  firmware responds to an unverified option. The normal cold probe
  already downloads the pinned Novatek code to volatile controller SRAM;
  this patch neither adds nor selects a different download.
- Stock inking and cached `fw_pen_state` 0→1→0 were observed, and
  `/proc/support_pen` reported enabled. These omit the generation.
  CTN730's attach and charge states and separate Bluetooth HID names
  cannot fill it in. Unavailable kprobe tracefs controls are not a
  reason to change Android or inspect private user data.
- [0019](../../mainline-port/backports/linux-6.12/0019-input-nt36523-fail-closed-and-release-resources.patch)
  treats pen configuration failure as fatal to the original probe and
  resume. The normal `tb371fc_pen_version` option is therefore not the
  pilot. Detection or DPR pen-mode packets alone aren't inking samples.

## What this patch changes

The read-only-at-runtime `tb371fc_pen_trial_version` is off by default
(`-1`). With an explicitly selected 0 or 1 in a **separate** approved
diagnostic recipe and `tb371fc_pen_version=-1`, the pilot waits for the
existing firmware/REK initialization, device registration and finger IRQ
enable in the original probe. It also checks awake/IRQ/transport state and
the Tianma filename, FW version 0x1a, PID 0x6068 and IC geometry 60×40.
These identity checks supplement, not replace, a pinned firmware hash.

A matching board consumes the trial once per loaded module instance,
including failures and policy rejections. It submits one host-command
SPI request (not the legacy write wrapper that retries), then polls at
most five times with 20 ms waits and no additional command writes.
Page selection and status reads retain their existing transport error
handling. No config result controls the probe return, input devices
or IRQ enable. Resume, suspend and WDT/ESD paths do not apply the trial
selector or resend a pen command for it. A controller configured but
unresponsive to status could still have changed state; a failure message
is not evidence of a hardware rollback.

## Admission and test notes for the operator

1. Stay on the known-good passive recipe unless there is an explicitly
   approved same-device diagnostic boot and verified passive rollback
   that does not depend on touchscreen input. The board's existing R38
   RAM loader is not itself proof that this signed cohort cold-starts
   and rolls back in RAM. No live rebind, module hot removal, screen
   off/blank, refresh switch, suspend, CTN tests, flash, or partition
   changes are part of this pilot. Use the exact matching signed build
   and unchanged stable display initialization. Keep the pen off the
   dock and ensure the charger driver is absent. Do not mix modules
   from another signed image.
2. Set **only the pilot selector**, once, at the first module load of
   the separate approved boot. Check its 0444 readback and new ACK/no
   ACK line. Unbind/bind does not reload module parameters. Root can
   reload a module, which would reset the atomic guard; this recipe
   deliberately does not do so. Do not try an alternative within the
   same boot. An old ACK from the preceding boot is not a receipt.
3. Check ordinary finger input before and after the pen observation.
   Run `sh scripts/research/input/read_tb371fc_pen_caps.sh` on the
   device if a capability inventory is needed; this only reads the
   exact SPI pen device's sysfs metadata. After ACK, witness the same
   undocked pen hover (`BTN_TOOL_PEN=1`, distance and zero pressure),
   make contact (`BTN_TOUCH=1`, positive and varying pressure), lift,
   and leave (`BTN_TOUCH=0`, then all tool/contact/button states clear).
   Verify separately that side buttons do not create a touch in hover.
   Save aggregate state/transition counts only, no coordinates, keys,
   raw frames, accessory ID or other input device contents.
4. Abort the trial on no ACK, read/write failure, new display or touch
   loss, unexpected WDT/ESD reset, input stuck after leave, or unexpected
   power/charger behavior. Recover with the previously verified passive
   path, not an extra unverified mode or raw command. With ACK but no
   valid native proximity/contact, classify the trial inconclusive:
   a shared firmware sequence, display state, power/battery or parser
   issue can also prevent ink. A positive witnessed trial qualifies
   one selector with that specific build and pen; it does not establish
   a generation map or readiness for general release.

## Host verification

```sh
python3 -B scripts/research/input/test_tb371fc_pen.py
python3 -B -O scripts/research/input/test_tb371fc_pen.py
python3 -B scripts/research/input/test_tb371fc_pen.py --pilot
python3 -B -O scripts/research/input/test_tb371fc_pen.py --pilot
```

The optional lane checks the real probe's source order, then runs the
real transport builder, trial handler, fault and IRQ functions in a
host fixture with independently counted fake SPI writes/status reads and
finger events. It covers both **synthetic** selectors, unsupported /
conflicting options, missing firmware identity, awake and IRQ guards,
page/transport errors, no ACK, no second write/re-arm, and a normal finger
event following each injected failure. The negative variant without the
one-shot guard failed the compiled fixture. The patch also passed
`git apply --check` after 0033 without the pressure follow-up. The
read-only inventory passed a shell syntax check and fake sysfs cases
for missing, matched, malformed and ambiguous nodes. There has been no
kernel build, CI or on-device test for this draft.

### Host source cohorts

The original 0033 command returns `-ETIMEDOUT` after its five writes,
waits and reads but has no dedicated ACK logger. The later pressure
candidate adds ACK/timeout logging and rejects impossible pressure. A
fixture that expects those messages from 0033 fails even though its
bus and return behavior is intact. Do not change production logging or
loosen the common transfer assertions to accommodate the fixture.

The runner pins both assembled driver files before choosing exactly one
contract: `--legacy` selects 0033 without the pressure patch; its
absence retains the pressure candidate and its exact logging assertions.
Both modes can be combined with `--pilot`. The common host checks still
require the timeout return, five writes/reads/waits and zero pen control
traffic with the passive default. The pressure cohort also checks actual
release on out-of-range pressure; the legacy cohort characterizes the
older unguarded result without endorsing it.

For an existing assembled tree on a permitted local checkout, use
`--source-tree <path>` with the appropriate flags. For a tree with
0033 and the pilot but no pressure follow-up, run:

```sh
python3 -B scripts/research/input/test_tb371fc_pen.py --legacy --pilot --source-tree /path/to/assembled-source
```

A mismatched source or header hash is a rejection, not evidence of a
kernel regression. The four pinned public cohorts passed under normal and
optimized Python (8 runs); exact legacy-pilot external tree readback
passed and selecting an unmatched pressure cohort failed before compile.
The unchanged mixed fixture failed the original ACK assertion against the
pinned legacy source. Mutants reducing the attempt budget, returning the
wrong timeout value, removing the passive guard, removing required logged
cohort timeout logging, or removing the pressure guard were all rejected.
A separately assembled private tree requires its own exact readback;
none was inferred from these public hashes.
