# Public baseline source reconstruction — prepared, not executed

This preparation restores a separate physical copy of the historical public
baseline. The survivor is the original HWEN source tree at
/build-hwen-91bf/r7-rpmh-clock-display-hwen-91bf-01/linux. The output is a fresh
/build-hwen-91bf/hwen-control-recovery-01/recovered-baseline01/linux. The original
source and the sibling out cache are not mutation targets. No build, modules,
private key, media, guest, or former /work directory is recovered by this recipe.

## Exact inverse

The reviewed 0024 patch (5513 bytes, 139207c8...) modifies exactly
drivers/video/backlight/tb371fc-ktz8866.c and drivers/video/backlight/Kconfig.
A real reverse patch must recover their full expected 5311/5e52309b... and
14531/3923e7bb... identities. The patch contains no DTS change.
The copied arch/arm64/boot/dts/qcom/sm8250-lenovo-tb371fc-display-hwen-test-6.12.dts
is separately admitted as 1492/a713934b... and unlinked only in the new target.
The other source entries are preserved; a final real frozen inventory must be
exactly 17407164/e53f5933....

The fresh source-before.json must first match 17407395/7a6c83e1.... Only then
may cp -a --reflink=auto copy SOURCE to the absent target. Frozen helper
9a030900 isolated_copy checks distinct source/target inode pairs for every
inventory entry. Reflink extents are permitted; source-file hardlink aliases
are not. A pure in-memory inverse of the fresh source inventory is also checked,
but it never substitutes for the final real target walk.

## Bounded execution

There are five actual commands: verify-source, copy-source,
verify-copy-isolation, reverse-hwen-patch, and verify-baseline.
The source, copy, and final groups each have a 7200-second budget.
The cp and isolation commands share the same copy deadline.
The reverse patch and the small DTS checks/unlink share a 60-second group.
Every operation also belongs to the outer's common 21600-second deadline.
The floor is 12 GiB and the per-phase and aggregate outer log caps are 64 MiB.
The outer runs at nice 0; its sole producer runs at nice 10 / ionice 2.7.

The ContinuationRunner class is copied exactly from reviewed 9bba. Its base
checkpoint is redirected to recovery-result.json; the producer publisher has
only that fixed filename change. Outer read/load/checkpoint/stop_owned/run_child/
terminal_outcome/publish_terminal are retained from c704. The OwnedTree class
is exactly actual-qualified 5769. Full process history is retained. Exit-ready
pidfd retirement is not called a reap. Normal qualification requires actual
Popen.wait/ECHILD, no remaining owned processes, no FD/scan errors, open handles
zero, opened=closed=history count, poll+wait retirements=closed, and zero closes
deferred until finalization. The old failed EMFILE and fixture-IPC attempts remain
historical evidence. Permanent scan-failure whole-wrapper recovery is not claimed.

The new copy-admission.json is immutable and created only after actual cp
success/reap. The isolation child reads this marker, so it cannot race a mutable
post-Popen producer checkpoint. Success is published once, from a private fsynced
draft, after final cancellation/deadline checks. Failed or partial work remains
in place and cannot be reused by this recipe.

## Qualification and provenance

recover_baseline.validate_recovery(record, outer, producer_receipt_id) is a pure
metadata API. The third argument is exactly a path/bytes/sha256 descriptor for
recovered-baseline01/recovery-result.json. A successful producer alone is not
qualification: the completed paired outer and its process/FD closure are mandatory.
The result names the new physical target and final inventory. Historical origin
paths and current copy identities remain distinct.

The original source gets one full real inventory before copying. At the end,
only its root metadata and the three explicit delta file identities are checked
again. This recipe does not claim a second whole-tree source hash after copying.
The reconstructed target gets its own complete final inventory.

The fixed support/de6 inventory implementations are unchanged, including exact
serialized inventory bytes and per-file before/after metadata checks.
Their existing source-admission checks reject generated outputs/signing material;
the recipe does not individually open or export private files or prior unconfirmed
driver bodies. The copy is the one explicitly authorized complete public source
reconstruction.

## Preparation status

Source generation and AST comparison are the only preparation actions.
No entrypoint, inventory, cp, patch, isolation worker, build, or guest has run.
The host script remains a reviewable launch artifact. Root reviews its final pins
before any actual invocation. The host uses the original fixed container ID,
a surviving canonical /build working directory, a fresh host result directory,
a 21900-second overall client budget, and the already reviewed bounded host-client
helper. A timeout or unknown remote state is retained and requires inspection;
the script has no automatic retry.
